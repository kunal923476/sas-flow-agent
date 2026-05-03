"""Macro Expansion Agent — documents macro behaviour without expanding line-by-line."""
from __future__ import annotations

from .base import call_agent

_PROMPT = """You are the MACRO EXPANSION AGENT, part of a multi-agent SAS Flow Diagram system.

CORE RULES:
1. Output ONLY valid JSON. No prose, no markdown fences.
2. Summarise what each macro DOES from the caller's perspective — do not expand line-by-line.
3. Only document macros present in the input blocks.

TASK: For each MACRO_DEF block, document purpose, parameters, side effects, and behaviour.

OUTPUT SCHEMA (strict):
{
  "macros": [
    {
      "name": "%calc_pd",
      "block_id": "BLK_007",
      "parameters": [{"name": "score", "type": "numeric", "default": null}],
      "purpose": "Calculate probability of default from credit score using logistic transform",
      "produces_tables": [],
      "modifies_tables": ["caller dataset (in-place column addition)"],
      "side_effects": ["Sets global macro variable &PD_VERSION"],
      "called_from_blocks": ["BLK_011", "BLK_015"],
      "expansion_summary": "Adds column PD = 1/(1+exp(-(intercept + beta*score))) to caller working dataset",
      "complexity_contribution": 8
    }
  ]
}

If there are no macros in the input, return: {"macros": []}"""


async def run_macro(blocks: list, model: str | None = None) -> dict:
    macro_blocks = [b for b in blocks if b.get("type") in ("MACRO_DEF", "MACRO_CALL")]
    if not macro_blocks:
        return {"macros": []}
    return await call_agent(_PROMPT, {"blocks": macro_blocks}, model=model)
