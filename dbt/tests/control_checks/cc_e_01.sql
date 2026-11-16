-- E-01  Stock comp by grant: Carta ASC 718 report vs the cost table used for the GL, FY2026 YTD
-- Returns one row per exception. Generated from sql/09_control_checks.sql by dbt/scripts/sync_from_sql.py
{{ config(tags=['control_check', 'e']) }}

WITH c AS (SELECT grant_id, SUM(expense) AS carta FROM {{ source('raw_carta', 'equity_sbc_expense') }} WHERE month LIKE '{{ fy_year() }}%' GROUP BY 1),
t AS (SELECT grant_id, SUM(expense) AS cost_table FROM {{ source('raw_carta', 'equity_sbc_cost_table') }} WHERE month LIKE '{{ fy_year() }}%' GROUP BY 1)
SELECT COALESCE(c.grant_id, t.grant_id) AS grant_id, ROUND(c.carta, 2) AS carta, ROUND(t.cost_table, 2) AS cost_table,
       ROUND(COALESCE(t.cost_table, 0) - COALESCE(c.carta, 0), 2) AS difference
FROM c FULL OUTER JOIN t ON t.grant_id = c.grant_id
WHERE ABS(COALESCE(t.cost_table, 0) - COALESCE(c.carta, 0)) > 0.005
