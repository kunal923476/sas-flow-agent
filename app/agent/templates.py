"""
ASCII reference templates embedded verbatim in the system prompt.

Three complete Functional+Technical pairs anchor the LLM to the
exact box-and-arrow style across Credit Risk, AML, and IFRS9 domains.
All content lines are ≤ 25 chars inside borders (27 with tolerance).
"""

# ── Credit Risk (primary reference) ──────────────────────────────────────────

FUNCTIONAL_TEMPLATE = """\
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
+---------------------------+"""

TECHNICAL_TEMPLATE = """\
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
+---------------------------+"""

# ── AML Transaction Monitoring (few-shot example 2) ──────────────────────────

AML_FUNCTIONAL_EXAMPLE = """\
SOURCE: AML transaction monitoring job — FUNCTIONAL diagram

+---------------------------+
| BUSINESS REQUIREMENT      |
| - Detect suspicious txns  |
| - Meet FATF / AML rules   |
| - Generate SAR reports    |
+---------------------------+
            |
            v
+---------------------------+
| INPUT DATA SOURCES        |
| - Daily transaction feed  |
| - Sanctions watchlist     |
| - Customer risk profiles  |
+---------------------------+
            |
            v
+---------------------------+
| DATA PREPARATION          |
| - Filter high-value txns  |
| - Match against watchlist |
| - Enrich with KYC data    |
+---------------------------+
            |
            v
+---------------------------+
| BUSINESS RULES            |
| - Threshold: > 10,000     |
| - Jurisdiction risk tier  |
| - 3-day velocity check    |
+---------------------------+
            |
            v
+---------------------------+
| AGGREGATION & CALCS       |
| - Sum txns per customer   |
| - Risk score calculation  |
| - Alert tier assignment   |
+---------------------------+
            |
            v
+---------------------------+
| OUTPUT GENERATION         |
| - SAR alert report        |
| - Compliance dashboard    |
| - Regulator data feed     |
+---------------------------+"""

AML_TECHNICAL_EXAMPLE = """\
SOURCE: AML transaction monitoring job — TECHNICAL diagram

+---------------------------+
| JOB TRIGGER               |
| - Job: AML_TXN_MONITOR    |
| - Schedule: Daily 03:00   |
| - Control-M: AML_CHAIN    |
+---------------------------+
            |
            v
+---------------------------+
| LIBNAME STATEMENTS        |
| - TXNLIB: /sas/txn        |
| - WATCHLIB: /sas/watch    |
| - OUTLIB: /sas/aml/out    |
+---------------------------+
            |
            v
+---------------------------+
| INPUT EXTRACTION          |
| - TXNLIB.DAILY_TXN        |
| - WATCHLIB.SANCTIONS      |
| - WHERE TXN_AMT > 10000   |
+---------------------------+
            |
            v
+---------------------------+
| TRANSFORMATION LAYER      |
| - DATA: txn + KYC merge   |
| - %RISK_SCORE macro       |
| - PROC SQL: velocity agg  |
+---------------------------+
            |
            v
+---------------------------+
| VALIDATION & LOGGING      |
| - :input_cnt vs :match_cnt|
| - %PUT total alerts found |
| - Null watchlist check    |
+---------------------------+
            |
            v
+---------------------------+
| OUTPUT LOAD               |
| - OUTLIB.AML_ALERTS       |
| - /reports/sar_daily.csv  |
| - PROC EXPORT: CSV output |
+---------------------------+"""

# ── IFRS9 Expected Credit Loss (few-shot example 3) ──────────────────────────

IFRS9_FUNCTIONAL_EXAMPLE = """\
SOURCE: IFRS9 Expected Credit Loss calculation — FUNCTIONAL diagram

+---------------------------+
| BUSINESS REQUIREMENT      |
| - Calculate ECL provision |
| - IFRS 9 stage allocation |
| - Quarterly submission    |
+---------------------------+
            |
            v
+---------------------------+
| INPUT DATA SOURCES        |
| - Loan portfolio data     |
| - Macro-econ forecasts    |
| - Historical default rates|
+---------------------------+
            |
            v
+---------------------------+
| DATA PREPARATION          |
| - Allocate IFRS 9 stages  |
| - Identify SICR triggers  |
| - Apply macro overlays    |
+---------------------------+
            |
            v
+---------------------------+
| BUSINESS RULES            |
| - 30 DPD: Stage 1 to 2   |
| - 90 DPD: Stage 2 to 3   |
| - Forward-looking weight  |
+---------------------------+
            |
            v
+---------------------------+
| AGGREGATION & CALCS       |
| - 12-mth PD x LGD x EAD  |
| - Lifetime ECL for Stg 3  |
| - Portfolio-level rollup  |
+---------------------------+
            |
            v
+---------------------------+
| OUTPUT GENERATION         |
| - IFRS 9 disclosure pack  |
| - Finance ledger entries  |
| - Regulatory submission   |
+---------------------------+"""

IFRS9_TECHNICAL_EXAMPLE = """\
SOURCE: IFRS9 Expected Credit Loss calculation — TECHNICAL diagram

+---------------------------+
| JOB TRIGGER               |
| - Job: IFRS9_ECL_CALC     |
| - Qtrly month-end run     |
| - Predecessor: PD_MODEL   |
+---------------------------+
            |
            v
+---------------------------+
| LIBNAME STATEMENTS        |
| - LOANLIB: /sas/loans     |
| - MOELIB: /sas/economics  |
| - OUTLIB: /sas/ifrs9/out  |
+---------------------------+
            |
            v
+---------------------------+
| INPUT EXTRACTION          |
| - LOANLIB.LOAN_MASTER     |
| - MOELIB.MACRO_SCENARIOS  |
| - WHERE RPT_DT=QTR_END    |
+---------------------------+
            |
            v
+---------------------------+
| TRANSFORMATION LAYER      |
| - %STAGE_ALLOC macro      |
| - PROC SQL: ECL formula   |
| - DATA: overlay adjustment|
+---------------------------+
            |
            v
+---------------------------+
| VALIDATION & LOGGING      |
| - Stage count assertions  |
| - ECL movement threshold  |
| - %PUT total provision    |
+---------------------------+
            |
            v
+---------------------------+
| OUTPUT LOAD               |
| - OUTLIB.ECL_PROVISION    |
| - PROC EXPORT: GL feed    |
| - /reports/ifrs9_qtr.xlsx |
+---------------------------+"""
