"""
FastAPI application entry point.

Wires together:
  • APIKeyMiddleware (auth)
  • CORS
  • AgentOrchestrator (app.state)
  • AuditStore (app.state)
  • /diagram routes
"""

from __future__ import annotations

import logging
from contextlib import asynccontextmanager
from pathlib import Path
from typing import AsyncGenerator

import structlog
from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse
from fastapi.staticfiles import StaticFiles

from app.agent.orchestrator import AgentOrchestrator
from app.api.middleware.auth import APIKeyMiddleware
from app.api.routes.diagram import router as diagram_router
from app.api.routes.diagram_v2 import router as diagram_v2_router
from app.audit.store import AuditStore
from app.config import get_settings

# ── Structured logging setup ─────────────────────────────────────────────────

structlog.configure(
    processors=[
        structlog.contextvars.merge_contextvars,
        structlog.processors.add_log_level,
        structlog.processors.TimeStamper(fmt="iso"),
        structlog.processors.JSONRenderer(),
    ],
    wrapper_class=structlog.make_filtering_bound_logger(logging.INFO),
    context_class=dict,
    logger_factory=structlog.PrintLoggerFactory(),
)

logging.basicConfig(level=logging.INFO)
logger = logging.getLogger(__name__)


# ── Lifespan ─────────────────────────────────────────────────────────────────

@asynccontextmanager
async def lifespan(app: FastAPI) -> AsyncGenerator[None, None]:
    settings = get_settings()
    logger.info("Starting SAS Diagram Agent — model: %s", settings.anthropic_model)

    app.state.orchestrator = AgentOrchestrator()

    try:
        app.state.audit_store = await AuditStore.create()
        logger.info("Audit store initialised: %s", settings.audit_db_url)
    except Exception:
        logger.warning("Audit store unavailable — proceeding without audit log", exc_info=True)
        app.state.audit_store = None

    yield

    if app.state.audit_store is not None:
        await app.state.audit_store.close()
    logger.info("SAS Diagram Agent shut down.")


# ── App factory ───────────────────────────────────────────────────────────────

def create_app() -> FastAPI:
    settings = get_settings()

    app = FastAPI(
        title="SAS Flow Diagram Agent",
        description=(
            "Production-grade Claude-powered agent that converts SAS code, "
            "BRDs, and job descriptions into standardised ASCII flow diagrams "
            "for regulated banking environments."
        ),
        version="2.0.0",
        lifespan=lifespan,
        docs_url="/docs",
        redoc_url="/redoc",
    )

    # Auth (runs before routing)
    app.add_middleware(APIKeyMiddleware)

    # CORS
    app.add_middleware(
        CORSMiddleware,
        allow_origins=settings.cors_origins,
        allow_credentials=True,
        allow_methods=["*"],
        allow_headers=["*"],
    )

    # Routes
    app.include_router(diagram_router)
    app.include_router(diagram_v2_router)

    # Static UI
    _static_dir = Path(__file__).parent / "static"
    app.mount("/static", StaticFiles(directory=str(_static_dir)), name="static")

    @app.get("/", include_in_schema=False)
    async def root():
        return FileResponse(str(_static_dir / "index.html"))

    @app.get("/ui", include_in_schema=False)
    async def ui():
        return FileResponse(str(_static_dir / "index.html"))

    @app.get("/health", tags=["ops"])
    async def health():
        return {"status": "ok", "model": settings.anthropic_model}

    return app


app = create_app()
