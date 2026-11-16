-- F-07  Asset cost by GL account: GL vs register (1700, 1710)
-- Returns one row per exception. Generated from sql/10_added_controls.sql by dbt/scripts/sync_from_sql.py
{{ config(tags=['control_check', 'f']) }}

WITH reg AS (SELECT gl_account AS account, SUM(cost) AS cost FROM {{ source('netsuite_reports', 'fixed_asset_register') }}
             WHERE in_service_date <= DATE '{{ close_date() }}' AND (disposal_date IS NULL OR disposal_date > DATE '{{ close_date() }}') GROUP BY 1),
     g AS (SELECT account, SUM(debit - credit) AS gl FROM {{ source('netsuite_reports', 'journal_entries') }} WHERE account IN ('1700', '1710') AND je_date <= DATE '{{ close_date() }}' GROUP BY 1)
SELECT g.account, g.gl, reg.cost AS register_cost, g.gl - COALESCE(reg.cost, 0) AS difference
FROM g LEFT JOIN reg USING (account) WHERE ABS(g.gl - COALESCE(reg.cost, 0)) > 1
