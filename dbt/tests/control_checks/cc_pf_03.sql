-- PF-03  EHR exclusion: Meridian and Bluegrass fees only for customers running Meridian EHR, Summit only for Summit
-- Returns one row per exception. Generated from sql/09_control_checks.sql by dbt/scripts/sync_from_sql.py
{{ config(tags=['control_check', 'pf']) }}

SELECT p.partner_id, p.customer_name, a.ehr_system,
       ROUND(SUM(CASE WHEN p.period LIKE '{{ fy_year() }}%' THEN p.partner_fee ELSE 0 END), 2) AS fy25_fee
FROM {{ source('raw_partners', 'partner_fee_calculation') }} p JOIN {{ source('raw_partners', 'customer_partner_attribution') }} a ON a.customer_id = p.customer_id
WHERE (p.partner_id IN ('PTR-01', 'PTR-02') AND COALESCE(a.ehr_system, '') <> 'Meridian EHR')
   OR (p.partner_id = 'PTR-04' AND COALESCE(a.ehr_system, '') <> 'Summit Health Records')
GROUP BY 1, 2, 3 ORDER BY 1, 2
