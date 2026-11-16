-- A-06  Invoices paid more than once
-- Returns one row per exception. Generated from sql/09_control_checks.sql by dbt/scripts/sync_from_sql.py
{{ config(tags=['control_check', 'a']) }}

SELECT invoice_id, customer_name, COUNT(*) AS receipts, SUM(amount) AS total_received
FROM {{ source('netsuite_reports', 'ar_receipts') }} GROUP BY invoice_id, customer_name HAVING COUNT(*) > 1
