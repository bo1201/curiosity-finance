-- AC-03  Legal accrual vs law firm estimate, every month
-- Returns one row per exception. Generated from sql/09_control_checks.sql by dbt/scripts/sync_from_sql.py
{{ config(tags=['control_check', 'ac']) }}

SELECT e.service_month, e.estimated_fees,
       (SELECT -ending_balance FROM {{ source('netsuite_reports', 'trial_balance_monthly') }} t WHERE t.period = e.service_month AND t.account = '2100') AS gl_accrual
FROM {{ source('raw_vendor_portals', 'legal_fee_estimates') }} e
WHERE e.service_month BETWEEN '{{ fy_start_period() }}' AND '{{ close_period() }}'
  AND ABS(e.estimated_fees + (SELECT ending_balance FROM {{ source('netsuite_reports', 'trial_balance_monthly') }} t WHERE t.period = e.service_month AND t.account = '2100')) > 1000
