-- P-01  Prepaid items whose service period has ended but still carry a GL balance (by vendor)
-- Returns one row per exception. Generated from sql/09_control_checks.sql by dbt/scripts/sync_from_sql.py
{{ config(tags=['control_check', 'p']) }}

WITH glv AS (SELECT party AS vendor, SUM(debit - credit) AS gl_balance FROM {{ source('netsuite_reports', 'journal_entries') }} WHERE account = '1400' GROUP BY 1),
sched AS (
    SELECT vendor, SUM(total_cost) AS cost FROM (SELECT DISTINCT vendor, bill_id, total_cost FROM {{ source('netsuite_reports', 'prepaid_schedule') }}
                                                 WHERE term_start <= DATE '{{ close_date() }}') x GROUP BY 1
),
amort AS (SELECT vendor, SUM(scheduled_amortization) AS amortized FROM {{ source('netsuite_reports', 'prepaid_schedule') }} WHERE period <= '{{ close_period() }}' GROUP BY 1)
SELECT COALESCE(glv.vendor, sched.vendor) AS vendor, ROUND(glv.gl_balance, 2) AS gl_balance,
       ROUND(sched.cost - amort.amortized, 2) AS schedule_balance,
       ROUND(COALESCE(glv.gl_balance, 0) - COALESCE(sched.cost - amort.amortized, 0), 2) AS difference
FROM glv FULL OUTER JOIN sched ON sched.vendor = glv.vendor LEFT JOIN amort ON amort.vendor = COALESCE(glv.vendor, sched.vendor)
WHERE ABS(COALESCE(glv.gl_balance, 0) - COALESCE(sched.cost - amort.amortized, 0)) > 0.005
