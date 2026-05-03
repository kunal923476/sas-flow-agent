"""
Integration-style tests for the orchestrator.

These tests mock the OpenAI client so no real API calls are made.
"""

from __future__ import annotations

from unittest.mock import AsyncMock, MagicMock, patch

import pytest

from app.agent.models import DiagramMode, DiagramRequest, SourceType
from app.agent.orchestrator import AgentOrchestrator, _build_user_message, _hash_input


# ── Unit tests (no API calls) ─────────────────────────────────────────────────

def test_hash_input_is_deterministic() -> None:
    req = DiagramRequest(
        mode=DiagramMode.FUNCTIONAL,
        job_name="TEST_JOB",
        source_type=SourceType.SAS_CODE,
        source_content="DATA work.x; SET a; RUN;",
    )
    h1 = _hash_input(req)
    h2 = _hash_input(req)
    assert h1 == h2
    assert len(h1) == 64  # SHA-256 hex


def test_hash_changes_with_content() -> None:
    base = dict(
        mode=DiagramMode.FUNCTIONAL,
        job_name="JOB",
        source_type=SourceType.SAS_CODE,
        source_content="DATA a; RUN;",
    )
    req1 = DiagramRequest(**base)
    req2 = DiagramRequest(**{**base, "source_content": "DATA b; RUN;"})
    assert _hash_input(req1) != _hash_input(req2)


def test_build_user_message_contains_mode() -> None:
    req = DiagramRequest(
        mode=DiagramMode.TECHNICAL,
        job_name="MY_JOB",
        source_type=SourceType.BRD,
        source_content="Calculate daily PD.",
    )
    msg = _build_user_message(req, rag_ctx="")
    assert "MODE: TECHNICAL" in msg
    assert "JOB_NAME: MY_JOB" in msg
    assert "Calculate daily PD." in msg


def test_build_user_message_includes_rag() -> None:
    req = DiagramRequest(
        mode=DiagramMode.FUNCTIONAL,
        job_name="JOB",
        source_type=SourceType.SAS_CODE,
        source_content="some code",
    )
    msg = _build_user_message(req, rag_ctx="DOMAIN GLOSSARY:\n  PD: Probability of Default")
    assert "ADDITIONAL_CONTEXT" in msg
    assert "Probability of Default" in msg


def test_build_user_message_domain_context() -> None:
    req = DiagramRequest(
        mode=DiagramMode.BOTH,
        job_name="JOB",
        source_type=SourceType.DESCRIPTION,
        source_content="AML transaction monitor",
        domain_context="AML",
    )
    msg = _build_user_message(req, rag_ctx="")
    assert "DOMAIN_CONTEXT: AML" in msg


@pytest.mark.asyncio
async def test_orchestrator_generate_calls_llm(
    functional_diagram_ok: str,
    sample_sas: str,
) -> None:
    """Ensure generate() wires pre-processing → LLM → validation correctly."""
    from app.config import Settings

    # Build a mock OpenAI response matching the SDK structure
    mock_usage = MagicMock()
    mock_usage.prompt_tokens = 500
    mock_usage.completion_tokens = 200
    mock_usage.prompt_tokens_details = MagicMock(cached_tokens=450)

    mock_choice = MagicMock()
    mock_choice.message.content = functional_diagram_ok

    mock_response = MagicMock()
    mock_response.choices = [mock_choice]
    mock_response.usage = mock_usage

    fake_settings = Settings(
        _env_file=None,
        openai_api_key="test-key",
        api_keys="test-key",
    )

    with patch("app.agent.orchestrator.get_settings", return_value=fake_settings), \
         patch("app.agent.orchestrator.AsyncOpenAI") as mock_client_cls:
        mock_client = MagicMock()
        mock_client_cls.return_value = mock_client
        mock_client.chat.completions.create = AsyncMock(return_value=mock_response)

        orchestrator = AgentOrchestrator()
        req = DiagramRequest(
            mode=DiagramMode.FUNCTIONAL,
            job_name="CR_DAILY_METRICS",
            source_type=SourceType.SAS_CODE,
            source_content=sample_sas,
        )
        resp = await orchestrator.generate(req)

    assert resp.job_name == "CR_DAILY_METRICS"
    assert resp.validation_passed is True
    assert resp.input_tokens == 500
    assert resp.cache_read_tokens == 450
    assert len(resp.input_hash) == 64
