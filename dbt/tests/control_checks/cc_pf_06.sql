-- PF-06  Include list (Lone Star): fees off the list, and listed customers with revenue but no fee
-- Returns one row per exception. Generated from sql/09_control_checks.sql by dbt/scripts/sync_from_sql.py
{{ config(tags=['control_check', 'pf']) }}

SELECT 'Fee on customer not on include list' AS issue, p.customer_name,
       ROUND(SUM(CASE WHEN p.period LIKE '{{ fy_year() }}%' THEN p.partner_fee ELSE 0 END), 2) AS fy25_amount
FROM {{ source('raw_partners', 'partner_fee_calculation') }} p LEFT JOIN {{ source('raw_partners', 'partner_include_list') }} l ON l.customer_id = p.customer_id
WHERE p.partner_id = 'PTR-03' AND l.customer_id IS NULL
GROUP BY 1, 2
UNION ALL
SELECT 'Listed customer missing from calculation', l.customer_name, ROUND(SUM(r.amount), 2) AS fy25_revenue_not_feed
FROM {{ source('raw_partners', 'partner_include_list') }} l
JOIN {{ source('netsuite_reports', 'revenue_schedule') }} r ON r.customer_id = l.customer_id AND r.period LIKE '{{ fy_year() }}%'
     AND r.element IN ('Subscription', 'Amended Subscription', 'Pilot Subscription')
WHERE NOT EXISTS (SELECT 1 FROM {{ source('raw_partners', 'partner_fee_calculation') }} p WHERE p.customer_id = l.customer_id AND p.period LIKE '{{ fy_year() }}%')
GROUP BY 1, 2
