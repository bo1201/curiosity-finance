-- C-02  GL cash entries posted more than once (same reference, two JEs)
-- Returns one row per exception. Generated from sql/09_control_checks.sql by dbt/scripts/sync_from_sql.py
{{ config(tags=['control_check', 'c']) }}

SELECT reference, COUNT(DISTINCT je_id) AS je_count, SUM(debit - credit) AS gl_amount
FROM {{ source('netsuite_reports', 'journal_entries') }}
WHERE account = '1000' AND je_id <> 'JE-OB-20241231'
GROUP BY reference
HAVING COUNT(DISTINCT je_id) > 1
