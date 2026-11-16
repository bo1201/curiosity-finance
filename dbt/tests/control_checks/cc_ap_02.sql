-- AP-02  Cutoff: bills for current-period services posted after the close
-- Returns one row per exception. Generated from sql/09_control_checks.sql by dbt/scripts/sync_from_sql.py
{{ config(tags=['control_check', 'ap']) }}

SELECT bill_id, vendor, bill_date, gl_posting_date, amount, service_period FROM {{ source('netsuite_reports', 'ap_bills') }}
WHERE bill_date <= DATE '{{ close_date() }}' AND gl_posting_date > DATE '{{ close_date() }}'
