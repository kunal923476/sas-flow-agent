"""Shared LLM caller used by all specialist agents."""
from __future__ import annotations

import json
import logging

from openai import AsyncOpenAI

from app.config import get_settings

logger = logging.getLogger(__name__)


async def call_agent(system_prompt: str, user_payload: dict, model: str | None = None) -> dict:
    """Call OpenAI with a strict JSON-output system prompt and return parsed dict."""
    settings = get_settings()
    client = AsyncOpenAI(api_key=settings.openai_api_key, max_retries=1)
    model = model or settings.openai_model

    response = await client.chat.completions.create(
        model=model,
        temperature=0,
        max_tokens=6000,
        messages=[
            {"role": "system", "content": system_prompt},
            {"role": "user", "content": json.dumps(user_payload)},
        ],
    )

    text = (response.choices[0].message.content or "").strip()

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
