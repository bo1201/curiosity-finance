-- FX-01  Month-over-month flux > 25% and > $25K on P&L lines (explain each: legitimate vs error)
-- Returns one row per exception. Generated from sql/09_control_checks.sql by dbt/scripts/sync_from_sql.py
{{ config(tags=['control_check', 'fx']) }}

WITH m AS (SELECT period, account, account_name, debits - credits AS amt FROM {{ source('netsuite_reports', 'trial_balance_monthly') }} WHERE statement = 'PL'),
f AS (SELECT *, LAG(amt) OVER (PARTITION BY account ORDER BY period) AS prior FROM m)
SELECT period, account, account_name, ROUND(prior, 0) AS prior_month, ROUND(amt, 0) AS current_month
FROM f WHERE prior IS NOT NULL AND ABS(amt - prior) > 25000 AND ABS(amt - prior) > 0.25 * ABS(prior)
ORDER BY period, account
