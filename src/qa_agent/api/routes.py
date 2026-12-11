"""FastAPI application routes for UI, health, audit lifecycle, and exports."""

from __future__ import annotations

from pathlib import Path
from typing import Annotated, Literal

from fastapi import APIRouter, Depends, HTTPException, Query, Request, Response, status
from fastapi.responses import HTMLResponse, PlainTextResponse
from fastapi.templating import Jinja2Templates

from qa_agent.orchestrator import AuditJobManager
from qa_agent.reporting.exporter import export_report_html, export_report_json
from qa_agent.schemas import AuditCreateRequest, AuditCreateResponse, AuditReport
from qa_agent.security.url_policy import UnsafeURLError

_TEMPLATES_DIR = Path(__file__).resolve().parent.parent / "templates"
templates = Jinja2Templates(directory=str(_TEMPLATES_DIR))

router = APIRouter()


def get_job_manager(request: Request) -> AuditJobManager:
    return request.app.state.job_manager  # type: ignore[no-any-return]


JobManagerDep = Annotated[AuditJobManager, Depends(get_job_manager)]


@router.get("/", response_class=HTMLResponse)
async def index(request: Request, manager: JobManagerDep) -> HTMLResponse:
    """Serve the accessible web QA dashboard."""
    return templates.TemplateResponse(
        request=request,
        name="index.html",
        context={
            "ai_configured": manager.settings.ai_configured,
            "max_crawl_pages": manager.settings.max_crawl_pages,
            "max_crawl_depth": manager.settings.max_crawl_depth,
            "max_browser_pages": manager.settings.max_browser_pages,
        },
    )


@router.get("/api/health")
async def health(manager: JobManagerDep) -> dict[str, object]:
    """Return service health and sanitized configuration bounds."""
    return {
        "status": "ok",
        "ai_configured": manager.settings.ai_configured,
        "ai_provider": manager.settings.ai_provider.strip().lower() or "disabled",
        "bounds": {
            "max_crawl_pages": manager.settings.max_crawl_pages,
            "max_crawl_depth": manager.settings.max_crawl_depth,
            "max_browser_pages": manager.settings.max_browser_pages,
            "request_timeout_seconds": manager.settings.request_timeout_seconds,
        },
    }


@router.post(
    "/api/audits",
    status_code=status.HTTP_202_ACCEPTED,
    response_model=AuditCreateResponse | AuditReport,
)
async def create_audit(
    payload: AuditCreateRequest,
    manager: JobManagerDep,
    wait: bool = Query(default=False, description="Wait for audit completion before responding"),
) -> Response | AuditCreateResponse | AuditReport:
    """Validate URL policy and start a bounded website QA audit."""
    try:
        if wait:
            report = await manager.run_synchronously(payload)
            return report
        report = manager.start_background(payload)
        return AuditCreateResponse(
            audit_id=report.audit_id,
            scope=report.scope,
            status=report.status,
            normalized_url=report.normalized_url,
        )
    except UnsafeURLError as exc:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_CONTENT,
            detail=f"URL rejected by safety policy: {exc}",
        ) from exc


@router.get("/api/audits/{audit_id}", response_model=AuditReport)
async def get_audit(audit_id: str, manager: JobManagerDep) -> AuditReport:
    """Retrieve live audit status or finished AuditReport."""
    report = manager.get_audit(audit_id)
    if report is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Audit ID not found.")
    return report


@router.get("/api/audits/{audit_id}/export")
async def export_audit(
    audit_id: str,
    manager: JobManagerDep,
    format: Literal["json", "html"] = Query(default="json"),
) -> Response:
    """Download an audit report as JSON or self-contained escaped HTML."""
    report = manager.get_audit(audit_id)
    if report is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Audit ID not found.")

    if format == "html":
        html_body = export_report_html(report)
        return HTMLResponse(
            content=html_body,
            headers={"Content-Disposition": f'attachment; filename="qa-report-{audit_id}.html"'},
        )

    json_body = export_report_json(report)
    return PlainTextResponse(
        content=json_body,
        media_type="application/json",
        headers={"Content-Disposition": f'attachment; filename="qa-report-{audit_id}.json"'},
    )
