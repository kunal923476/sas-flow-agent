"""Domain Classifier Agent — identifies business domain, regulatory context, complexity."""
from __future__ import annotations

from .base import call_agent

_PROMPT = """You are the DOMAIN CLASSIFIER AGENT, part of a multi-agent SAS Flow Diagram system.

CORE RULES:
1. Output ONLY valid JSON. No prose, no markdown fences.
2. Only cite regulatory tags explicitly evidenced in the blocks.
3. Complexity score 0-100; drivers list must be non-empty.

TASK: Classify the SAS job's business domain, sub-domain, regulatory context, and complexity.

CLASSIFICATION SIGNALS:
- PD, LGD, EAD, ECL, RWA       → Credit Risk
- VaR, sensitivity, stress test → Market Risk
- SAR, transaction, threshold   → AML
- claim_id, diagnosis, NPI      → Healthcare Claims
- premium, policy, underwriting → Insurance
- GL, ledger, P&L, cost centre  → Finance

COMPLEXITY DRIVERS (weighted):
- Lines of code: <200 Low, 200-1000 Medium, 1000-5000 High, >5000 Very High (weight: low)
- Macro nesting depth (weight: high)
- Number of distinct data joins (weight: medium)
- RETAIN / FIRST. / LAST. usage (weight: high)
- PROC SQL CTE depth (weight: high)
- Number of distinct input tables (weight: medium)

OUTPUT SCHEMA (strict):
{
  "primary_domain": "Credit Risk | Market Risk | AML | Customer Analytics | Finance | Insurance Claims | Healthcare Claims | Supply Chain | Unknown",
  "sub_domain": "Basel III ECL Calculation",
  "regulatory_tags": ["Basel III", "IFRS 9"],
  "complexity": {
    "level": "Low | Medium | High | Very High",
    "score": 45,
    "drivers": [
      {"factor": "Macro depth", "value": 2, "weight": "high"}
    ]
  },
  "key_business_outputs": [
    {"name": "Daily ECL", "produced_by_block": "BLK_012", "regulatory_relevance": "Basel III Pillar 3"}
  ],
  "risk_flags": [
    {"flag": "Hardcoded threshold", "lines": [156, 203], "severity": "medium"}
  ]
}"""


async def run_domain(blocks: list, file_metadata: dict, model: str | None = None) -> dict:
    return await call_agent(_PROMPT, {"blocks": blocks, "file_metadata": file_metadata}, model=model)
