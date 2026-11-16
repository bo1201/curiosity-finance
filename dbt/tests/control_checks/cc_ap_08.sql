-- AP-08  Missing bills: recurring vendors with no bill for current-month (Oct) services
-- Returns one row per exception. Generated from sql/09_control_checks.sql by dbt/scripts/sync_from_sql.py
{{ config(tags=['control_check', 'ap']) }}

SELECT r.vendor, r.expected_monthly_amount, r.gl_account
FROM {{ source('close_support', 'recurring_vendor_expectations') }} r
WHERE NOT EXISTS (SELECT 1 FROM {{ source('netsuite_reports', 'ap_bills') }} b WHERE b.vendor = r.vendor AND b.service_period = '{{ close_period() }}')
