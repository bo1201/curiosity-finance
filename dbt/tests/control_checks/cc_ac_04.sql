-- AC-04  Wage accrual must exist at every month-end (biweekly payroll always straddles month-end)
-- Returns one row per exception. Generated from sql/09_control_checks.sql by dbt/scripts/sync_from_sql.py
{{ config(tags=['control_check', 'ac']) }}

SELECT period, ending_balance FROM {{ source('netsuite_reports', 'trial_balance_monthly') }}
WHERE account = '2110' AND period BETWEEN '{{ fy_start_period() }}' AND '{{ close_period() }}' AND ABS(ending_balance) < 0.005
