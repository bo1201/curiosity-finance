-- TX-02  Deferred tax liability vs provision workpaper
-- Returns one row per exception. Generated from sql/09_control_checks.sql by dbt/scripts/sync_from_sql.py
{{ config(tags=['control_check', 'tx']) }}

SELECT (SELECT ROUND(SUM(deferred_tax_expense), 2) FROM {{ source('close_support', 'tax_provision_workpaper') }}) AS workpaper_dtl,
       (SELECT -ending_balance FROM {{ source('netsuite_reports', 'trial_balance_monthly') }} WHERE period = '{{ close_period() }}' AND account = '2600') AS gl_dtl
