/**********************************************************************
* JOB:         IFRS9_ECL_STAGING_ENGINE
* DOMAIN:      IFRS 9 / Credit Risk
* PURPOSE:     Monthly Expected Credit Loss staging and impairment
*              calculation covering all product types
* SCHEDULE:    1st business day monthly, 06:00 (Control-M)
* PREDECESSOR: PORTFOLIO_DATA_LOAD, RISK_PARAM_REFRESH
**********************************************************************/

/* ── Library Assignments ──────────────────────────────────────────── */
LIBNAME PORTLIB  '/sas/data/credit/portfolio';
LIBNAME PARAMLIB '/sas/data/credit/parameters';
LIBNAME REFLIB   '/sas/data/reference';
LIBNAME ECLOUT   '/sas/data/ifrs9/output';
LIBNAME ARCHLIB  '/sas/data/archive/ifrs9';

/* ── Global Parameters ────────────────────────────────────────────── */
%LET REPORT_DT   = 20250401;
%LET PREV_DT     = 20250301;
%LET HORIZON_12M = 12;
%LET HORIZON_LT  = 360;

/* ── Macro: Calculate Lifetime PD via Term Structure ─────────────── */
%MACRO CALC_LIFETIME_PD(INDS=, OUTDS=, HORIZON=);
    PROC SQL;
        CREATE TABLE &OUTDS AS
        SELECT  a.*,
                SUM(b.MARGINAL_PD)  AS LIFETIME_PD,
                MAX(b.MARGINAL_PD)  AS PEAK_ANNUAL_PD
        FROM    &INDS a
        LEFT JOIN PARAMLIB.PD_TERM_STRUCTURE b
            ON  a.CREDIT_GRADE  = b.CREDIT_GRADE
            AND b.PERIOD_MONTHS <= &HORIZON
        GROUP BY a.ACCOUNT_ID,    a.CREDIT_GRADE,
                 a.OUTSTANDING_BALANCE, a.PRODUCT_TYPE,
                 a.ORIGINATION_DT, a.MATURITY_DT,
                 a.DAYS_PAST_DUE,  a.COLLATERAL_VALUE,
                 a.LGD_MODEL,      a.EAD_CCF,
                 a.CURRENT_STAGE,  a.PD_12M,
                 a.ORIGINATION_PD, a.WATCHLIST_IND,
                 a.FORBEARANCE_IND, a.DAYS_IN_CURE,
                 a.LGD_FLOOR,      a.LGD_CAP;
    QUIT;
%MEND CALC_LIFETIME_PD;

/* ── Macro: Significant Increase in Credit Risk (SICR) Assessment ── */
%MACRO ASSESS_SICR(INDS=, OUTDS=, PD_THRESHOLD=0.01, DPD_THRESHOLD=30);
    DATA &OUTDS;
        SET &INDS;

        /* Quantitative triggers */
        SICR_PD_FLAG  = (PD_12M - ORIGINATION_PD > &PD_THRESHOLD);
        SICR_DPD_FLAG = (DAYS_PAST_DUE >= &DPD_THRESHOLD);

        /* Qualitative triggers */
        QUAL_FLAG = (WATCHLIST_IND = 'Y' OR FORBEARANCE_IND = 'Y');

        /* Final SICR — any trigger fires */
        SICR_FLAG = MAX(SICR_PD_FLAG, SICR_DPD_FLAG, QUAL_FLAG);

        /* Stage assignment per IFRS 9 */
        IF DAYS_PAST_DUE >= 90 OR CREDIT_GRADE IN ('D','E','F') THEN
            NEW_STAGE = 3;   /* Credit-impaired */
        ELSE IF SICR_FLAG = 1 THEN
            NEW_STAGE = 2;   /* Significant deterioration */
        ELSE
            NEW_STAGE = 1;   /* Performing */

        /* Stage 3 cure: 90-day probation before moving back */
        IF CURRENT_STAGE = 3 AND NEW_STAGE < 3 AND DAYS_IN_CURE < 90 THEN
            FINAL_STAGE = 3;
        ELSE
            FINAL_STAGE = NEW_STAGE;

        /* Track migration events for reporting */
        RETAIN STAGE_CHANGE_COUNT 0;
        IF FINAL_STAGE NE CURRENT_STAGE THEN STAGE_CHANGE_COUNT + 1;

        STAGE_MIGRATION = CATS(PUT(CURRENT_STAGE, 1.), '->', PUT(FINAL_STAGE, 1.));
    RUN;
%MEND ASSESS_SICR;

