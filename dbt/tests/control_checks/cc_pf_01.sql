-- PF-01  Meridian EHR: fees only on customers that existed at the agreement date (no customers added after it)
-- Returns one row per exception. Generated from sql/09_control_checks.sql by dbt/scripts/sync_from_sql.py
{{ config(tags=['control_check', 'pf']) }}

SELECT p.partner_id, p.customer_name, a.first_contract_start, g.effective_date AS agreement_date,
       ROUND(SUM(CASE WHEN p.period LIKE '{{ fy_year() }}%' THEN p.partner_fee ELSE 0 END), 2) AS fy25_fee
FROM {{ source('raw_partners', 'partner_fee_calculation') }} p
JOIN {{ source('raw_partners', 'customer_partner_attribution') }} a ON a.customer_id = p.customer_id
JOIN {{ source('raw_partners', 'partner_agreements') }} g ON g.partner_id = p.partner_id
WHERE p.partner_id = 'PTR-01' AND a.first_contract_start >= g.effective_date
GROUP BY 1, 2, 3, 4 ORDER BY 1, 2
