"""Audit orchestration and bounded in-memory job management."""

from __future__ import annotations

import asyncio
from collections import OrderedDict
from collections.abc import Awaitable, Callable
from datetime import UTC, datetime
from uuid import uuid4

import httpx

from qa_agent.ai.enricher import enrich_report
from qa_agent.analyzers.browser_checks import run_browser_checks
from qa_agent.analyzers.html_checks import (
    ExtractedResourceRef,
    analyze_html_page,
    analyze_site_metadata_duplicates,
)
from qa_agent.analyzers.link_checker import check_resource_references
from qa_agent.config import Settings
from qa_agent.crawler.discovery import discover_and_fetch_site, fetch_single_target_page
from qa_agent.reporting.builder import build_summary, deduplicate_findings
from qa_agent.schemas import (
    AIStatus,
    AuditCreateRequest,
    AuditProgress,
    AuditReport,
    AuditScope,
    AuditStatus,
    Finding,
    PageAuditRecord,
    SpellingCandidate,
)
from qa_agent.security.http_client import SafeAsyncFetcher
from qa_agent.security.url_policy import DNSResolver, validate_and_normalize_url

# Type hooks for optional browser and AI stages (implemented in M4 and M5)
BrowserRunner = Callable[
    [list[PageAuditRecord], SafeAsyncFetcher, Settings],
    Awaitable[tuple[list[Finding], list[str], set[str]]],
]
AIRunner = Callable[
    [AuditReport, list[SpellingCandidate], Settings],
    Awaitable[AuditReport],
]


class AuditOrchestrator:
    """Coordinates discovery, HTML checks, link checks, browser checks, and optional AI enrichment."""

    def __init__(
        self,
        settings: Settings,
        *,
        transport: httpx.AsyncBaseTransport | None = None,
        resolver: DNSResolver | None = None,
        browser_runner: BrowserRunner | None = None,
        ai_runner: AIRunner | None = None,
    ) -> None:
        self.settings = settings
        self.transport = transport
        self.resolver = resolver
        self.browser_runner = browser_runner or run_browser_checks
        self.ai_runner = ai_runner or enrich_report

    async def execute(
        self,
        request: AuditCreateRequest,
        report: AuditReport,
    ) -> AuditReport:
        """Run the full audit pipeline while updating progress on report in place."""
        report.status = AuditStatus.RUNNING
        report.progress = AuditProgress(
            stage="validating",
            message="Validating target URL and DNS policy...",
        )

        async with SafeAsyncFetcher(
            self.settings,
            transport=self.transport,
            resolver=self.resolver,
        ) as fetcher:
            if request.scope == AuditScope.PAGE:
                report.progress = AuditProgress(
                    stage="fetching_page",
                    message="Fetching single target page (no sitemap or sibling crawl)...",
                )
                discovery = await fetch_single_target_page(request.url, fetcher, self.settings)
            else:
                report.progress = AuditProgress(
                    stage="discovering",
                    message="Discovering site pages via robots.txt, sitemap, and bounded crawl...",
                )
                discovery = await discover_and_fetch_site(request.url, fetcher, self.settings)

            report.progress = AuditProgress(
                stage="analyzing_html",
                message=f"Analyzing {len(discovery.pages)} discovered page(s)...",
                pages_discovered=len(discovery.pages),
            )

            all_findings: list[Finding] = []
            page_records: list[PageAuditRecord] = []
            resource_refs: list[ExtractedResourceRef] = []
            spelling_candidates: list[SpellingCandidate] = []
            checked_statuses: dict[str, int] = {}

            for idx, page in enumerate(discovery.pages, start=1):
                analysis = analyze_html_page(page)
                page_records.append(analysis.page_record)
                all_findings.extend(analysis.findings)
                resource_refs.extend(analysis.resources)
                spelling_candidates.extend(analysis.spelling_candidates)
                if page.fetch_result is not None:
                    checked_statuses[page.fetch_result.final_url] = page.fetch_result.status_code
                report.progress.pages_processed = idx

            all_findings.extend(analyze_site_metadata_duplicates(page_records))

            report.progress = AuditProgress(
                stage="checking_links",
                message="Checking link and image reachability within crawl bounds...",
                pages_discovered=len(discovery.pages),
                pages_processed=len(discovery.pages),
            )
            link_findings, link_limitations = await check_resource_references(
                resource_refs,
                canonical_origin_url=discovery.canonical_origin_url,
                already_checked_statuses=checked_statuses,
                fetcher=fetcher,
                settings=self.settings,
            )
            all_findings.extend(link_findings)

            limitations = [*discovery.limitations, *link_limitations]

            if request.run_browser_checks and self.browser_runner is not None:
                report.progress = AuditProgress(
                    stage="browser_checks",
                    message="Running isolated Playwright viewport, console, and accessibility checks...",
                    pages_discovered=len(discovery.pages),
                    pages_processed=len(discovery.pages),
                )
                browser_findings, browser_notes, checked_urls = await self.browser_runner(
                    page_records, fetcher, self.settings
                )
                all_findings.extend(browser_findings)
                limitations.extend(browser_notes)
                for rec in page_records:
                    if (rec.final_url or rec.url) in checked_urls:
                        rec.browser_checked = True
            elif request.run_browser_checks and self.browser_runner is None:
                limitations.append(
                    "Browser checks skipped because no browser runner was attached."
                )

        normalized_findings = deduplicate_findings(all_findings)
        report.pages = page_records
        report.findings = normalized_findings
        report.limitations = limitations
        report.summary = build_summary(
            page_records,
            normalized_findings,
            crawl_truncated=discovery.crawl_truncated,
        )

        if request.enable_ai and self.ai_runner is not None:
            report.progress = AuditProgress(
                stage="ai_enrichment",
                message="Generating grounded AI summary and prioritization...",
                pages_discovered=len(page_records),
                pages_processed=len(page_records),
            )
            report = await self.ai_runner(report, spelling_candidates, self.settings)
        elif not request.enable_ai:
            report.ai_status = AIStatus.DISABLED
        else:
            report.ai_status = (
                AIStatus.DISABLED if not self.settings.ai_configured else AIStatus.UNAVAILABLE
            )

        report.status = AuditStatus.COMPLETED
        report.completed_at = datetime.now(UTC)
        report.progress = AuditProgress(
            stage="completed",
            message="Audit complete.",
            pages_discovered=len(page_records),
            pages_processed=len(page_records),
        )
        return report


