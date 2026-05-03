"""
Anthropic Claude Orchestrator — the core agent brain.

Design choices:
  • temperature=0 on claude-opus-4-6 / claude-sonnet-4-6 for deterministic,
    audit-reproducible output.
  • claude-opus-4-7 (extended thinking) omits temperature — uses
    thinking={"type": "adaptive"} instead; max_tokens covers thinking + output.
  • System prompt wrapped with cache_control=ephemeral for ~90% token cost
    saving after the first call in each 5-minute window.
  • Validation retry loop: reject and re-prompt if the output fails
    structural checks.
"""

from __future__ import annotations

import hashlib
import logging
import re
from typing import Any

_PROVENANCE_RE = re.compile(
    r"<!--\s*prompt:(v[\d.]+)\s*\|\s*mode:(\w+)\s*\|\s*job:([^->\s][^->]*?)\s*-->"
)

import anthropic
from anthropic import AsyncAnthropic
from tenacity import (
    AsyncRetrying,
    retry_if_exception_type,
    stop_after_attempt,
    wait_exponential,
)

from app.agent.models import (
    DiagramMode,
    DiagramRequest,
    DiagramResponse,
    ParsedSASMetadata,
)
from app.agent.system_prompt import SYSTEM_PROMPT
from app.config import get_settings
from app.preprocessing.metadata_extractor import extract_metadata
from app.preprocessing.sas_parser import parse_sas_metadata
from app.rag.retriever import build_rag_context
from app.validation.diagram_validator import DiagramValidationError, validate_diagram

logger = logging.getLogger(__name__)

_THINKING_MODEL = "claude-opus-4-7"


def _is_thinking_model(model: str) -> bool:
    return model == _THINKING_MODEL


class AgentOrchestrator:
    """Orchestrates diagram generation: preprocess → RAG → LLM → validate → return."""

    def __init__(self) -> None:
        self._settings = get_settings()
        self._client = AsyncAnthropic(
            api_key=self._settings.anthropic_api_key,
            max_retries=0,  # tenacity handles retries
        )

    # ── Public ──────────────────────────────────────────────────────────────

    async def generate(self, request: DiagramRequest) -> DiagramResponse:
        """Full pipeline: pre-process → RAG → LLM (with retry) → validate."""
        input_hash = _hash_input(request)

        sas_meta: ParsedSASMetadata | None = None
        if request.source_type.value == "SAS_CODE":
            sas_meta = parse_sas_metadata(request.source_content)

        extra_meta = extract_metadata(request)
        complexity = sas_meta.estimated_complexity if sas_meta else "low"

        model, auto_promoted = self._select_model(request, complexity)
        rag_ctx = build_rag_context(request, sas_meta)

        user_message = _build_user_message(request, rag_ctx, sas_meta)

        diagram, usage = await self._call_with_validation_retry(
            model=model,
            user_message=user_message,
            mode=request.mode,
            max_retries=self._settings.max_validation_retries,
        )

        return DiagramResponse(
            job_name=request.job_name,
            mode=request.mode,
            diagram=diagram,
            model_used=model,
            input_hash=input_hash,
            validation_passed=True,
            cache_read_tokens=usage.get("cache_read_input_tokens", 0),
            cache_write_tokens=usage.get("cache_creation_input_tokens", 0),
            input_tokens=usage.get("input_tokens", 0),
            output_tokens=usage.get("output_tokens", 0),
            metadata={
                **extra_meta,
                "estimated_complexity": complexity,
                "model_auto_promoted": auto_promoted,
                "sas_proc_count": len(sas_meta.proc_names) if sas_meta else 0,
                "sas_macro_count": len(sas_meta.macro_names) if sas_meta else 0,
                "has_sql": sas_meta.has_sql if sas_meta else False,
                "suggested_boxes": sas_meta.suggested_boxes if sas_meta else None,
                **_parse_provenance(diagram),
            },
        )

    # ── Private ─────────────────────────────────────────────────────────────

    def _select_model(self, req: DiagramRequest, complexity: str = "low") -> tuple[str, bool]:
        """Return (model_name, auto_promoted). Explicit flags beat auto-selection."""
        if req.use_complex_model:
            return self._settings.anthropic_model_complex, False
        if req.use_bulk_model:
            return self._settings.anthropic_model_bulk, False
        if complexity == "high":
            logger.info("Auto-promoting to complex model: complexity=%s", complexity)
            return self._settings.anthropic_model_complex, True
        return self._settings.anthropic_model, False

    async def _call_with_validation_retry(
        self,
        *,
        model: str,
        user_message: str,
        mode: DiagramMode,
        max_retries: int,
    ) -> tuple[str, dict[str, int]]:
        last_error: Exception | None = None
        feedback = ""

        for attempt in range(max_retries):
            msg = user_message
            if feedback:
                msg += f"\n\nVALIDATION FEEDBACK (attempt {attempt + 1}):\n{feedback}"

            diagram, usage = await self._call_llm(model=model, user_message=msg)

            try:
                validate_diagram(diagram, mode)
                return diagram, usage
            except DiagramValidationError as exc:
                last_error = exc
                feedback = str(exc)
                logger.warning(
                    "Diagram validation failed on attempt %d: %s", attempt + 1, exc
                )

        raise DiagramValidationError(
            f"Diagram failed validation after {max_retries} attempts. "
            f"Last error: {last_error}"
        )

    async def _call_llm(
        self, *, model: str, user_message: str
    ) -> tuple[str, dict[str, int]]:
        """Single Anthropic API call with automatic retry on transient errors."""
        async for attempt in AsyncRetrying(
            retry=retry_if_exception_type(
                (anthropic.RateLimitError, anthropic.InternalServerError)
            ),
            stop=stop_after_attempt(self._settings.max_retries + 1),
            wait=wait_exponential(multiplier=1, min=2, max=60),
            reraise=True,
        ):
            with attempt:
                # System prompt with cache_control so Anthropic caches it server-side
                system_block = [
                    {
                        "type": "text",
                        "text": SYSTEM_PROMPT,
                        "cache_control": {"type": "ephemeral"},
                    }
                ]

                kwargs: dict[str, Any] = {
                    "model": model,
                    "system": system_block,
                    "messages": [{"role": "user", "content": user_message}],
                }

                if _is_thinking_model(model):
                    # claude-opus-4-7: extended thinking — no temperature allowed
                    kwargs["max_tokens"] = self._settings.max_thinking_tokens
                    kwargs["thinking"] = {"type": "adaptive"}
                else:
                    kwargs["max_tokens"] = self._settings.max_tokens
                    kwargs["temperature"] = self._settings.temperature

                response = await self._client.messages.create(**kwargs)

        # Extract text from response (thinking models may include a thinking block first)
        text = next(
            (block.text for block in response.content if block.type == "text"),
            None,
        )
        if not text:
            raise ValueError(
                f"Model returned no text content. Model: {model}. "
                "For thinking models this usually means max_tokens was too low."
            )

        usage = {
            "input_tokens": response.usage.input_tokens,
            "output_tokens": response.usage.output_tokens,
            "cache_read_input_tokens": getattr(response.usage, "cache_read_input_tokens", 0) or 0,
            "cache_creation_input_tokens": getattr(response.usage, "cache_creation_input_tokens", 0) or 0,
        }
        return text, usage


