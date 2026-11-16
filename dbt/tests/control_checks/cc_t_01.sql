-- T-01  Sales tax returns: tax reported vs tax collected per billing
-- Returns one row per exception. Generated from sql/09_control_checks.sql by dbt/scripts/sync_from_sql.py
{{ config(tags=['control_check', 't']) }}

SELECT state, period, tax_collected_per_billing, tax_reported_on_return,
       ROUND(tax_collected_per_billing - tax_reported_on_return, 2) AS unreported
FROM {{ source('netsuite_reports', 'sales_tax_returns') }} WHERE status = 'Filed' AND ABS(tax_collected_per_billing - tax_reported_on_return) > 0.005
