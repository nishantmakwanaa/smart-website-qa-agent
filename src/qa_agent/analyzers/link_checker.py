"""Bounded concurrent reachability checker for extracted links and images."""

from __future__ import annotations

import asyncio
from collections import defaultdict

from qa_agent.analyzers.html_checks import ExtractedResourceRef
from qa_agent.config import Settings
from qa_agent.reporting.builder import create_finding
from qa_agent.schemas import Finding, FindingCategory, FindingConfidence, Severity
from qa_agent.security.http_client import (
    FetchError,
    SafeAsyncFetcher,
    UnsupportedContentTypeError,
)
from qa_agent.security.url_policy import UnsafeURLError, is_same_origin, normalize_url


async def _probe_single_url(
    target_url: str,
    *,
    is_image: bool,
    fetcher: SafeAsyncFetcher,
    semaphore: asyncio.Semaphore,
) -> tuple[int | None, str | None]:
    """Probe URL safely using HEAD with bounded GET fallback; return (status_code, error)."""
    async with semaphore:
        try:
            res = await fetcher.fetch(
                target_url,
                method="HEAD",
                allow_image_prefix=is_image,
                read_body=False,
                max_redirects=fetcher.settings.max_redirects,
            )
            if res.status_code in (405, 501, 403):
                res = await fetcher.fetch(
                    target_url,
                    method="GET",
                    allow_image_prefix=is_image,
                    read_body=False,
                    max_redirects=fetcher.settings.max_redirects,
                )
            return res.status_code, None
        except UnsupportedContentTypeError as exc:
            return None, f"Unexpected content type: {exc}"
        except (UnsafeURLError, FetchError, Exception) as exc:
            return None, str(exc)


async def check_resource_references(
    refs: list[ExtractedResourceRef],
    *,
    canonical_origin_url: str,
    already_checked_statuses: dict[str, int],
    fetcher: SafeAsyncFetcher,
    settings: Settings,
) -> tuple[list[Finding], list[str]]:
    """Verify unique extracted links/images within budget and emit broken-resource findings."""
    findings: list[Finding] = []
    limitations: list[str] = []

    # Group references by normalized destination URL (keeping UnsafeURLError targets flagged separately)
    grouped_refs: dict[str, list[ExtractedResourceRef]] = defaultdict(list)
    for ref in refs:
        try:
            norm_target = normalize_url(ref.target_url, allowed_ports=settings.allowed_ports)
        except UnsafeURLError as exc:
            is_img = ref.resource_type == "image"
            findings.append(
                create_finding(
                    check_key="unsafe_resource_reference",
                    category=FindingCategory.IMAGES if is_img else FindingCategory.LINKS,
                    severity=Severity.HIGH,
                    title=f"{'Image' if is_img else 'Link'} targets unsafe or disallowed URL",
                    page_url=ref.page_url,
                    target_url=ref.target_url,
                    evidence=f"Target '{ref.target_url}' rejected by URL policy: {exc}",
                    suggested_action="Remove or replace non-public/unsafe URLs.",
                    discriminator=ref.target_url,
                )
            )
            continue
        grouped_refs[norm_target].append(ref)

    # Prioritize same-origin URLs and images before external links within check cap
    def sort_key(item: tuple[str, list[ExtractedResourceRef]]) -> tuple[int, int, str]:
        url, ref_list = item
        same = 0 if is_same_origin(url, canonical_origin_url, allowed_ports=settings.allowed_ports) else 1
        has_img = 0 if any(r.resource_type == "image" for r in ref_list) else 1
        return (same, has_img, url)

    sorted_targets = sorted(grouped_refs.items(), key=sort_key)

    to_probe: list[tuple[str, bool, list[ExtractedResourceRef]]] = []
    for norm_url, ref_list in sorted_targets:
        has_image_ref = any(r.resource_type == "image" for r in ref_list)
        # Skip re-fetching links already fetched as pages unless an image needs MIME verification
        if norm_url in already_checked_statuses and not has_image_ref:
            status = already_checked_statuses[norm_url]
            if status >= 400:
                _append_status_finding(
                    findings,
                    ref_list,
                    norm_url,
                    status,
                    canonical_origin_url,
                    settings.allowed_ports,
                )
            continue
        to_probe.append((norm_url, has_image_ref, ref_list))

    if len(to_probe) > settings.max_link_checks_per_audit:
        skipped = len(to_probe) - settings.max_link_checks_per_audit
        limitations.append(
            f"Link/image verification capped at {settings.max_link_checks_per_audit} unique URLs "
            f"({skipped} additional URL(s) not probed)."
        )
        to_probe = to_probe[: settings.max_link_checks_per_audit]

    semaphore = asyncio.Semaphore(settings.max_concurrency)
    probe_results = await asyncio.gather(
        *[
            _probe_single_url(
                norm_url,
                is_image=is_img,
                fetcher=fetcher,
                semaphore=semaphore,
            )
            for norm_url, is_img, _ in to_probe
        ]
    )

    for (norm_url, is_img, ref_list), (status_code, err) in zip(
        to_probe, probe_results, strict=True
    ):
        if err is not None:
            is_internal = is_same_origin(
                norm_url, canonical_origin_url, allowed_ports=settings.allowed_ports
            )
            first_ref = ref_list[0]
            findings.append(
                create_finding(
                    check_key="broken_image" if is_img else "broken_link",
                    category=FindingCategory.IMAGES if is_img else FindingCategory.LINKS,
                    severity=Severity.HIGH if is_internal else Severity.MEDIUM,
                    title=f"{'Broken image' if is_img else 'Inaccessible link'} ({'internal' if is_internal else 'external'})",
                    page_url=first_ref.page_url,
                    target_url=norm_url,
                    evidence=f"{'Image' if is_img else 'Link'} {norm_url} failed: {err} (referenced on {len(ref_list)} page(s))",
                    suggested_action="Fix or remove the unreachable URL.",
                    discriminator=norm_url,
                )
            )
        elif status_code is not None and status_code >= 400:
            _append_status_finding(
                findings,
                ref_list,
                norm_url,
                status_code,
                canonical_origin_url,
                settings.allowed_ports,
            )

    return findings, limitations


