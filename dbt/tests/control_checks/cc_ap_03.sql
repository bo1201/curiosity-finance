-- AP-03  AP by vendor: GL balance vs open bills in the AP subledger (duplicate payments, debit balances)
-- Returns one row per exception. Generated from sql/09_control_checks.sql by dbt/scripts/sync_from_sql.py
{{ config(tags=['control_check', 'ap']) }}

WITH glv AS (SELECT party AS vendor, SUM(credit - debit) AS gl_ap FROM {{ source('netsuite_reports', 'journal_entries') }} WHERE account = '2000' GROUP BY 1),
sub AS (SELECT vendor, SUM(amount) AS open_bills FROM {{ source('netsuite_reports', 'ap_bills') }}
        WHERE gl_posting_date <= DATE '{{ close_date() }}' AND (paid_date IS NULL OR paid_date > DATE '{{ close_date() }}') GROUP BY 1)
SELECT COALESCE(glv.vendor, sub.vendor) AS vendor, ROUND(glv.gl_ap, 2) AS gl_ap, ROUND(sub.open_bills, 2) AS open_bills,
       ROUND(COALESCE(glv.gl_ap, 0) - COALESCE(sub.open_bills, 0), 2) AS difference
FROM glv FULL OUTER JOIN sub ON sub.vendor = glv.vendor
WHERE ABS(COALESCE(glv.gl_ap, 0) - COALESCE(sub.open_bills, 0)) > 0.005
