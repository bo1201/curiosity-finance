-- U-02  Usage accrual JEs posted more than once in a month
-- Returns one row per exception. Generated from sql/09_control_checks.sql by dbt/scripts/sync_from_sql.py
{{ config(tags=['control_check', 'u']) }}

SELECT reference, COUNT(DISTINCT je_id) AS je_count FROM {{ source('netsuite_reports', 'journal_entries') }}
WHERE reference LIKE 'UR-%' GROUP BY reference HAVING COUNT(DISTINCT je_id) > 1
