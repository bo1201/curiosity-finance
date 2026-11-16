-- P-03  Vendor statement roll-forward: beginning balance must equal prior month's ending balance
-- Returns one row per exception. Generated from sql/09_control_checks.sql by dbt/scripts/sync_from_sql.py
{{ config(tags=['control_check', 'p']) }}

WITH s AS (SELECT statement_month, beginning_balance, ending_balance,
                  LAG(ending_balance) OVER (ORDER BY statement_month) AS prior_end,
                  LAG(statement_month) OVER (ORDER BY statement_month) AS prior_month
           FROM {{ source('raw_vendor_portals', 'vendor_statements_skydial') }})
SELECT statement_month, prior_month, prior_end, beginning_balance, ROUND(beginning_balance - prior_end, 2) AS gap
FROM s WHERE prior_end IS NOT NULL AND ABS(beginning_balance - prior_end) > 0.005
