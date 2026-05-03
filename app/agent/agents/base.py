"""Shared LLM caller used by all specialist agents."""
from __future__ import annotations

import json
import logging

from anthropic import AsyncAnthropic

from app.config import get_settings

logger = logging.getLogger(__name__)


async def call_agent(system_prompt: str, user_payload: dict, model: str | None = None) -> dict:
    """Call Anthropic with a strict JSON-output system prompt and return parsed dict."""
    settings = get_settings()
    client = AsyncAnthropic(api_key=settings.anthropic_api_key, max_retries=1)
    model = model or settings.anthropic_model

    response = await client.messages.create(
        model=model,
        max_tokens=6000,
        temperature=0,
        system=system_prompt,
        messages=[{"role": "user", "content": json.dumps(user_payload)}],
    )

    text = (response.content[0].text if response.content else "").strip()

    # Strip markdown code fences if the model wrapped the JSON
    if text.startswith("```"):
        lines = text.split("\n")
        inner = lines[1:]
        if inner and inner[-1].strip() == "```":
            inner = inner[:-1]
        text = "\n".join(inner).strip()

    try:
        return json.loads(text)
    except json.JSONDecodeError as exc:
        logger.warning("Agent JSON parse failed (model=%s): %s | text=%.300s", model, exc, text)
        raise ValueError(f"Agent returned non-JSON: {text[:300]}") from exc