def _append_status_finding(
    findings: list[Finding],
    ref_list: list[ExtractedResourceRef],
    norm_url: str,
    status_code: int,
    canonical_origin_url: str,
    allowed_ports: tuple[int, ...],
) -> None:
    is_img = any(r.resource_type == "image" for r in ref_list)
    is_internal = is_same_origin(norm_url, canonical_origin_url, allowed_ports=allowed_ports)
    first_ref = ref_list[0]

    # External 403/429 often reflects third-party bot protection rather than a dead page
    if not is_internal and status_code in (403, 429) and not is_img:
        findings.append(
            create_finding(
                check_key="external_link_bot_or_auth_blocked",
                category=FindingCategory.LINKS,
                severity=Severity.LOW,
                confidence=FindingConfidence.HEURISTIC,
                title=f"External link returned HTTP {status_code} (possible bot/rate protection)",
                page_url=first_ref.page_url,
                target_url=norm_url,
                evidence=f"External link {norm_url} returned HTTP {status_code}; manual verification recommended.",
                suggested_action="Confirm manually in a browser that the external URL loads for human users.",
                discriminator=f"{norm_url}|{status_code}",
            )
        )
        return

    findings.append(
        create_finding(
            check_key="broken_image" if is_img else "broken_link",
            category=FindingCategory.IMAGES if is_img else FindingCategory.LINKS,
            severity=Severity.HIGH if is_internal else Severity.MEDIUM,
            title=f"{'Broken image' if is_img else 'Broken link'} returned HTTP {status_code}",
            page_url=first_ref.page_url,
            target_url=norm_url,
            evidence=f"{'Image' if is_img else 'Link'} {norm_url} returned HTTP {status_code} (referenced on {len(ref_list)} occurrence(s)).",
            suggested_action="Restore the missing asset/page or update the reference URL.",
            discriminator=f"{norm_url}|{status_code}",
        )
    )
