-- E-02  Stock compensation booked to APIC vs Carta ASC 718 report, by month (2025+)
-- Returns one row per exception. Generated from sql/10_added_controls.sql by dbt/scripts/sync_from_sql.py
{{ config(tags=['control_check', 'e']) }}

WITH c AS (SELECT month, SUM(expense) AS carta FROM {{ source('raw_carta', 'equity_sbc_expense') }} WHERE month BETWEEN '{{ prior_fy_start_period() }}' AND '{{ close_period() }}' GROUP BY 1),
     g AS (SELECT SUBSTR(reference, 5, 7) AS month, -SUM(debit - credit) AS booked FROM {{ source('netsuite_reports', 'journal_entries') }}
           WHERE account = '3000' AND reference LIKE 'SBC-%' GROUP BY 1)
SELECT COALESCE(c.month, g.month) AS month, c.carta, g.booked, COALESCE(g.booked, 0) - COALESCE(c.carta, 0) AS difference
FROM c FULL OUTER JOIN g ON c.month = g.month
WHERE ABS(COALESCE(g.booked, 0) - COALESCE(c.carta, 0)) > 0.005
