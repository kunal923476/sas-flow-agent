"""
Request-level metadata extractor.

Derives extra context fields from a DiagramRequest that are stored
in DiagramResponse.metadata — useful for audit trail enrichment and
downstream reporting.
"""

from __future__ import annotations

import re
from typing import Any

from app.agent.models import DiagramRequest


def extract_metadata(request: DiagramRequest) -> dict[str, Any]:
    """Return a flat dict of derived metadata from the request."""
    content = request.source_content
    word_count = len(content.split())
    line_count = content.count("\n") + 1

    return {
        "source_type": request.source_type.value,
        "mode": request.mode.value,
        "domain_context": request.domain_context,
        "source_char_count": len(content),
        "source_line_count": line_count,
        "source_word_count": word_count,
        "contains_pii_risk": _has_pii_risk(content),
        "detected_domain": _detect_domain(content, request.domain_context),
    }


_PII_PATTERNS = [
    re.compile(r"\b\d{9}\b"),                          # SSN-like 9-digit
    re.compile(r"\b[A-Z]{2}\d{6,9}\b"),                # passport-style
    re.compile(r"\b\d{4}[\s-]\d{4}[\s-]\d{4}[\s-]\d{4}\b"),  # card numbers
    re.compile(r"\b[a-zA-Z0-9._%+-]+@[a-zA-Z0-9.-]+\.[a-zA-Z]{2,}\b"),  # email
]

_DOMAIN_KEYWORDS: dict[str, list[str]] = {
    "Credit Risk": ["credit risk", "pd ", "lgd", "ead", "probability of default",
                    "exposure at default", "basel", "irb", "rwa"],
    "AML": ["aml", "anti-money laundering", "suspicious", "sar", "kyc",
             "know your customer", "fatf"],
    "IFRS9": ["ifrs9", "ifrs 9", "ecl", "expected credit loss", "stage 1",
               "stage 2", "stage 3", "lifetime pd"],
    "Treasury": ["treasury", "fx", "foreign exchange", "swap", "derivative",
                  "hedging", "mtm", "mark to market"],
    "Retail Banking": ["retail", "mortgage", "personal loan", "overdraft",
                        "current account", "savings"],
    "Regulatory": ["regulatory", "frtb", "mifid", "ccar", "dfast", "lcr", "nsfr"],
}


def _has_pii_risk(content: str) -> bool:
    for pattern in _PII_PATTERNS:
        if pattern.search(content):
            return True
    return False


def _detect_domain(content: str, domain_context: str | None) -> str:
    if domain_context:
        return domain_context
    lower = content.lower()
    scores: dict[str, int] = {}
    for domain, keywords in _DOMAIN_KEYWORDS.items():
        scores[domain] = sum(1 for kw in keywords if kw in lower)
    best = max(scores, key=lambda d: scores[d])
    return best if scores[best] > 0 else "General"
