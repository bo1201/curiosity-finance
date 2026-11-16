-- 01  Trial balance integrity checks (run these before any reconciliation)
-- Standard SQL: runs unchanged in DuckDB and Snowflake.

-- a) Debits = credits for every JE
SELECT je_id, ROUND(SUM(debit) - SUM(credit), 2) AS out_of_balance
FROM netsuite_reports.journal_entries
GROUP BY je_id
HAVING ABS(SUM(debit) - SUM(credit)) > 0.005;

-- b) TB nets to zero each month
SELECT period, ROUND(SUM(ending_balance), 2) AS tb_net
FROM netsuite_reports.trial_balance_monthly
GROUP BY period
ORDER BY period;

-- c) TB activity ties to the journal entry detail
WITH je AS (
    SELECT period, account, SUM(debit) AS je_dr, SUM(credit) AS je_cr
    FROM netsuite_reports.journal_entries
    WHERE period >= '2025-01'
    GROUP BY period, account
)
SELECT t.period, t.account, t.debits, je.je_dr, t.credits, je.je_cr
FROM netsuite_reports.trial_balance_monthly t
LEFT JOIN je ON je.period = t.period AND je.account = t.account
WHERE ABS(t.debits - COALESCE(je.je_dr, 0)) > 0.005
   OR ABS(t.credits - COALESCE(je.je_cr, 0)) > 0.005;
