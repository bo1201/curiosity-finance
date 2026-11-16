-- AC-07  Accrual under / (over) stated by more than $10,000 vs month-end support (estimate / timesheets / usage less billed)
-- Returns one row per exception. Generated from sql/10_added_controls.sql by dbt/scripts/sync_from_sql.py
{{ config(tags=['control_check', 'ac']) }}

WITH billed AS (SELECT vendor, service_period, SUM(amount) AS billed FROM {{ source('netsuite_reports', 'ap_bills') }} WHERE gl_posting_date <= DATE '{{ close_date() }}' GROUP BY 1, 2),
     req AS (SELECT '2100' AS account, e.firm AS party, GREATEST(0, e.estimated_fees - COALESCE(b.billed, 0)) AS required
             FROM {{ source('raw_vendor_portals', 'legal_fee_estimates') }} e LEFT JOIN billed b ON b.vendor = e.firm AND b.service_period = e.service_month WHERE e.service_month = '{{ close_period() }}'
             UNION ALL
             SELECT '2120', t.consultant_firm, GREATEST(0, t.amount - COALESCE(b.billed, 0))
             FROM {{ source('raw_vendor_portals', 'consulting_timesheets') }} t LEFT JOIN billed b ON b.vendor = t.consultant_firm AND b.service_period = t.service_month WHERE t.service_month = '{{ close_period() }}'
             UNION ALL
             SELECT '2130', u.vendor, GREATEST(0, SUM(u.usage_cost) - COALESCE(MAX(b.billed), 0))
             FROM {{ source('raw_vendor_portals', 'compute_usage') }} u LEFT JOIN billed b ON b.vendor = u.vendor AND b.service_period = u.usage_month
             WHERE u.usage_month = '{{ close_period() }}' AND u.vendor <> 'Google Cloud' GROUP BY u.vendor),
     g AS (SELECT account, party, -SUM(debit - credit) AS booked FROM {{ source('netsuite_reports', 'journal_entries') }}
           WHERE account IN ('2100', '2120', '2130') AND je_date <= DATE '{{ close_date() }}' GROUP BY 1, 2)
SELECT req.account, req.party, req.required, COALESCE(g.booked, 0) AS booked, req.required - COALESCE(g.booked, 0) AS under_over
FROM req LEFT JOIN g ON g.account = req.account AND g.party = req.party
WHERE ABS(req.required - COALESCE(g.booked, 0)) > 10000
