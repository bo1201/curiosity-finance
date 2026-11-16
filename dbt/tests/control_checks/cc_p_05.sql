-- P-05  Prepaid GL balance by vendor vs amortization schedule
-- Returns one row per exception. Generated from sql/10_added_controls.sql by dbt/scripts/sync_from_sql.py
{{ config(tags=['control_check', 'p']) }}

WITH s AS (SELECT vendor, SUM(total_cost) - SUM(amort) AS remaining FROM (
               SELECT item, vendor, MAX(total_cost) AS total_cost, SUM(CASE WHEN period <= '{{ close_period() }}' THEN scheduled_amortization ELSE 0 END) AS amort
               FROM {{ source('netsuite_reports', 'prepaid_schedule') }} WHERE term_start <= DATE '{{ close_date() }}' GROUP BY 1, 2) x GROUP BY 1),
     g AS (SELECT party AS vendor, SUM(debit - credit) AS gl FROM {{ source('netsuite_reports', 'journal_entries') }} WHERE account = '1400' AND je_date <= DATE '{{ close_date() }}' GROUP BY 1)
SELECT COALESCE(g.vendor, s.vendor) AS vendor, g.gl, s.remaining, COALESCE(g.gl, 0) - COALESCE(s.remaining, 0) AS difference
FROM g FULL OUTER JOIN s ON g.vendor = s.vendor
WHERE ABS(COALESCE(g.gl, 0) - COALESCE(s.remaining, 0)) > 1
