-- C-06  Customer deposit account: deposits not swept to operating by the first of the following month
-- Returns one row per exception. Generated from sql/10_added_controls.sql by dbt/scripts/sync_from_sql.py
{{ config(tags=['control_check', 'c']) }}

SELECT d.reference, d.posted_date, d.amount, s.posted_date AS swept_date
FROM {{ source('raw_bank', 'bank_statement_customer_deposits') }} d
LEFT JOIN {{ source('raw_bank', 'bank_statement_customer_deposits') }} s ON s.reference = 'SWP-' || d.reference
WHERE d.reference LIKE 'DEP-%' AND d.posted_date <= DATE '{{ close_date() }}'
  AND (s.posted_date IS NULL OR s.posted_date > DATE '{{ close_date() }}' OR DATEDIFF('month', d.posted_date, s.posted_date) > 1)
