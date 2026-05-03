"""
POST /diagram/v2 — multi-agent 8-agent pipeline endpoint.

Returns: full diagram model with 4 views, Mermaid code, Three.js scene, and validation report.
"""
from __future__ import annotations

import logging

from fastapi import APIRouter, HTTPException, Request, status
from pydantic import BaseModel, Field

from app.agent.multi_orchestrator import run_multi_agent_pipeline

logger = logging.getLogger(__name__)

router = APIRouter(prefix="/diagram/v2", tags=["diagram-v2"])


class DiagramV2Request(BaseModel):
    job_name: str = Field(default="UNNAMED_JOB", description="Logical job name")
    source_content: str = Field(..., description="SAS code to analyse")
    domain_context: str | None = Field(default=None, description="Optional domain hint")


@router.post(
    "",
    response_model=None,
    summary="Multi-agent SAS flow diagram — 4 views + 3D scene",
    status_code=status.HTTP_200_OK,
)
async def generate_v2(request_body: DiagramV2Request, request: Request):
    logger.info("v2 pipeline request: job=%s", request_body.job_name)
    try:
        return await run_multi_agent_pipeline(
            sas_code=request_body.source_content,
            job_name=request_body.job_name,
            domain_context=request_body.domain_context,
        )
    except Exception as exc:
        logger.exception("v2 pipeline failed for job %s", request_body.job_name)
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail=str(exc),
        ) from exc
