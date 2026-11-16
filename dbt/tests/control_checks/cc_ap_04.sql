-- AP-04  POs billed above the PO amount
-- Returns one row per exception. Generated from sql/09_control_checks.sql by dbt/scripts/sync_from_sql.py
{{ config(tags=['control_check', 'ap']) }}

SELECT po_number, vendor, po_amount, billed_to_date, remaining FROM {{ source('netsuite_reports', 'purchase_orders') }} WHERE remaining < 0
