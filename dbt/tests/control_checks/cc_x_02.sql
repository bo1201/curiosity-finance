-- X-02  Income tax payments not recorded against income tax payable
-- Returns one row per exception. Generated from sql/10_added_controls.sql by dbt/scripts/sync_from_sql.py
{{ config(tags=['control_check', 'x']) }}

SELECT p.payment_date, p.jurisdiction, p.amount, p.description
FROM {{ source('netsuite_reports', 'tax_payments') }} p
WHERE p.payment_date <= DATE '{{ close_date() }}'
  AND NOT EXISTS (SELECT 1 FROM {{ source('netsuite_reports', 'journal_entries') }} j WHERE j.account = '2300' AND j.reference = 'TAXPMT-' || STRFTIME(p.payment_date, '%Y%m%d'))
