"""
PII masking middleware for request/response logging.

Masks common PII patterns in log output only — does NOT modify
the actual request/response body. This is a logging guard, not
an input sanitiser; the validation layer (G2) handles output PII.
"""

from __future__ import annotations

import re

# Patterns applied to string values before they reach log sinks
_MASKS: list[tuple[re.Pattern, str]] = [
    (re.compile(r"\b\d{9}\b"), "***SSN***"),
    (re.compile(r"\b\d{4}[\s-]\d{4}[\s-]\d{4}[\s-]\d{4}\b"), "***CARD***"),
    (re.compile(r"\b[a-zA-Z0-9._%+-]+@[a-zA-Z0-9.-]+\.[a-zA-Z]{2,}\b"), "***EMAIL***"),
    (re.compile(r"\b[A-Z]{2}\d{6,9}\b"), "***PASSPORT***"),
]


def mask_pii(text: str) -> str:
    """Return text with common PII patterns replaced by placeholders."""
    for pattern, replacement in _MASKS:
        text = pattern.sub(replacement, text)
    return text
