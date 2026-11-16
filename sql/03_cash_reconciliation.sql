-- 03  WORKED EXAMPLE: Cash bank reconciliation at 10/31/2026
-- Pattern to reuse for every account:  GL balance  vs  independent source  ->  list the reconciling items.

-- a) Summary: GL vs bank
SELECT
    (SELECT ending_balance FROM netsuite_reports.trial_balance_monthly WHERE period = '2026-10' AND account = '1000') AS gl_balance,
    (SELECT ending_balance FROM raw_bank.bank_statement_month_end_balances WHERE statement_month = '2026-10') AS bank_balance,
    (SELECT ending_balance FROM netsuite_reports.trial_balance_monthly WHERE period = '2026-10' AND account = '1000')
  - (SELECT ending_balance FROM raw_bank.bank_statement_month_end_balances WHERE statement_month = '2026-10') AS difference;

-- b) Match GL cash lines to bank lines on reference + amount
WITH gl AS (
    SELECT reference, ROUND(SUM(debit - credit), 2) AS gl_amount, MIN(je_date) AS gl_date
    FROM netsuite_reports.journal_entries
    WHERE account = '1000' AND je_id <> 'JE-OB-20241231'
    GROUP BY reference
),
bk AS (
    SELECT COALESCE(reference, 'NO-REF-' || bank_txn_id) AS reference,
           ROUND(SUM(amount), 2) AS bank_amount, MIN(posted_date) AS bank_date, MIN(description) AS description
    FROM raw_bank.bank_statement
    GROUP BY 1
)
SELECT COALESCE(gl.reference, bk.reference) AS reference,
       gl.gl_date, gl.gl_amount, bk.bank_date, bk.bank_amount, bk.description,
       CASE
           WHEN gl.reference IS NULL                         THEN 'On bank, not in GL'
           WHEN bk.reference IS NULL                         THEN 'In GL, not on bank'
           WHEN bk.bank_date > DATE '2026-10-31'
            AND gl.gl_date <= DATE '2026-10-31'              THEN 'Timing - clears Nov-2026'
           WHEN ABS(gl.gl_amount - bk.bank_amount) > 0.005    THEN 'Amount mismatch'
       END AS reconciling_item
FROM gl
FULL OUTER JOIN bk ON gl.reference = bk.reference
WHERE (gl.reference IS NULL AND bk.bank_date <= DATE '2026-10-31')
   OR (bk.reference IS NULL AND gl.gl_date >= DATE '2025-01-01')
   OR (bk.bank_date > DATE '2026-10-31' AND gl.gl_date <= DATE '2026-10-31')
   OR ABS(COALESCE(gl.gl_amount, 0) - COALESCE(bk.bank_amount, 0)) > 0.005
ORDER BY reconciling_item, reference;
