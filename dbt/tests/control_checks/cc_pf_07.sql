-- PF-07  Summit portal submission vs revenue schedule for Summit-EHR customers attributed to the partner
-- Returns one row per exception. Generated from sql/09_control_checks.sql by dbt/scripts/sync_from_sql.py
{{ config(tags=['control_check', 'pf']) }}

WITH rv AS (
  SELECT CAST(SUBSTR(r.period, 1, 4) AS VARCHAR) || '-Q' || CAST(CAST(FLOOR((CAST(SUBSTR(r.period, 6, 2) AS INT) - 1) / 3) + 1 AS INT) AS VARCHAR) AS quarter,
         COUNT(DISTINCT r.customer_id) AS customers_per_schedule, ROUND(SUM(r.amount), 2) AS revenue_per_schedule
  FROM {{ source('netsuite_reports', 'revenue_schedule') }} r JOIN {{ source('raw_partners', 'customer_partner_attribution') }} a ON a.customer_id = r.customer_id
  WHERE a.partner_id = 'PTR-04' AND a.ehr_system = 'Summit Health Records' AND r.period <= '{{ close_period() }}'
    AND r.element IN ('Subscription', 'Amended Subscription', 'Pilot Subscription')
  GROUP BY 1)
SELECT s.quarter, s.customers_reported, rv.customers_per_schedule, s.revenue_reported, rv.revenue_per_schedule,
       ROUND(rv.revenue_per_schedule - s.revenue_reported, 2) AS revenue_not_reported, s.dashboard_filter
FROM {{ source('raw_vendor_portals', 'partner_portal_submissions') }} s JOIN rv ON rv.quarter = s.quarter
WHERE ABS(rv.revenue_per_schedule - s.revenue_reported) > 0.01 ORDER BY s.quarter
