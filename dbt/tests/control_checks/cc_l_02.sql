-- L-02  ROU asset and total lease liability: GL vs ASC 842 schedule
-- Returns one row per exception. Generated from sql/10_added_controls.sql by dbt/scripts/sync_from_sql.py
{{ config(tags=['control_check', 'l']) }}

WITH v AS (SELECT (SELECT SUM(debit - credit) FROM {{ source('netsuite_reports', 'journal_entries') }} WHERE account = '1850' AND je_date <= DATE '{{ close_date() }}') AS gl_rou,
                  (SELECT -SUM(debit - credit) FROM {{ source('netsuite_reports', 'journal_entries') }} WHERE account IN ('2400', '2700') AND je_date <= DATE '{{ close_date() }}') AS gl_liability,
                  (SELECT rou_asset_end FROM {{ source('close_support', 'lease_schedule') }} WHERE month = '{{ close_period() }}') AS sched_rou,
                  (SELECT lease_liability_end FROM {{ source('close_support', 'lease_schedule') }} WHERE month = '{{ close_period() }}') AS sched_liability)
SELECT 'ROU asset' AS item, gl_rou AS gl, sched_rou AS schedule, gl_rou - sched_rou AS difference FROM v WHERE ABS(gl_rou - sched_rou) > 1
UNION ALL
SELECT 'Lease liability (2400 + 2700)', gl_liability, sched_liability, gl_liability - sched_liability FROM v WHERE ABS(gl_liability - sched_liability) > 1
