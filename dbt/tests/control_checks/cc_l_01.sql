-- L-01  Lease liability current / noncurrent split vs the ASC 842 schedule
-- Returns one row per exception. Generated from sql/09_control_checks.sql by dbt/scripts/sync_from_sql.py
{{ config(tags=['control_check', 'l']) }}

SELECT s.month, s.current_liability_end AS schedule_current, s.noncurrent_liability_end AS schedule_noncurrent,
       (SELECT -ending_balance FROM {{ source('netsuite_reports', 'trial_balance_monthly') }} t WHERE t.period = s.month AND t.account = '2400') AS gl_current,
       (SELECT -ending_balance FROM {{ source('netsuite_reports', 'trial_balance_monthly') }} t WHERE t.period = s.month AND t.account = '2700') AS gl_noncurrent
FROM {{ source('close_support', 'lease_schedule') }} s WHERE s.month = '{{ close_period() }}'
