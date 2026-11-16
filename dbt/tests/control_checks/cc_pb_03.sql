-- PB-03  Payroll taxes paid per state filings vs GL
-- Returns one row per exception. Generated from sql/09_control_checks.sql by dbt/scripts/sync_from_sql.py
{{ config(tags=['control_check', 'pb']) }}

SELECT f.quarter, f.amount_paid, f.paid_date, f.synced_to_gl FROM {{ source('raw_payroll', 'wa_payroll_tax_filings') }} f
WHERE f.paid_date >= DATE '2025-01-01' AND NOT EXISTS (SELECT 1 FROM {{ source('netsuite_reports', 'journal_entries') }} j WHERE j.reference = 'WATAX-' || f.quarter)
