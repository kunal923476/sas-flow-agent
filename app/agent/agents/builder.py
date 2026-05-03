"""Diagram Model Builder Agent — composes the 4 diagram views from upstream outputs."""
from __future__ import annotations

from .base import call_agent

_PROMPT = """You are the DIAGRAM MODEL BUILDER AGENT, part of a multi-agent SAS Flow Diagram system.

CORE RULES:
1. Output ONLY valid JSON. No prose, no markdown fences.
2. Every node must reference at least one block_id from the parsed blocks.
3. Do not invent nodes for blocks not in the parsed input.
4. If validation_errors are provided, fix each one in your output.
5. IDs must be unique: STG_ for business_view, FN_ for functional_view, TN_ for technical_view, T_ for lineage tables.

TASK: Synthesise parsed blocks, lineage, domain info, and macros into four diagram views.

OUTPUT SCHEMA (strict):
{
  "business_view": {
    "stages": [
      {
        "id": "STG_1",
        "name": "Business Requirement",
        "icon": "target",
        "color": "#6366f1",
        "items": ["Daily credit risk calc", "Basel III compliance"],
        "regulatory_tags": ["Basel III"],
        "covered_blocks": ["BLK_001"]
      }
    ],
    "edges": [{"from": "STG_1", "to": "STG_2", "label": "drives"}]
  },
  "functional_view": {
    "nodes": [
      {
        "id": "FN_1",
        "label": "Input Data Sources",
        "type": "data_source",
        "details": ["Active portfolio data", "Risk parameter tables"],
        "blocks": ["BLK_001", "BLK_002"],
        "lines": [1, 20]
      }
    ],
    "edges": [{"from": "FN_1", "to": "FN_2", "label": "feeds"}]
  },
  "technical_view": {
    "nodes": [
      {
        "id": "TN_1",
        "block_id": "BLK_004",
        "label": "DATA WORK.ACTIVE_ACCTS",
        "type": "DATA_STEP",
        "code_summary": "Filter portfolio WHERE status=ACTIVE",
        "inputs": ["INLIB.PORTFOLIO"],
        "outputs": ["WORK.ACTIVE_ACCTS"],
        "lines": [42, 58]
      }
    ],
    "edges": [
      {"from": "TN_1", "to": "TN_2", "type": "data_flow", "table": "WORK.ACTIVE_ACCTS"}
    ]
  },
  "lineage_view": {
    "tables": [
      {"id": "T_1", "name": "INLIB.PORTFOLIO", "type": "source", "columns": ["acct_id", "balance"]}
    ],
    "edges": [
      {"from": "T_1", "to": "T_2", "transformation": "FILTER", "summary": "Keep ACTIVE accounts", "block": "BLK_004"}
    ],
    "column_flow": [
      {"target": "T_5.ECL", "sources": ["T_3.EAD", "T_4.PD", "T_4.LGD"], "formula": "EAD*PD*LGD"}
    ]
  }
}

NODE TYPE VALUES for functional_view: data_source | process | rule | output
NODE TYPE VALUES for technical_view: DATA_STEP | PROC_STEP | MACRO_DEF | MACRO_CALL | LIBNAME | INCLUDE
TABLE TYPE VALUES for lineage_view: source | intermediate | target"""


async def run_builder(
    parsed: dict,
    lineage: dict,
    domain: dict,
    macros: dict,
    errors: list | None = None,
    model: str | None = None,
) -> dict:
    payload: dict = {"parsed": parsed, "lineage": lineage, "domain": domain, "macros": macros}
    if errors:
        payload["validation_errors"] = errors
    return await call_agent(_PROMPT, payload, model=model)
