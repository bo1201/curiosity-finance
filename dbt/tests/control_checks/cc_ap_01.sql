-- AP-01  Duplicate vendor invoice numbers
-- Returns one row per exception. Generated from sql/09_control_checks.sql by dbt/scripts/sync_from_sql.py
{{ config(tags=['control_check', 'ap']) }}

SELECT vendor, vendor_invoice_no, COUNT(*) AS bills, SUM(amount) AS total
FROM {{ source('netsuite_reports', 'ap_bills') }} GROUP BY vendor, vendor_invoice_no HAVING COUNT(*) > 1
