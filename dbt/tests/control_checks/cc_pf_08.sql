-- PF-08  Fees accrued for partners without an executed agreement
-- Returns one row per exception. Generated from sql/09_control_checks.sql by dbt/scripts/sync_from_sql.py
{{ config(tags=['control_check', 'pf']) }}

SELECT g.partner_name, g.agreement_status, MIN(p.period) AS first_period, COUNT(DISTINCT p.customer_id) AS customers,
       ROUND(SUM(p.partner_fee), 2) AS fees_accrued
FROM {{ source('raw_partners', 'partner_fee_calculation') }} p JOIN {{ source('raw_partners', 'partner_agreements') }} g ON g.partner_id = p.partner_id
WHERE g.agreement_status <> 'Executed'
GROUP BY 1, 2