/* ── Step 1: Extract Active Portfolio with Risk Parameters ────────── */
PROC SQL;
    CREATE TABLE WORK.ACTIVE_PORTFOLIO AS
    SELECT  p.ACCOUNT_ID,
            p.CUSTOMER_ID,
            p.PRODUCT_TYPE,
            p.OUTSTANDING_BALANCE,
            p.CREDIT_GRADE,
            p.ORIGINATION_DT,
            p.MATURITY_DT,
            p.DAYS_PAST_DUE,
            p.WATCHLIST_IND,
            p.FORBEARANCE_IND,
            p.DAYS_IN_CURE,
            p.CURRENT_STAGE,
            p.COLLATERAL_VALUE,
            r.LGD_FLOOR,
            r.LGD_CAP,
            r.EAD_CCF,
            r.LGD_MODEL,
            r.ORIGINATION_PD
    FROM    PORTLIB.PORTFOLIO_MASTER p
    LEFT JOIN PARAMLIB.RISK_PARAMS r
        ON  p.PRODUCT_TYPE = r.PRODUCT_TYPE
        AND p.CREDIT_GRADE = r.CREDIT_GRADE
    WHERE   p.ACCOUNT_STATUS = 'ACTIVE'
        AND p.REPORT_DATE    = "&REPORT_DT"d
        AND p.PRODUCT_TYPE IN ('MORTGAGE','CORP_LOAN','REVOLVER',
                               'TERM_LOAN','TRADE_FINANCE');
QUIT;

/* ── Step 2: Calculate 12-Month PD from Term Structure ────────────── */
PROC SQL;
    CREATE TABLE WORK.PD_12M AS
    SELECT  a.ACCOUNT_ID,
            a.CREDIT_GRADE,
            SUM(b.MARGINAL_PD) AS PD_12M
    FROM    WORK.ACTIVE_PORTFOLIO a
    LEFT JOIN PARAMLIB.PD_TERM_STRUCTURE b
        ON  a.CREDIT_GRADE    = b.CREDIT_GRADE
        AND b.PERIOD_MONTHS  <= &HORIZON_12M
    GROUP BY a.ACCOUNT_ID, a.CREDIT_GRADE;
QUIT;

PROC SQL;
    CREATE TABLE WORK.PORT_WITH_PD AS
    SELECT a.*, b.PD_12M
    FROM   WORK.ACTIVE_PORTFOLIO a
    LEFT JOIN WORK.PD_12M b ON a.ACCOUNT_ID = b.ACCOUNT_ID;
QUIT;

/* ── Step 3: Lifetime PD (macro call) ─────────────────────────────── */
%CALC_LIFETIME_PD(
    INDS    = WORK.PORT_WITH_PD,
    OUTDS   = WORK.PORT_LIFETIME_PD,
    HORIZON = &HORIZON_LT
);

/* ── Step 4: SICR Assessment & Stage Assignment (macro call) ──────── */
%ASSESS_SICR(
    INDS          = WORK.PORT_LIFETIME_PD,
    OUTDS         = WORK.STAGED_PORTFOLIO,
    PD_THRESHOLD  = 0.01,
    DPD_THRESHOLD = 30
);

/* ── Step 5: EAD, LGD, and ECL Calculation ───────────────────────── */
DATA WORK.ECL_CALC;
    SET WORK.STAGED_PORTFOLIO;

    /* Exposure at Default */
    EAD = OUTSTANDING_BALANCE * EAD_CCF;

    /* Loss Given Default: collateral-adjusted, within bounds */
    RAW_LGD = 1 - (COLLATERAL_VALUE / MAX(EAD, 1));
    ADJ_LGD = MIN(MAX(RAW_LGD, LGD_FLOOR), LGD_CAP);

    /* Expected Credit Loss by stage */
    SELECT (FINAL_STAGE);
        WHEN (1) ECL = PD_12M   * ADJ_LGD * EAD;
        WHEN (2) ECL = LIFETIME_PD * ADJ_LGD * EAD;
        OTHERWISE ECL = ADJ_LGD * EAD;   /* Stage 3: full LGD applied */
    END;

    /* Present-value discount at effective interest rate */
    EIR    = 0.05;
    PV_ECL = ECL / (1 + EIR);

    /* Derived coverage ratio */
    COVERAGE_RATIO = ECL / MAX(EAD, 1);

    REPORT_DATE = "&REPORT_DT";
    FORMAT COVERAGE_RATIO PERCENT8.2;
RUN;

/* ── Step 6: Segment Summary via PROC MEANS ──────────────────────── */
PROC MEANS DATA=WORK.ECL_CALC NOPRINT;
    CLASS FINAL_STAGE PRODUCT_TYPE;
    VAR EAD ECL PV_ECL PD_12M LIFETIME_PD COVERAGE_RATIO;
    OUTPUT OUT=WORK.ECL_SUMMARY (DROP=_TYPE_ _FREQ_)
           SUM(EAD)            = TOTAL_EAD
           SUM(ECL)            = TOTAL_ECL
           SUM(PV_ECL)         = TOTAL_PV_ECL
           MEAN(PD_12M)        = AVG_PD_12M
           MEAN(LIFETIME_PD)   = AVG_LIFETIME_PD
           MEAN(COVERAGE_RATIO)= AVG_COVERAGE
           N(ACCOUNT_ID)       = ACCOUNT_COUNT;
RUN;

