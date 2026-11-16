-- U-03  Usage overage not invoiced within 40 days of the start of the usage month (billing lag)
-- Returns one row per exception. Generated from sql/10_added_controls.sql by dbt/scripts/sync_from_sql.py
{{ config(tags=['control_check', 'u']) }}

SELECT customer_name, contract_id, usage_month, usage_amount, billed_date
FROM {{ source('netsuite_reports', 'unbilled_schedule') }}
WHERE usage_month < '{{ close_period() }}'
  AND (billed_date IS NULL OR billed_date > DATE '{{ close_date() }}' OR DATEDIFF('day', CAST(usage_month || '-01' AS DATE), billed_date) > 40)
