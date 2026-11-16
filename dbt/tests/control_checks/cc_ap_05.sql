-- AP-05  POs stuck in approval > 30 days, or approved POs with no billing
-- Returns one row per exception. Generated from sql/09_control_checks.sql by dbt/scripts/sync_from_sql.py
{{ config(tags=['control_check', 'ap']) }}

SELECT po_number, vendor, created_date, approval_stage, days_in_stage, billed_to_date FROM {{ source('netsuite_reports', 'purchase_orders') }}
WHERE (approval_stage LIKE 'Pending%' AND days_in_stage > 30) OR (billed_to_date = 0 AND approval_stage = 'Approved')
