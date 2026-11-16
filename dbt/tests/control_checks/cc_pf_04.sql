-- PF-04  New-logo rule (Bluegrass): pilots yes, direct yes, pilot conversions no (post-conversion revenue excluded)
-- Returns one row per exception. Generated from sql/09_control_checks.sql by dbt/scripts/sync_from_sql.py
{{ config(tags=['control_check', 'pf']) }}

SELECT p.partner_id, p.customer_name, a.acquisition_channel, COUNT(*) AS months,
       ROUND(SUM(CASE WHEN p.period LIKE '{{ fy_year() }}%' THEN p.partner_fee ELSE 0 END), 2) AS fy25_fee_incl_pilot_months
FROM {{ source('raw_partners', 'partner_fee_calculation') }} p JOIN {{ source('raw_partners', 'customer_partner_attribution') }} a ON a.customer_id = p.customer_id
WHERE p.partner_id = 'PTR-02' AND a.acquisition_channel = 'Pilot - converted'
  AND p.revenue_elements <> 'Pilot Subscription'
GROUP BY 1, 2, 3 ORDER BY 1, 2
