-- A-01  AR aging by customer at 10/31/2026: anything over 90 / 120 days
-- Returns one row per exception. Generated from sql/09_control_checks.sql by dbt/scripts/sync_from_sql.py
{{ config(tags=['control_check', 'a']) }}

WITH paid AS (SELECT invoice_id, SUM(amount) AS paid FROM {{ source('netsuite_reports', 'ar_receipts') }} WHERE receipt_date <= DATE '{{ close_date() }}' GROUP BY 1),
open_inv AS (
    SELECT i.customer_name, i.invoice_id, i.invoice_date, i.due_date, i.amount - COALESCE(p.paid, 0) AS open_amount,
           DATEDIFF('day', i.due_date, DATE '{{ close_date() }}') AS days_past_due
    FROM {{ source('netsuite_reports', 'ar_invoices') }} i LEFT JOIN paid p ON p.invoice_id = i.invoice_id
    WHERE i.invoice_date <= DATE '{{ close_date() }}' AND i.doc_type <> 'CREDIT_MEMO'
)
SELECT customer_name,
       ROUND(SUM(CASE WHEN days_past_due BETWEEN 91 AND 120 THEN open_amount ELSE 0 END), 2) AS past_due_91_120,
       ROUND(SUM(CASE WHEN days_past_due > 120 THEN open_amount ELSE 0 END), 2)              AS past_due_over_120,
       ROUND(SUM(open_amount), 2) AS total_open
FROM open_inv
WHERE open_amount > 0.005
GROUP BY customer_name
HAVING SUM(CASE WHEN days_past_due > 90 THEN open_amount ELSE 0 END) > 0
ORDER BY past_due_over_120 DESC
