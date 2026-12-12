-- IC-01  Intercompany transactions on only one side at the close (counterparty IC schedule vs US detail by trading partner)
-- Returns one row per exception. Generated from sql/10_added_controls.sql by dbt/scripts/sync_from_sql.py
{{ config(tags=['control_check', 'ic']) }}

WITH s AS (SELECT entity_id, reference, MAX(document_date) AS document_date, SUM(usd_amount) AS usd_amount FROM {{ source('entities', 'ic_schedule') }}
           WHERE line_type = 'Transaction' AND period <= '{{ close_period() }}' AND global_account IN ('1900', '2900', '2910', '4500', '5900', '7110') GROUP BY 1, 2),
     u AS (SELECT party, reference, MAX(je_date) AS je_date, SUM(CASE WHEN account IN ('1900', '1910', '1950', '2900') THEN debit - credit ELSE 0 END) AS us_amount
           FROM {{ source('netsuite_reports', 'journal_entries') }} WHERE source = 'Intercompany' AND je_date <= DATE '{{ close_date() }}' GROUP BY 1, 2)
SELECT 'On the subsidiary schedule only' AS side, s.entity_id AS entity, s.reference, s.document_date AS item_date, s.usd_amount AS amount
FROM s WHERE NOT EXISTS (SELECT 1 FROM u WHERE u.reference = s.reference)
UNION ALL
SELECT 'In the US detail only', u.party, u.reference, u.je_date, u.us_amount
FROM u WHERE NOT EXISTS (SELECT 1 FROM {{ source('entities', 'ic_schedule') }} x WHERE x.reference = u.reference AND x.period <= '{{ close_period() }}')
