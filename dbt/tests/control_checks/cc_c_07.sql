-- C-07  Customer deposit account: GL vs bank by reference
-- Returns one row per exception. Generated from sql/10_added_controls.sql by dbt/scripts/sync_from_sql.py
{{ config(tags=['control_check', 'c']) }}

WITH g AS (SELECT reference, SUM(debit - credit) AS gl FROM {{ source('netsuite_reports', 'journal_entries') }} WHERE account = '1010' AND je_date <= DATE '{{ close_date() }}' GROUP BY 1),
     b AS (SELECT reference, SUM(amount) AS bank FROM {{ source('raw_bank', 'bank_statement_customer_deposits') }} WHERE posted_date BETWEEN DATE '{{ prior_fy_start() }}' AND DATE '{{ close_date() }}' GROUP BY 1)
SELECT COALESCE(g.reference, b.reference) AS reference, g.gl, b.bank, COALESCE(g.gl, 0) - COALESCE(b.bank, 0) AS difference
FROM g FULL OUTER JOIN b ON g.reference = b.reference
WHERE ABS(COALESCE(g.gl, 0) - COALESCE(b.bank, 0)) > 0.005
