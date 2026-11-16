-- X-03  Current income tax expense YTD: GL 6900 vs provision workpaper
-- Returns one row per exception. Generated from sql/10_added_controls.sql by dbt/scripts/sync_from_sql.py
{{ config(tags=['control_check', 'x']) }}

WITH v AS (SELECT (SELECT SUM(debit - credit) FROM {{ source('netsuite_reports', 'journal_entries') }} WHERE account = '6900' AND period BETWEEN '{{ fy_start_period() }}' AND '{{ close_period() }}') AS gl_current_tax,
                  (SELECT SUM(current_tax_expense) FROM {{ source('close_support', 'tax_provision_workpaper') }} WHERE tax_year = 2026 AND quarter_end <= DATE '{{ close_date() }}') AS provision)
SELECT gl_current_tax, provision, gl_current_tax - provision AS difference FROM v WHERE ABS(gl_current_tax - provision) > 1
