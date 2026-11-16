-- A-05  GL AR by party vs subledger by customer (unapplied cash, misposted receipts, items missing from the GL)
-- Returns one row per exception. Generated from sql/09_control_checks.sql by dbt/scripts/sync_from_sql.py
{{ config(tags=['control_check', 'a']) }}

WITH glp AS (SELECT party, SUM(debit - credit) AS gl_ar FROM {{ source('netsuite_reports', 'journal_entries') }} WHERE account = '1100' GROUP BY 1),
sub AS (
    SELECT c.customer_name AS party,
           SUM(i.amount) - COALESCE((SELECT SUM(r.amount) FROM {{ source('netsuite_reports', 'ar_receipts') }} r WHERE r.customer_id = c.customer_id
                                      AND r.receipt_date <= DATE '{{ close_date() }}'), 0) AS sub_ar
    FROM {{ source('netsuite_reports', 'customers') }} c JOIN {{ source('netsuite_reports', 'ar_invoices') }} i ON i.customer_id = c.customer_id AND i.invoice_date <= DATE '{{ close_date() }}'
    GROUP BY c.customer_id, c.customer_name
)
SELECT COALESCE(glp.party, sub.party) AS party, ROUND(glp.gl_ar, 2) AS gl_ar, ROUND(sub.sub_ar, 2) AS subledger_ar,
       ROUND(COALESCE(glp.gl_ar, 0) - COALESCE(sub.sub_ar, 0), 2) AS difference
FROM glp FULL OUTER JOIN sub ON sub.party = glp.party
WHERE ABS(COALESCE(glp.gl_ar, 0) - COALESCE(sub.sub_ar, 0)) > 0.005
