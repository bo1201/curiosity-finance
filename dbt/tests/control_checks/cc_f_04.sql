-- F-04  Assets disposed per the register with no disposal entry in the GL (still on the books / depreciating)
-- Returns one row per exception. Generated from sql/10_added_controls.sql by dbt/scripts/sync_from_sql.py
{{ config(tags=['control_check', 'f']) }}

SELECT r.asset_id, r.description, r.disposal_date, r.cost, r.gl_account
FROM {{ source('netsuite_reports', 'fixed_asset_register') }} r
WHERE r.disposal_date <= DATE '{{ close_date() }}'
  AND NOT EXISTS (SELECT 1 FROM {{ source('netsuite_reports', 'journal_entries') }} j WHERE j.account = '6850' AND j.je_date >= r.disposal_date)