/* ── Step 7: Stage Migration Matrix vs Prior Month ────────────────── */
PROC SQL;
    CREATE TABLE WORK.MIGRATION_MATRIX AS
    SELECT  p.CURRENT_STAGE AS FROM_STAGE,
            c.FINAL_STAGE   AS TO_STAGE,
            COUNT(*)        AS ACCOUNT_COUNT,
            SUM(c.EAD)      AS TOTAL_EAD,
            SUM(c.ECL)      AS TOTAL_ECL
    FROM    WORK.ECL_CALC c
    LEFT JOIN PORTLIB.PORTFOLIO_MASTER p
        ON  c.ACCOUNT_ID  = p.ACCOUNT_ID
        AND p.REPORT_DATE = "&PREV_DT"d
    GROUP BY p.CURRENT_STAGE, c.FINAL_STAGE
    ORDER BY FROM_STAGE, TO_STAGE;
QUIT;

/* ── Step 8: Frequency Distribution ──────────────────────────────── */
PROC FREQ DATA=WORK.ECL_CALC;
    TABLES FINAL_STAGE * PRODUCT_TYPE / NOCUM NOPERCENT;
    TITLE 'IFRS 9 Stage Distribution by Product Type';
RUN;

/* ── Step 9: Sort by ECL Concentration ───────────────────────────── */
PROC SORT DATA=WORK.ECL_CALC;
    BY FINAL_STAGE DESCENDING ECL;
RUN;

/* ── Step 10: Value Labels ────────────────────────────────────────── */
PROC FORMAT;
    VALUE STAGEFMT
        1 = 'Stage 1 — 12M ECL'
        2 = 'Stage 2 — Lifetime ECL'
        3 = 'Stage 3 — Credit Impaired';
RUN;

/* ── Step 11: Validation — Row Counts and Null ECL Check ─────────── */
%PUT NOTE: =================================================;
%PUT NOTE: IFRS9_ECL_STAGING_ENGINE — VALIDATION CHECKS;
%PUT NOTE: =================================================;

PROC SQL NOPRINT;
    SELECT COUNT(*)  INTO :input_cnt  TRIMMED FROM WORK.ACTIVE_PORTFOLIO;
    SELECT COUNT(*)  INTO :ecl_cnt    TRIMMED FROM WORK.ECL_CALC;
    SELECT COUNT(*)  INTO :null_ecl   TRIMMED FROM WORK.ECL_CALC WHERE ECL IS NULL;
    SELECT SUM(ECL)  INTO :total_ecl  TRIMMED FROM WORK.ECL_CALC;
    SELECT COUNT(*)  INTO :stage3_cnt TRIMMED FROM WORK.ECL_CALC WHERE FINAL_STAGE = 3;
    SELECT COUNT(*)  INTO :stage2_cnt TRIMMED FROM WORK.ECL_CALC WHERE FINAL_STAGE = 2;
    SELECT COUNT(*)  INTO :stage1_cnt TRIMMED FROM WORK.ECL_CALC WHERE FINAL_STAGE = 1;
QUIT;

%IF &input_cnt NE &ecl_cnt %THEN %DO;
    %PUT ERROR: Row count mismatch! Input=&input_cnt  ECL=&ecl_cnt. Job aborted.;
    %ABORT CANCEL;
%END;

%IF &null_ecl > 0 %THEN
    %PUT WARNING: &null_ecl accounts have NULL ECL — check PARAMLIB.RISK_PARAMS coverage.;

%PUT NOTE: Input records   = &input_cnt;
%PUT NOTE: ECL records     = &ecl_cnt;
%PUT NOTE: Stage 1 count   = &stage1_cnt;
%PUT NOTE: Stage 2 count   = &stage2_cnt;
%PUT NOTE: Stage 3 count   = &stage3_cnt;
%PUT NOTE: Total ECL (GBP) = &total_ecl;

/* ── Step 12: Write Outputs ───────────────────────────────────────── */
DATA ECLOUT.ECL_RESULTS_&REPORT_DT;
    SET WORK.ECL_CALC;
    FORMAT FINAL_STAGE STAGEFMT.;
    RUN_TIMESTAMP = DATETIME();
    JOB_ID        = "IFRS9_ECL_&REPORT_DT";
RUN;

DATA ECLOUT.ECL_SUMMARY_&REPORT_DT;
    SET WORK.ECL_SUMMARY;
RUN;

DATA ECLOUT.MIGRATION_&REPORT_DT;
    SET WORK.MIGRATION_MATRIX;
RUN;

/* Archive monthly snapshot */
DATA ARCHLIB.ECL_ARCHIVE;
    SET ARCHLIB.ECL_ARCHIVE ECLOUT.ECL_RESULTS_&REPORT_DT;
RUN;

PROC EXPORT DATA=WORK.ECL_SUMMARY
    OUTFILE="/sas/reports/ifrs9/ecl_coverage_&REPORT_DT..csv"
    DBMS=CSV REPLACE;
RUN;

PROC EXPORT DATA=WORK.MIGRATION_MATRIX
    OUTFILE="/sas/reports/ifrs9/stage_migration_&REPORT_DT..csv"
    DBMS=CSV REPLACE;
RUN;

%PUT NOTE: IFRS9_ECL_STAGING_ENGINE completed. Total ECL = &total_ecl;
