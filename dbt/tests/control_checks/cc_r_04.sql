-- R-04  Contract asset / deferred revenue left on contracts that ended before the close
-- Returns one row per exception. Generated from sql/10_added_controls.sql by dbt/scripts/sync_from_sql.py
{{ config(tags=['control_check', 'r']) }}

WITH b AS (SELECT l.contract_id, SUM(l.amount) AS billed FROM {{ source('netsuite_reports', 'ar_invoice_lines') }} l JOIN {{ source('netsuite_reports', 'ar_invoices') }} i USING (invoice_id)
           WHERE i.invoice_date <= DATE '{{ close_date() }}' AND l.element NOT IN ('Sales Tax', 'Usage', 'Research Grant Credit') GROUP BY 1),
     r AS (SELECT contract_id, SUM(amount) AS recognized FROM {{ source('netsuite_reports', 'revenue_schedule') }} WHERE period <= '{{ close_period() }}' GROUP BY 1)
SELECT c.contract_id, c.customer_name, c.current_end_date, COALESCE(r.recognized, 0) - COALESCE(b.billed, 0) AS recognized_less_billed
FROM {{ source('raw_salesforce', 'contracts') }} c LEFT JOIN r USING (contract_id) LEFT JOIN b USING (contract_id)
WHERE c.current_end_date < DATE '{{ close_date() }}' AND ABS(COALESCE(r.recognized, 0) - COALESCE(b.billed, 0)) > 1
