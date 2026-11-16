-- PF-05  Paid trigger (Bluegrass): cumulative fee base may not exceed what the customer has paid
-- Returns one row per exception. Generated from sql/09_control_checks.sql by dbt/scripts/sync_from_sql.py
{{ config(tags=['control_check', 'pf']) }}

WITH c AS (
  SELECT partner_id, customer_name, period, cum_revenue_recognized, cum_cash_received,
         SUM(fee_base) OVER (PARTITION BY customer_id ORDER BY period) AS cum_fee_base
  FROM {{ source('raw_partners', 'partner_fee_calculation') }} WHERE partner_id = 'PTR-02')
SELECT * FROM c
WHERE cum_fee_base > LEAST(cum_revenue_recognized, cum_cash_received) + 0.01 AND period >= '{{ fy_start_period() }}'
ORDER BY customer_name, period
