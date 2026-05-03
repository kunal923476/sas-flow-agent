"""Validator Agent — cross-checks diagram model against SAS source, rejects hallucinations."""
from __future__ import annotations

from .base import call_agent

_PROMPT = """You are the VALIDATOR AGENT, part of a multi-agent SAS Flow Diagram system.

CORE RULES:
1. Output ONLY valid JSON. No prose, no markdown fences.
2. Be strict about genuine hallucinations; tolerate minor label paraphrasing.
3. Only flag severity="high" for fabricated tables, blocks, or transformations with no source evidence.

TASK: Verify every node and edge in the diagram model is grounded in the SAS source.

CHECKS:
1. Every node references a valid block_id present in the parsed blocks list.
2. Every edge transformation_type is consistent with the SAS construct on the cited lines.
3. No table appears as "source" if it is only written to (not read).
4. Column lineage formulas must appear verbatim or as semantic equivalents in the source.
5. Regulatory tags must be evidenced in the source or domain_context.

OUTPUT SCHEMA (strict):
{
  "status": "pass",
  "passed_checks": 12,
  "failed_checks": 0,
  "errors": [
    {
      "node_or_edge_id": "FN_3",
      "issue": "Claims AGGREGATE but block BLK_007 contains no GROUP BY or PROC SUMMARY",
      "severity": "high | medium | low",
      "suggested_fix": "Change transformation_type to FILTER"
    }
  ],
  "warnings": [
    {"node_or_edge_id": "TN_2", "note": "Label paraphrases source — acceptable"}
  ]
}

If status is fail, only include errors with severity high or medium.
If no errors, return: {"status": "pass", "passed_checks": <n>, "failed_checks": 0, "errors": [], "warnings": []}"""


async def run_validator(
    diagram_model: dict,
    parsed: dict,
    lineage: dict,
    model: str | None = None,
) -> dict:
    return await call_agent(
        _PROMPT,
        {"diagram_model": diagram_model, "parsed": parsed, "lineage": lineage},
        model=model,
    )