# ── Helpers ──────────────────────────────────────────────────────────────────


def _hash_input(req: DiagramRequest) -> str:
    payload = (
        f"{req.mode.value}|{req.job_name}|{req.source_type.value}"
        f"|{req.source_content}|{req.domain_context or ''}"
    )
    return hashlib.sha256(payload.encode()).hexdigest()


def _build_user_message(
    req: DiagramRequest,
    rag_ctx: str,
    sas_meta: ParsedSASMetadata | None = None,
) -> str:
    parts: list[str] = [
        "Generate a SAS Flow Diagram using the rules in your system prompt.",
        "",
        f"MODE: {req.mode.value}",
        f"JOB_NAME: {req.job_name}",
        f"SOURCE_TYPE: {req.source_type.value}",
    ]

    if sas_meta is not None:
        parts.append(f"SUGGESTED_BOX_COUNT: {sas_meta.suggested_boxes}")
        parts.append(
            f"CODE_STATS: {sas_meta.proc_step_count} PROC steps, "
            f"{sas_meta.data_step_count} DATA steps, "
            f"{len(sas_meta.macro_names)} macros"
        )

    if req.domain_context:
        parts.append(f"DOMAIN_CONTEXT: {req.domain_context}")
    if rag_ctx:
        parts.append(f"ADDITIONAL_CONTEXT:\n{rag_ctx}")
    parts += [
        "",
        "SOURCE_CONTENT:",
        "<<<",
        req.source_content,
        ">>>",
        "",
        "Return ONLY the diagram(s) as specified. No explanations.",
    ]
    return "\n".join(parts)


def _parse_provenance(diagram: str) -> dict[str, Any]:
    match = _PROVENANCE_RE.search(diagram)
    if not match:
        return {"prompt_version": None, "provenance_found": False}
    return {
        "prompt_version": match.group(1),
        "provenance_mode": match.group(2),
        "provenance_job": match.group(3).strip(),
        "provenance_found": True,
    }