class AuditJobManager:
    """In-memory bounded job store and async execution manager."""

    def __init__(
        self,
        settings: Settings,
        *,
        orchestrator: AuditOrchestrator | None = None,
    ) -> None:
        self.settings = settings
        self.orchestrator = orchestrator or AuditOrchestrator(settings)
        self._audits: OrderedDict[str, AuditReport] = OrderedDict()
        self._tasks: dict[str, asyncio.Task[None]] = {}

    def create_audit_record(self, request: AuditCreateRequest) -> AuditReport:
        """Validate URL policy immediately and store an initial queued AuditReport."""
        target = validate_and_normalize_url(
            request.url,
            allowed_ports=self.settings.allowed_ports,
        )
        audit_id = uuid4().hex[:12]
        report = AuditReport(
            audit_id=audit_id,
            submitted_url=request.url,
            normalized_url=target.normalized_url,
            scope=request.scope,
            status=AuditStatus.QUEUED,
            started_at=datetime.now(UTC),
            ai_status=(
                AIStatus.DISABLED
                if not request.enable_ai or not self.settings.ai_configured
                else AIStatus.UNAVAILABLE
            ),
        )
        while len(self._audits) >= self.settings.max_stored_audits:
            oldest_id, _ = self._audits.popitem(last=False)
            task = self._tasks.pop(oldest_id, None)
            if task and not task.done():
                task.cancel()
        self._audits[audit_id] = report
        return report

    async def _run_job(self, request: AuditCreateRequest, report: AuditReport) -> None:
        try:
            await asyncio.wait_for(
                self.orchestrator.execute(request, report),
                timeout=self.settings.audit_timeout_seconds,
            )
        except TimeoutError:
            report.status = AuditStatus.FAILED
            report.completed_at = datetime.now(UTC)
            report.error = f"Audit exceeded total timeout ({self.settings.audit_timeout_seconds}s)."
            report.progress = AuditProgress(stage="failed", message=report.error)
        except Exception as exc:
            report.status = AuditStatus.FAILED
            report.completed_at = datetime.now(UTC)
            report.error = str(exc)
            report.progress = AuditProgress(stage="failed", message=f"Audit failed: {exc}")

    def start_background(self, request: AuditCreateRequest) -> AuditReport:
        """Create and schedule an asynchronous background audit job."""
        report = self.create_audit_record(request)
        task = asyncio.create_task(self._run_job(request, report))
        self._tasks[report.audit_id] = task
        return report

    async def run_synchronously(self, request: AuditCreateRequest) -> AuditReport:
        """Create and await an audit run directly."""
        report = self.create_audit_record(request)
        await self._run_job(request, report)
        return report

    def get_audit(self, audit_id: str) -> AuditReport | None:
        return self._audits.get(audit_id)

    async def shutdown(self) -> None:
        for task in self._tasks.values():
            if not task.done():
                task.cancel()
        if self._tasks:
            await asyncio.gather(*self._tasks.values(), return_exceptions=True)
        self._tasks.clear()
