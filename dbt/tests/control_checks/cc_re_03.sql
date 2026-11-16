-- RE-03  Entries dated in the closed fiscal year (FY2025) but created after the year-end close (mid-January)
-- Returns one row per exception. Generated from sql/10_added_controls.sql by dbt/scripts/sync_from_sql.py
{{ config(tags=['control_check', 're']) }}

SELECT je_id, je_date, account, created_by, created_at, debit - credit AS amount, memo
FROM {{ source('netsuite_reports', 'journal_entries') }}
WHERE je_date BETWEEN DATE '{{ prior_fy_start() }}' AND DATE '{{ prior_fy_end() }}' AND created_at >= TIMESTAMP '{{ fy_year() }}-01-15 00:00:00'
