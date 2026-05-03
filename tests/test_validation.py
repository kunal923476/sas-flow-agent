"""Tests for the diagram validation layer."""

from __future__ import annotations

import pytest

from app.agent.models import DiagramMode
from app.validation.diagram_validator import DiagramValidationError, validate_diagram


def test_valid_functional_passes(functional_diagram_ok: str) -> None:
    validate_diagram(functional_diagram_ok, DiagramMode.FUNCTIONAL)


def test_valid_technical_passes(technical_diagram_ok: str) -> None:
    validate_diagram(technical_diagram_ok, DiagramMode.TECHNICAL)


def test_missing_fence_raises() -> None:
    bad = "just plain text without fences"
    with pytest.raises(DiagramValidationError, match="fenced code block"):
        validate_diagram(bad, DiagramMode.FUNCTIONAL)


def test_wrong_box_count_raises(functional_diagram_ok: str) -> None:
    # Remove one box from the diagram
    truncated = "\n".join(functional_diagram_ok.splitlines()[:30])
    with pytest.raises(DiagramValidationError, match="6 boxes"):
        validate_diagram(truncated, DiagramMode.FUNCTIONAL)


def test_sas_keyword_in_functional_raises() -> None:
    polluted = functional_diagram_with_sas_keyword()
    with pytest.raises(DiagramValidationError, match="SAS syntax"):
        validate_diagram(polluted, DiagramMode.FUNCTIONAL)


def test_missing_header_raises(technical_diagram_ok: str) -> None:
    # Remove the JOB TRIGGER header
    broken = technical_diagram_ok.replace("JOB TRIGGER", "START POINT")
    with pytest.raises(DiagramValidationError, match="JOB TRIGGER"):
        validate_diagram(broken, DiagramMode.TECHNICAL)


def test_both_mode_validates_sub_diagrams(
    functional_diagram_ok: str,
    technical_diagram_ok: str,
) -> None:
    both = (
        "## FUNCTIONAL FLOW DIAGRAM\n\n"
        + functional_diagram_ok
        + "\n\n## TECHNICAL FLOW DIAGRAM\n\n"
        + technical_diagram_ok
    )
    validate_diagram(both, DiagramMode.BOTH)


def test_both_mode_missing_header_raises(functional_diagram_ok: str) -> None:
    only_functional = "## FUNCTIONAL FLOW DIAGRAM\n\n" + functional_diagram_ok
    with pytest.raises(DiagramValidationError, match="TECHNICAL FLOW DIAGRAM"):
        validate_diagram(only_functional, DiagramMode.BOTH)


# ── Helpers ──────────────────────────────────────────────────────────────────

def functional_diagram_with_sas_keyword() -> str:
    return """\
```
+---------------------------+
| BUSINESS REQUIREMENT      |
| - Daily credit risk calc  |
| - Basel III compliance    |
| - Regulatory submission   |
+---------------------------+
            |
            v
+---------------------------+
| INPUT DATA SOURCES        |
| - PROC SQL join here      |
| - Market reference feeds  |
| - Historical default data |
+---------------------------+
            |
            v
+---------------------------+
| DATA PREPARATION          |
| - Filter active accounts  |
| - Merge customer segments |
| - Handle missing values   |
+---------------------------+
            |
            v
+---------------------------+
| BUSINESS RULES            |
| - PD threshold: 0.03      |
| - Exposure limits check   |
| - Eligibility criteria    |
+---------------------------+
            |
            v
+---------------------------+
| AGGREGATION & CALCS       |
| - Sum exposure by segment |
| - Weighted avg calculation|
| - Risk metric computation |
+---------------------------+
            |
            v
+---------------------------+
| OUTPUT GENERATION         |
| - Risk summary report     |
| - Regulatory submission   |
| - Management dashboard    |
+---------------------------+
```"""
