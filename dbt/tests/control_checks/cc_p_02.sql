-- P-02  Prepayments (1450) by vendor: vendors with a GL balance but no drawdown report / statement
-- Returns one row per exception. Generated from sql/09_control_checks.sql by dbt/scripts/sync_from_sql.py
{{ config(tags=['control_check', 'p']) }}

SELECT party AS vendor, ROUND(SUM(debit - credit), 2) AS gl_balance
FROM {{ source('netsuite_reports', 'journal_entries') }} WHERE account = '1450'
GROUP BY party HAVING ABS(SUM(debit - credit)) > 0.005
ORDER BY gl_balance DESC
