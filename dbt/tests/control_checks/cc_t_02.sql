-- T-02  Tax-exempt customers buying hardware without an exemption certificate on file
-- Returns one row per exception. Generated from sql/09_control_checks.sql by dbt/scripts/sync_from_sql.py
{{ config(tags=['control_check', 't']) }}

SELECT c.customer_name, c.ship_to_state, c.tax_exempt, c.exemption_certificate_on_file,
       ROUND(SUM(l.amount), 2) AS hardware_billed_no_tax
FROM {{ source('netsuite_reports', 'customers') }} c JOIN {{ source('netsuite_reports', 'ar_invoice_lines') }} l ON l.customer_id = c.customer_id AND l.element = 'Hardware'
WHERE c.tax_exempt = TRUE AND c.exemption_certificate_on_file = FALSE
GROUP BY 1, 2, 3, 4
