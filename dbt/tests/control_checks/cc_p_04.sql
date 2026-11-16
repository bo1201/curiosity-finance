-- P-04  Usage-based prepayment: expense booked vs vendor drawdown report (Datadog)
-- Returns one row per exception. Generated from sql/09_control_checks.sql by dbt/scripts/sync_from_sql.py
{{ config(tags=['control_check', 'p']) }}

WITH gl AS (SELECT period, SUM(debit - credit) AS gl_expense FROM {{ source('netsuite_reports', 'journal_entries') }}
            WHERE account = '6300' AND party = 'Datadog' AND period BETWEEN '{{ fy_start_period() }}' AND '{{ close_period() }}' GROUP BY 1)
SELECT d.usage_month, d.usage AS vendor_usage, gl.gl_expense, ROUND(gl.gl_expense - d.usage, 2) AS difference
FROM {{ source('raw_vendor_portals', 'vendor_drawdown_reports') }} d LEFT JOIN gl ON gl.period = d.usage_month
WHERE ABS(COALESCE(gl.gl_expense, 0) - d.usage) > 0.005
