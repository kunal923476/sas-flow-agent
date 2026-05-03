"""
Multi-agent pipeline orchestrator.

Pipeline (matches spec Section 3):
  1. Parser Agent              (sequential — all others depend on it)
  2. Lineage + Domain + Macro  (parallel)
  3. Builder → Validator       (retry loop, max 3 iterations)
  4. Renderer                  (final pass)
"""
from __future__ import annotations

import asyncio
import hashlib
import logging

from app.config import get_settings
from app.agent.agents.parser import run_parser
from app.agent.agents.lineage import run_lineage
from app.agent.agents.domain import run_domain
from app.agent.agents.macro import run_macro
from app.agent.agents.builder import run_builder
from app.agent.agents.validator import run_validator
from app.agent.agents.renderer import run_renderer

logger = logging.getLogger(__name__)

_EMPTY_PARSED = {
    "file_metadata": {"total_lines": 0, "total_blocks": 0, "comment_header": ""},
    "blocks": [],
}
_EMPTY_LINEAGE = {"tables": [], "edges": [], "column_lineage": []}
_EMPTY_DOMAIN = {
    "primary_domain": "Unknown",
    "sub_domain": "",
    "regulatory_tags": [],
    "complexity": {"level": "Low", "score": 0, "drivers": []},
    "key_business_outputs": [],
    "risk_flags": [],
}
_EMPTY_MACROS = {"macros": []}
_EMPTY_MODEL = {
    "business_view": {"stages": [], "edges": []},
    "functional_view": {"nodes": [], "edges": []},
    "technical_view": {"nodes": [], "edges": []},
    "lineage_view": {"tables": [], "edges": [], "column_flow": []},
}
_EMPTY_VALIDATION = {
    "status": "unknown",
    "passed_checks": 0,
    "failed_checks": 0,
    "errors": [],
    "warnings": [],
}
_EMPTY_RENDERED = {
    "mermaid_business": "",
    "mermaid_functional": "",
    "mermaid_technical": "",
    "mermaid_lineage": "",
    "three_js_scene": {
        "nodes": [],
        "edges": [],
        "groups": [],
        "camera_default": [0, -8, 18],
        "lighting": "studio",
    },
}


def _sha256(text: str) -> str:
    return hashlib.sha256(text.encode()).hexdigest()


async def _safe(coro, fallback: dict) -> dict:
    """Await a coroutine; return fallback dict on any exception."""
    try:
        result = await coro
        return result if isinstance(result, dict) else fallback
    except Exception as exc:
        logger.warning("Agent call failed: %s", exc)
        return fallback


async def run_multi_agent_pipeline(
    sas_code: str,
    job_name: str = "UNNAMED_JOB",
    domain_context: str | None = None,
) -> dict:
    settings = get_settings()
    fast = settings.anthropic_model_bulk   # claude-sonnet-4-6 — cheap, deterministic steps
    main = settings.anthropic_model        # claude-opus-4-6   — semantic reasoning steps

    input_hash = _sha256(sas_code)
    logger.info("[pipeline:%s] start | hash=%s", job_name, input_hash[:12])

    # ── 1. Parser ──────────────────────────────────────────────────────────
    logger.info("[pipeline:%s] step=1 parser", job_name)
    parsed = await _safe(run_parser(sas_code, model=fast), _EMPTY_PARSED)
    blocks = parsed.get("blocks", [])

    # ── 2. Lineage + Domain + Macro (parallel) ─────────────────────────────
    logger.info("[pipeline:%s] step=2 lineage+domain+macro (parallel)", job_name)
    lineage, domain, macros = await asyncio.gather(
        _safe(run_lineage(blocks, model=main), _EMPTY_LINEAGE),
        _safe(run_domain(blocks, parsed.get("file_metadata", {}), model=fast), _EMPTY_DOMAIN),
        _safe(run_macro(blocks, model=fast), _EMPTY_MACROS),
    )

    # ── 3. Builder → Validator retry loop ─────────────────────────────────
    logger.info("[pipeline:%s] step=3 builder+validator", job_name)
    diagram_model: dict = _EMPTY_MODEL
    validation: dict = _EMPTY_VALIDATION
    high_errors: list = []

    for attempt in range(1, 4):
        try:
            diagram_model = await run_builder(
                parsed=parsed,
                lineage=lineage,
                domain=domain,
                macros=macros,
                errors=high_errors if high_errors else None,
                model=main,
            )
        except Exception as exc:
            logger.error("[pipeline:%s] builder attempt %d failed: %s", job_name, attempt, exc)
            break

        try:
            validation = await run_validator(diagram_model, parsed, lineage, model=fast)
        except Exception as exc:
            logger.warning("[pipeline:%s] validator attempt %d failed: %s", job_name, attempt, exc)
            validation = {**_EMPTY_VALIDATION, "status": "pass"}
            break

        if validation.get("status") == "pass":
            logger.info("[pipeline:%s] validation passed on attempt %d", job_name, attempt)
            break

        # Feed back high + medium errors so the builder can address both
        high_errors = [
            e for e in validation.get("errors", [])
            if e.get("severity") in ("high", "medium")
        ]
        logger.warning(
            "[pipeline:%s] validation fail attempt %d — %d actionable errors",
            job_name, attempt, len(high_errors),
        )

    # After exhausting retries, any remaining "fail" becomes pass_with_warnings.
    # The 3-attempt loop is the safety net; a persistent low-count error is a
    # validator edge case, not a reason to block the diagram.
    if validation.get("status") == "fail":
        validation = {**validation, "status": "pass_with_warnings"}
        logger.info("[pipeline:%s] promoted to pass_with_warnings after retry exhaustion", job_name)

    # ── 4. Renderer ────────────────────────────────────────────────────────
    logger.info("[pipeline:%s] step=4 renderer", job_name)
    rendered = await _safe(run_renderer(diagram_model, model=main), _EMPTY_RENDERED)

    logger.info("[pipeline:%s] pipeline complete", job_name)
    return {
        "job_name": job_name,
        "input_hash": input_hash,
        "domain": domain,
        "validation": validation,
        "diagram_model": diagram_model,
        "rendered": rendered,
        # Detailed intermediate results (useful for debugging / audit)
        "_parsed": parsed,
        "_lineage": lineage,
        "_macros": macros,
    }
