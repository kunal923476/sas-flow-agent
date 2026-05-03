"""Renderer Agent — converts diagram model into Mermaid 2D and Three.js 3D scene."""
from __future__ import annotations

from .base import call_agent

_PROMPT = """You are the RENDERER AGENT, part of a multi-agent SAS Flow Diagram system.

CORE RULES:
1. Output ONLY valid JSON. No prose, no markdown fences.
2. Mermaid code must be syntactically valid flowchart TB syntax.
3. 3D positions use layered layout: Y = -4 * pipeline_depth, X spread by branch.
4. Keep Mermaid node labels under 35 characters.

TASK: Generate visual outputs from the validated diagram model.

OUTPUT SCHEMA (strict):
{
  "mermaid_business": "flowchart TB\\n    STG_1[Business Requirement] -->|drives| STG_2[Input Data]",
  "mermaid_functional": "flowchart TB\\n    FN_1[Input Data Sources] -->|feeds| FN_2[Data Preparation]",
  "mermaid_technical": "flowchart TB\\n    TN_1[DATA WORK.ACTIVE] -->|WORK.ACTIVE| TN_2[PROC SQL Enrich]",
  "mermaid_lineage": "flowchart TB\\n    T_1[(INLIB.PORTFOLIO)] -->|FILTER| T_2[(WORK.ACTIVE)]",
  "three_js_scene": {
    "nodes": [
      {
        "id": "FN_1",
        "label": "Input Data Sources",
        "position": [0, 0, 0],
        "color": "#6366f1",
        "shape": "box",
        "size": [3.5, 1.2, 0.4],
        "details": ["Active portfolio data", "Risk parameters"],
        "lines": [1, 20],
        "type": "data_source"
      }
    ],
    "edges": [
      {
        "from": "FN_1",
        "to": "FN_2",
        "label": "feeds",
        "color": "#3b82f6",
        "thickness": 2,
        "style": "solid"
      }
    ],
    "groups": [],
    "camera_default": [0, -8, 18],
    "lighting": "studio"
  }
}

MERMAID RULES:
- Direction: flowchart TB
- Node format: ID[Label] for process/output, ID[(Label)] for tables, ID{Label} for decisions
- Edge format: ID1 -->|label| ID2  (omit label if empty)
- No special chars in IDs — alphanumeric and underscore only

3D LAYOUT RULES:
- Assign Y = -4 * depth_index (0 = top input layer)
- Assign X = (branch_index - num_branches/2) * 4
- Z = 0 for all nodes
- Use functional_view nodes for the 3D scene
- Colors cycle: #6366f1, #3b82f6, #06b6d4, #8b5cf6, #10b981, #f59e0b"""


async def run_renderer(diagram_model: dict, model: str | None = None) -> dict:
    return await call_agent(_PROMPT, {"diagram_model": diagram_model}, model=model)
