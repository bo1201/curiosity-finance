-- IC-07  Assets bought from an affiliate: fixed-asset register vs the seller's invoices (US 4510) and the buyer's IC schedule
-- Returns one row per exception. Generated from sql/10_added_controls.sql by dbt/scripts/sync_from_sql.py
{{ config(tags=['control_check', 'ic']) }}

WITH r AS (SELECT invoice_reference, entity_id, transfer_price_usd FROM {{ source('entities', 'ic_fixed_assets') }} WHERE acquisition_date <= DATE '{{ close_date() }}'),
     u AS (SELECT reference, -SUM(debit - credit) AS us_invoice FROM {{ source('netsuite_reports', 'journal_entries') }}
           WHERE account = '4510' AND je_date <= DATE '{{ close_date() }}' GROUP BY 1),
     s AS (SELECT reference, SUM(usd_amount) AS schedule_usd FROM {{ source('entities', 'ic_schedule') }}
           WHERE line_type = 'Asset purchase' AND period <= '{{ close_period() }}' GROUP BY 1)
SELECT COALESCE(r.invoice_reference, u.reference) AS invoice_reference, r.entity_id, r.transfer_price_usd, u.us_invoice, s.schedule_usd
FROM r FULL OUTER JOIN u ON u.reference = r.invoice_reference LEFT JOIN s ON s.reference = COALESCE(r.invoice_reference, u.reference)
WHERE ABS(COALESCE(r.transfer_price_usd, 0) - COALESCE(u.us_invoice, 0)) > 0.005 OR ABS(COALESCE(r.transfer_price_usd, 0) - COALESCE(s.schedule_usd, 0)) > 0.005
