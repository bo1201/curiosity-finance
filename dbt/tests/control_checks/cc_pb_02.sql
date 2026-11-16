-- PB-02  Accrued benefits should clear every month (payroll accrual = provider bills)
-- Returns one row per exception. Generated from sql/09_control_checks.sql by dbt/scripts/sync_from_sql.py
{{ config(tags=['control_check', 'pb']) }}

SELECT period, ROUND(SUM(credit - debit), 2) AS net_2115_activity FROM {{ source('netsuite_reports', 'journal_entries') }}
WHERE account = '2115' GROUP BY period HAVING ABS(SUM(credit - debit)) > 0.005 ORDER BY period
