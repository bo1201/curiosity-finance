-- U-01  Unbilled usage older than 60 days at year-end
-- Returns one row per exception. Generated from sql/09_control_checks.sql by dbt/scripts/sync_from_sql.py
{{ config(tags=['control_check', 'u']) }}

SELECT customer_name, usage_month, usage_amount, billed_date
FROM {{ source('netsuite_reports', 'unbilled_schedule') }}
WHERE billed_date IS NULL AND usage_month <= '{{ period_minus(2) }}'
