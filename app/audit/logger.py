"""
Structured request/response logger using structlog.

Logs every diagram request at INFO level with correlation fields
so log aggregators (Splunk, ELK, CloudWatch) can trace jobs.
"""

from __future__ import annotations

import logging

import structlog

_log = structlog.get_logger(__name__)


def log_request(
    *,
    job_name: str,
    mode: str,
    source_type: str,
    model: str,
    input_hash: str,
) -> None:
    _log.info(
        "diagram_request",
        job_name=job_name,
        mode=mode,
        source_type=source_type,
        model=model,
        input_hash=input_hash[:12],
    )


def log_response(
    *,
    job_name: str,
    mode: str,
    model_used: str,
    input_hash: str,
    input_tokens: int,
    output_tokens: int,
    cache_read_tokens: int,
    cache_write_tokens: int,
    validation_passed: bool,
) -> None:
    _log.info(
        "diagram_response",
        job_name=job_name,
        mode=mode,
        model_used=model_used,
        input_hash=input_hash[:12],
        input_tokens=input_tokens,
        output_tokens=output_tokens,
        cache_read_tokens=cache_read_tokens,
        cache_write_tokens=cache_write_tokens,
        validation_passed=validation_passed,
        cache_savings_pct=(
            round(cache_read_tokens / max(input_tokens, 1) * 100, 1)
            if cache_read_tokens
            else 0
        ),
    )


def log_error(*, job_name: str, error: str) -> None:
    _log.error("diagram_error", job_name=job_name, error=error)
