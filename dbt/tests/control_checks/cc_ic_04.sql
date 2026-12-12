-- IC-04  Investment in subsidiaries (US) vs subsidiary share capital at the historical rate (USD contributed)
-- Returns one row per exception. Generated from sql/10_added_controls.sql by dbt/scripts/sync_from_sql.py
{{ config(tags=['control_check', 'ic']) }}

WITH u AS (SELECT party, SUM(debit - credit) AS investment FROM {{ source('netsuite_reports', 'journal_entries') }}
           WHERE account = '1950' AND je_date <= DATE '{{ close_date() }}' GROUP BY 1),
     s AS (SELECT e.entity_name, -SUM(CAST(j.txn_amount AS DOUBLE)) AS share_capital_usd
           FROM {{ source('entities', 'journal_entries') }} j JOIN {{ source('entities', 'chart_of_accounts_local') }} c USING (entity_id, local_account)
           JOIN {{ source('entities', 'entities') }} e USING (entity_id)
           WHERE c.global_account = '3000' AND j.je_date <= DATE '{{ close_date() }}' GROUP BY 1)
SELECT COALESCE(u.party, s.entity_name) AS subsidiary, u.investment, s.share_capital_usd,
       COALESCE(u.investment, 0) - COALESCE(s.share_capital_usd, 0) AS difference
FROM u FULL OUTER JOIN s ON s.entity_name = u.party
WHERE ABS(COALESCE(u.investment, 0) - COALESCE(s.share_capital_usd, 0)) > 0.005
