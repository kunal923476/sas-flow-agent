"""Shared test fixtures."""

from __future__ import annotations

from pathlib import Path

import pytest

FIXTURES_DIR = Path(__file__).parent / "fixtures"


@pytest.fixture()
def sample_sas() -> str:
    return (FIXTURES_DIR / "sample.sas").read_text(encoding="utf-8")


@pytest.fixture()
def functional_diagram_ok() -> str:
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
| - Customer portfolio data |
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


@pytest.fixture()
def technical_diagram_ok() -> str:
    return """\
```
+---------------------------+
| JOB TRIGGER               |
| - Job: CR_DAILY_METRICS   |
| - Schedule: Daily 02:00   |
| - Dependency: DATA_LOAD   |
+---------------------------+
            |
            v
+---------------------------+
| LIBNAME STATEMENTS        |
| - INLIB: /sas/data/input  |
| - OUTLIB: /sas/data/out   |
| - REFLIB: /sas/data/ref   |
+---------------------------+
            |
            v
+---------------------------+
| INPUT EXTRACTION          |
| - INLIB.PORTFOLIO_MASTER  |
| - REFLIB.RISK_PARAMS      |
| - WHERE EFF_DATE=TODAY    |
+---------------------------+
            |
            v
+---------------------------+
| TRANSFORMATION LAYER      |
| - DATA: filter/merge step |
| - PROC SQL: aggregations  |
| - %CALC_PD macro called   |
+---------------------------+
            |
            v
+---------------------------+
| VALIDATION & LOGGING      |
| - Row count assertions    |
| - %PUT log statements     |
| - Null/duplicate checks   |
+---------------------------+
            |
            v
+---------------------------+
| OUTPUT LOAD               |
| - OUTLIB.RISK_METRICS_OUT |
| - OUTLIB.AUDIT_LOG_DAILY  |
| - /reports/daily_risk.csv |
+---------------------------+
```"""
