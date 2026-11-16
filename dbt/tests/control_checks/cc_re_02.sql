-- RE-02  Entries posted directly to retained earnings in the current year
-- Returns one row per exception. Generated from sql/10_added_controls.sql by dbt/scripts/sync_from_sql.py
{{ config(tags=['control_check', 're']) }}

SELECT je_id, je_date, source, created_by, approved_by, debit - credit AS amount, memo
FROM {{ source('netsuite_reports', 'journal_entries') }} WHERE account = '3100' AND je_date BETWEEN DATE '{{ fy_start() }}' AND DATE '{{ close_date() }}'
