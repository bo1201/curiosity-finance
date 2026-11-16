-- R-02  Revenue by customer and stream, FY2026 YTD: GL vs revenue schedule (wrong pattern, upfront recognition, cutoff)
-- Returns one row per exception. Generated from sql/09_control_checks.sql by dbt/scripts/sync_from_sql.py
{{ config(tags=['control_check', 'r']) }}

WITH gl AS (SELECT party AS customer_name, account, SUM(credit - debit) AS gl_rev FROM {{ source('netsuite_reports', 'journal_entries') }}
            WHERE account IN ('4000', '4020', '4030', '4040') AND period BETWEEN '{{ fy_start_period() }}' AND '{{ close_period() }}' GROUP BY 1, 2),
sch AS (SELECT customer_name, revenue_account AS account, SUM(amount) AS sched_rev FROM {{ source('netsuite_reports', 'revenue_schedule') }}
        WHERE period BETWEEN '{{ fy_start_period() }}' AND '{{ close_period() }}' AND revenue_account IN ('4000', '4020', '4030', '4040') GROUP BY 1, 2)
SELECT COALESCE(gl.customer_name, sch.customer_name) AS customer_name, COALESCE(gl.account, sch.account) AS account,
       ROUND(gl.gl_rev, 2) AS gl_revenue, ROUND(sch.sched_rev, 2) AS scheduled_revenue,
       ROUND(COALESCE(gl.gl_rev, 0) - COALESCE(sch.sched_rev, 0), 2) AS difference
FROM gl FULL OUTER JOIN sch ON sch.customer_name = gl.customer_name AND sch.account = gl.account
WHERE ABS(COALESCE(gl.gl_rev, 0) - COALESCE(sch.sched_rev, 0)) > 0.005
