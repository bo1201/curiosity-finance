-- R-03  Contract assets (recognized ahead of billing) on contracts more than 12 months old
-- Returns one row per exception. Generated from sql/10_added_controls.sql by dbt/scripts/sync_from_sql.py
{{ config(tags=['control_check', 'r']) }}

WITH b AS (SELECT l.contract_id, SUM(l.amount) AS billed FROM {{ source('netsuite_reports', 'ar_invoice_lines') }} l JOIN {{ source('netsuite_reports', 'ar_invoices') }} i USING (invoice_id)
           WHERE i.invoice_date <= DATE '{{ close_date() }}' AND l.element NOT IN ('Sales Tax', 'Usage', 'Research Grant Credit') GROUP BY 1),
     r AS (SELECT contract_id, SUM(amount) AS recognized FROM {{ source('netsuite_reports', 'revenue_schedule') }} WHERE period <= '{{ close_period() }}' GROUP BY 1)
SELECT c.contract_id, c.customer_name, c.start_date, r.recognized, COALESCE(b.billed, 0) AS billed, r.recognized - COALESCE(b.billed, 0) AS contract_asset
FROM r JOIN {{ source('raw_salesforce', 'contracts') }} c USING (contract_id) LEFT JOIN b USING (contract_id)
WHERE r.recognized - COALESCE(b.billed, 0) > 1000 AND c.start_date < DATE '{{ date_plus_months(-12) }}'
