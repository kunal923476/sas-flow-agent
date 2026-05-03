"""
OpenAI API Orchestrator — the core agent brain.

Design choices:
  • temperature=0 on gpt-4o / gpt-4o-mini for deterministic,
    audit-reproducible output.
  • o4-mini / o3 / o1 (reasoning models) omit temperature — they use
    OpenAI's built-in chain-of-thought; max_completion_tokens is used
    instead of max_tokens.
  • Validation retry loop: reject and re-prompt if the output fails
    structural checks.
  • OpenAI automatic prompt caching applies when the same prefix is
    reused within a context window (transparent, no explicit headers).
"""

from __future__ import annotations

import hashlib
import logging
import re
from typing import Any

_PROVENANCE_RE = re.compile(
    r"<!--\s*prompt:(v[\d.]+)\s*\|\s*mode:(\w+)\s*\|\s*job:([^->\s][^->]*?)\s*-->"
)

import openai
from openai import AsyncOpenAI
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

# Models that use reasoning (chain-of-thought) — no temperature, max_completion_tokens
_REASONING_PREFIXES = ("o1", "o3", "o4")


def _is_reasoning_model(model: str) -> bool:
    return model.startswith(_REASONING_PREFIXES)


class AgentOrchestrator:
    """Orchestrates diagram generation: preprocess → RAG → LLM → validate → return."""

    def __init__(self) -> None:
        self._settings = get_settings()
        self._client = AsyncOpenAI(
            api_key=self._settings.openai_api_key,
            max_retries=0,  # tenacity handles retries
        )

    # ── Public ──────────────────────────────────────────────────────────────

    async def generate(self, request: DiagramRequest) -> DiagramResponse:
        """Full pipeline: pre-process → RAG → LLM (with retry) → validate."""
        input_hash = _hash_input(request)

        # Pre-processing — must run before model selection so complexity informs the choice
        sas_meta: ParsedSASMetadata | None = None
        if request.source_type.value == "SAS_CODE":
            sas_meta = parse_sas_metadata(request.source_content)

        extra_meta = extract_metadata(request)
        complexity = sas_meta.estimated_complexity if sas_meta else "low"

        model, auto_promoted = self._select_model(request, complexity)
        rag_ctx = build_rag_context(request, sas_meta)

        user_message = _build_user_message(request, rag_ctx, sas_meta)

        # LLM call with validation retry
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
            return self._settings.openai_model_complex, False
        if req.use_bulk_model:
            return self._settings.openai_model_bulk, False
        if complexity == "high":
            # Auto-promote to the complex model for ambiguous/large SAS programs
            logger.info("Auto-promoting to complex model: complexity=%s", complexity)
            return self._settings.openai_model_complex, True
        return self._settings.openai_model, False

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
        """Single OpenAI API call with automatic retry on transient errors."""
        async for attempt in AsyncRetrying(
            retry=retry_if_exception_type(
                (openai.RateLimitError, openai.InternalServerError)
            ),
            stop=stop_after_attempt(self._settings.max_retries + 1),
            wait=wait_exponential(multiplier=1, min=2, max=60),
            reraise=True,
        ):
            with attempt:
                kwargs: dict[str, Any] = {
                    "model": model,
                    "messages": [
                        {"role": "system", "content": SYSTEM_PROMPT},
                        {"role": "user", "content": user_message},
                    ],
                }

                if _is_reasoning_model(model):
                    # Reasoning models (o4-mini, o3, o1) share max_completion_tokens
                    # across internal chain-of-thought AND the final reply.
                    # Using max_tokens (4096) leaves no budget for output after thinking.
                    kwargs["max_completion_tokens"] = self._settings.max_reasoning_tokens
                else:
                    # Standard models: temperature=0 → deterministic for audit
                    kwargs["max_tokens"] = self._settings.max_tokens
                    kwargs["temperature"] = self._settings.temperature

                response = await self._client.chat.completions.create(**kwargs)

        choice = response.choices[0]
        finish_reason = getattr(choice, "finish_reason", "unknown")
        text = choice.message.content

        if not text:
            raise ValueError(
                f"Model returned no content (finish_reason={finish_reason!r}). "
                f"Model: {model}. "
                "For reasoning models this usually means max_completion_tokens was too low."
            )

        # Extract OpenAI automatic cache hit stats (available on eligible models)
        cached_tokens = 0
        if (
            hasattr(response.usage, "prompt_tokens_details")
            and response.usage.prompt_tokens_details is not None
        ):
            cached_tokens = getattr(
                response.usage.prompt_tokens_details, "cached_tokens", 0
            ) or 0

        usage = {
            "input_tokens": response.usage.prompt_tokens,
            "output_tokens": response.usage.completion_tokens,
            "cache_read_input_tokens": cached_tokens,
            "cache_creation_input_tokens": 0,
        }
        return text, usage


# ── Helpers ──────────────────────────────────────────────────────────────────


def _hash_input(req: DiagramRequest) -> str:
    """SHA-256 of the normalised request for audit reproducibility."""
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

    # Give the LLM a concrete box-count target derived from static analysis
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
    """Extract prompt version and mode from the LLM-emitted provenance footer."""
    match = _PROVENANCE_RE.search(diagram)
    if not match:
        return {"prompt_version": None, "provenance_found": False}
    return {
        "prompt_version": match.group(1),
        "provenance_mode": match.group(2),
        "provenance_job": match.group(3).strip(),
        "provenance_found": True,
    }
