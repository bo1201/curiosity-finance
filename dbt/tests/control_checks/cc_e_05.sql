-- E-05  Shares issued in Carta in the close month with no cash received by the close (subscription receivable)
-- Returns one row per exception. Generated from sql/10_added_controls.sql by dbt/scripts/sync_from_sql.py
{{ config(tags=['control_check', 'e']) }}

SELECT s.stakeholder_name, s.share_class, s.issue_date, s.shares, s.shares * s.price_per_share AS amount
FROM {{ source('raw_carta', 'equity_stakeholders') }} s
WHERE s.stakeholder_type = 'Investor' AND s.issue_date BETWEEN DATE '{{ close_period() }}-01' AND DATE '{{ close_date() }}'
  AND NOT EXISTS (SELECT 1 FROM {{ source('raw_bank', 'bank_statement') }} b WHERE b.amount > 0 AND b.posted_date BETWEEN s.issue_date AND DATE '{{ close_date() }}'
                  AND ABS(b.amount - s.shares * s.price_per_share) < 1)
