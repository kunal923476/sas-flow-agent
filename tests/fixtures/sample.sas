/**********************************************************************
* JOB: CR_DAILY_METRICS
* SCHEDULE: Daily 02:00 (Control-M)
* PURPOSE: Calculate daily credit risk metrics for Basel III reporting
***********************************************************************/

/* ── Library assignments ─────────────────────────────────────────── */
LIBNAME INLIB  '/sas/data/input';
LIBNAME OUTLIB '/sas/data/output';
LIBNAME REFLIB '/sas/data/reference';

/* ── Step 1: Extract active portfolio ───────────────────────────── */
DATA work.active_portfolio;
    SET INLIB.PORTFOLIO_MASTER;
    WHERE STATUS = 'ACTIVE'
      AND EFF_DATE = TODAY()
      AND PRODUCT_TYPE IN ('MORTGAGE', 'CORP_LOAN', 'REVOLVER');
    /* Retain running balance across accounts */
    RETAIN CUMULATIVE_EXPOSURE 0;
    CUMULATIVE_EXPOSURE + OUTSTANDING_BALANCE;
RUN;

/* ── Step 2: Merge with risk parameters ─────────────────────────── */
PROC SQL;
    CREATE TABLE work.enriched AS
    SELECT p.*,
           r.PD_VALUE,
           r.LGD_VALUE,
           r.EAD_CCF,
           p.OUTSTANDING_BALANCE * r.EAD_CCF AS EAD,
           p.OUTSTANDING_BALANCE * r.EAD_CCF * r.PD_VALUE * r.LGD_VALUE AS ECL
    FROM work.active_portfolio p
    LEFT JOIN REFLIB.RISK_PARAMS r
        ON p.PRODUCT_TYPE = r.PRODUCT_TYPE
       AND p.CREDIT_GRADE  = r.CREDIT_GRADE;
QUIT;

/* ── Step 3: Apply macro for PD calculations ────────────────────── */
%INCLUDE '/sas/macros/calc_pd.sas';
%CALC_PD(INDS=work.enriched, OUTDS=work.pd_adjusted, HORIZON=12);

/* ── Step 4: Aggregate by segment ───────────────────────────────── */
PROC MEANS DATA=work.pd_adjusted NOPRINT;
    CLASS PRODUCT_TYPE CREDIT_GRADE;
    VAR EAD ECL PD_VALUE;
    OUTPUT OUT=work.segment_summary
           SUM(EAD)=TOTAL_EAD
           MEAN(PD_VALUE)=AVG_PD
           SUM(ECL)=TOTAL_ECL;
RUN;

/* ── Step 5: Validation checks ──────────────────────────────────── */
%PUT NOTE: Checking row counts before output...;

PROC SQL NOPRINT;
    SELECT COUNT(*) INTO :input_cnt FROM work.enriched;
    SELECT COUNT(*) INTO :output_cnt FROM work.segment_summary;
QUIT;

%IF &input_cnt = 0 %THEN %DO;
    %PUT ERROR: No records in enriched dataset. Job aborted.;
    %ABORT CANCEL;
%END;

%PUT NOTE: Input rows=&input_cnt  Output rows=&output_cnt;

/* ── Step 6: Write outputs ───────────────────────────────────────── */
DATA OUTLIB.RISK_METRICS_OUT;
    SET work.segment_summary;
    REPORT_DATE = TODAY();
    JOB_RUN_ID  = "&SYSDATE9._CR_DAILY";
RUN;

PROC EXPORT DATA=work.segment_summary
    OUTFILE='/sas/reports/daily_risk_summary.csv'
    DBMS=CSV REPLACE;
RUN;

%PUT NOTE: CR_DAILY_METRICS completed successfully.;
