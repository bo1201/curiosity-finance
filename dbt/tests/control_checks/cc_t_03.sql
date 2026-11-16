-- T-03  Sales tax billed on invoices vs credited to 2350 in the GL, by quarter
-- Returns one row per exception. Generated from sql/10_added_controls.sql by dbt/scripts/sync_from_sql.py
{{ config(tags=['control_check', 't']) }}

WITH billed AS (SELECT CAST(YEAR(i.invoice_date) AS VARCHAR) || '-Q' || CAST(QUARTER(i.invoice_date) AS VARCHAR) AS qtr, SUM(l.amount) AS billed
                FROM {{ source('netsuite_reports', 'ar_invoice_lines') }} l JOIN {{ source('netsuite_reports', 'ar_invoices') }} i USING (invoice_id)
                WHERE l.element = 'Sales Tax' AND i.invoice_date BETWEEN DATE '{{ prior_fy_start() }}' AND DATE '{{ close_date() }}' GROUP BY 1),
     gl AS (SELECT CAST(YEAR(je_date) AS VARCHAR) || '-Q' || CAST(QUARTER(je_date) AS VARCHAR) AS qtr, -SUM(debit - credit) AS gl_tax
            FROM {{ source('netsuite_reports', 'journal_entries') }} WHERE account = '2350' AND source = 'Billing' AND je_date BETWEEN DATE '{{ prior_fy_start() }}' AND DATE '{{ close_date() }}' GROUP BY 1)
SELECT COALESCE(billed.qtr, gl.qtr) AS quarter, billed.billed, gl.gl_tax, COALESCE(billed.billed, 0) - COALESCE(gl.gl_tax, 0) AS difference
FROM billed FULL OUTER JOIN gl ON billed.qtr = gl.qtr
WHERE ABS(COALESCE(billed.billed, 0) - COALESCE(gl.gl_tax, 0)) > 1
