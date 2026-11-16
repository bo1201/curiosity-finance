-- A-03  Invoices billed after the customer churned (renewal never signed) - should be voided
-- Returns one row per exception. Generated from sql/09_control_checks.sql by dbt/scripts/sync_from_sql.py
{{ config(tags=['control_check', 'a']) }}

SELECT i.invoice_id, i.customer_name, i.invoice_date, i.amount, m.month AS churn_month
FROM {{ source('netsuite_reports', 'ar_invoices') }} i
JOIN {{ source('raw_salesforce', 'arr_movements') }} m ON m.customer_id = i.customer_id AND m.movement = 'Churn'
WHERE CAST(i.invoice_date AS VARCHAR) >= m.month || '-01' AND i.doc_type <> 'CREDIT_MEMO'
  AND CAST(i.service_start AS VARCHAR) >= m.month || '-01'     -- service after churn (not the final usage bill)
