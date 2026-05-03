"""
POST /diagram — single diagram generation endpoint.
POST /diagram/batch — batch diagram generation endpoint.
"""

from __future__ import annotations

import asyncio
import logging

from fastapi import APIRouter, HTTPException, Request, status

from app.agent.models import (
    BatchDiagramRequest,
    BatchDiagramResponse,
    DiagramRequest,
    DiagramResponse,
)
from app.agent.orchestrator import AgentOrchestrator
from app.audit.logger import log_error, log_request, log_response
from app.output.formatter import format_response
from app.validation.diagram_validator import DiagramValidationError

logger = logging.getLogger(__name__)

router = APIRouter(prefix="/diagram", tags=["diagram"])


@router.post(
    "",
    response_model=None,
    summary="Generate a SAS flow diagram",
    status_code=status.HTTP_200_OK,
)
async def generate_diagram(request_body: DiagramRequest, request: Request):
    orchestrator: AgentOrchestrator = request.app.state.orchestrator
    audit = request.app.state.audit_store

    log_request(
        job_name=request_body.job_name,
        mode=request_body.mode.value,
        source_type=request_body.source_type.value,
        model=_model_hint(request_body),
        input_hash="pending",
    )

    try:
        response: DiagramResponse = await orchestrator.generate(request_body)
    except DiagramValidationError as exc:
        log_error(job_name=request_body.job_name, error=str(exc))
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            detail=str(exc),
        ) from exc
    except Exception as exc:
        log_error(job_name=request_body.job_name, error=str(exc))
        logger.exception("Unexpected error for job %s", request_body.job_name)
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="Internal error generating diagram.",
        ) from exc

    log_response(
        job_name=response.job_name,
        mode=response.mode.value,
        model_used=response.model_used,
        input_hash=response.input_hash,
        input_tokens=response.input_tokens,
        output_tokens=response.output_tokens,
        cache_read_tokens=response.cache_read_tokens,
        cache_write_tokens=response.cache_write_tokens,
        validation_passed=response.validation_passed,
    )

    if audit is not None:
        try:
            await audit.record(
                job_name=response.job_name,
                mode=response.mode.value,
                model_used=response.model_used,
                input_hash=response.input_hash,
                validation_passed=response.validation_passed,
                input_tokens=response.input_tokens,
                output_tokens=response.output_tokens,
                cache_read_tokens=response.cache_read_tokens,
                cache_write_tokens=response.cache_write_tokens,
                metadata=response.metadata,
            )
        except Exception:
            logger.warning("Audit write failed for job %s", response.job_name, exc_info=True)

    return format_response(response, request_body.output_format)


@router.post(
    "/batch",
    response_model=BatchDiagramResponse,
    summary="Batch diagram generation (up to 100 jobs)",
    status_code=status.HTTP_200_OK,
)
async def batch_generate(request_body: BatchDiagramRequest, request: Request):
    orchestrator: AgentOrchestrator = request.app.state.orchestrator

    tasks = [orchestrator.generate(req) for req in request_body.requests]
    raw_results = await asyncio.gather(*tasks, return_exceptions=True)

    results = []
    succeeded = 0
    failed = 0
    for req, result in zip(request_body.requests, raw_results):
        if isinstance(result, Exception):
            failed += 1
            results.append({"job_name": req.job_name, "error": str(result)})
        else:
            succeeded += 1
            results.append(result)

    return BatchDiagramResponse(
        total=len(request_body.requests),
        succeeded=succeeded,
        failed=failed,
        results=results,
    )


def _model_hint(req: DiagramRequest) -> str:
    if req.use_complex_model:
        return "complex"
    if req.use_bulk_model:
        return "bulk"
    return "default"
