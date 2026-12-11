"""FastAPI application factory and lifespan configuration."""

from __future__ import annotations

from collections.abc import AsyncIterator
from contextlib import asynccontextmanager
from pathlib import Path

from fastapi import FastAPI
from fastapi.staticfiles import StaticFiles

from qa_agent.api.routes import router
from qa_agent.config import Settings, get_settings
from qa_agent.orchestrator import AIRunner, AuditJobManager, AuditOrchestrator, BrowserRunner

_STATIC_DIR = Path(__file__).resolve().parent.parent / "static"


def create_app(
    settings: Settings | None = None,
    *,
    browser_runner: BrowserRunner | None = None,
    ai_runner: AIRunner | None = None,
    orchestrator: AuditOrchestrator | None = None,
) -> FastAPI:
    """Build and configure the FastAPI application."""
    active_settings = settings or get_settings()

    @asynccontextmanager
    async def lifespan(app: FastAPI) -> AsyncIterator[None]:
        orch = orchestrator or AuditOrchestrator(
            active_settings,
            browser_runner=browser_runner,
            ai_runner=ai_runner,
        )
        manager = AuditJobManager(active_settings, orchestrator=orch)
        app.state.job_manager = manager
        try:
            yield
        finally:
            await manager.shutdown()

    app = FastAPI(
        title="Smart Website QA Agent",
        version="0.1.0",
        description="SSRF-hardened website quality auditing API and UI.",
        lifespan=lifespan,
    )
    app.mount("/static", StaticFiles(directory=str(_STATIC_DIR)), name="static")
    app.include_router(router)
    return app
