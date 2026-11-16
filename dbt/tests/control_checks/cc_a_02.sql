-- A-02  Customers with a negative (credit) AR balance in the subledger
-- Returns one row per exception. Generated from sql/09_control_checks.sql by dbt/scripts/sync_from_sql.py
{{ config(tags=['control_check', 'a']) }}

WITH inv AS (SELECT customer_id, customer_name, SUM(amount) AS billed FROM {{ source('netsuite_reports', 'ar_invoices') }} WHERE invoice_date <= DATE '{{ close_date() }}' GROUP BY 1, 2),
rcp AS (SELECT customer_id, SUM(amount) AS received FROM {{ source('netsuite_reports', 'ar_receipts') }} WHERE receipt_date <= DATE '{{ close_date() }}' GROUP BY 1)
SELECT inv.customer_name, ROUND(inv.billed - COALESCE(rcp.received, 0), 2) AS ar_balance
FROM inv LEFT JOIN rcp ON rcp.customer_id = inv.customer_id
WHERE inv.billed - COALESCE(rcp.received, 0) < -0.005
ORDER BY ar_balance
