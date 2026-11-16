-- IV-03  Investments classified in the wrong account by maturity (within 12 months = short-term)
-- Returns one row per exception. Generated from sql/10_added_controls.sql by dbt/scripts/sync_from_sql.py
{{ config(tags=['control_check', 'iv']) }}

SELECT h.holding_id, h.maturity_date, g.account AS booked_in,
       CASE WHEN h.maturity_date IS NOT NULL AND h.maturity_date <= DATE '{{ date_plus_months(12) }}' THEN '1500' ELSE '1800' END AS should_be
FROM {{ source('raw_bank', 'investment_statements') }} h
JOIN (SELECT reference, account FROM {{ source('netsuite_reports', 'journal_entries') }} WHERE account IN ('1500', '1800') GROUP BY 1, 2) g ON g.reference = h.holding_id
WHERE h.statement_date = DATE '{{ close_date() }}'
  AND g.account <> CASE WHEN h.maturity_date IS NOT NULL AND h.maturity_date <= DATE '{{ date_plus_months(12) }}' THEN '1500' ELSE '1800' END
