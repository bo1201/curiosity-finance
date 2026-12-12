-- IC-01  Intercompany transactions recorded by only one side at the close (subsidiary books vs US GL, by reference)
-- Returns one row per exception. Generated from sql/10_added_controls.sql by dbt/scripts/sync_from_sql.py
{{ config(tags=['control_check', 'ic']) }}

WITH s AS (SELECT entity_id, reference, MAX(je_date) AS je_date FROM {{ source('entities', 'journal_entries') }}
           WHERE reference LIKE 'IC-%' AND je_date <= DATE '{{ close_date() }}' GROUP BY 1, 2),
     u AS (SELECT party, reference, MAX(je_date) AS je_date, SUM(CASE WHEN account IN ('1900', '1910', '1950', '2900') THEN debit - credit ELSE 0 END) AS us_amount
           FROM {{ source('netsuite_reports', 'journal_entries') }} WHERE source = 'Intercompany' AND je_date <= DATE '{{ close_date() }}' GROUP BY 1, 2)
SELECT 'Recorded by the subsidiary only' AS side, s.entity_id AS entity, s.reference, s.je_date, NULL AS us_amount
FROM s WHERE NOT EXISTS (SELECT 1 FROM u WHERE u.reference = s.reference)
UNION ALL
SELECT 'Recorded by the US parent only', u.party, u.reference, u.je_date, u.us_amount
FROM u WHERE NOT EXISTS (SELECT 1 FROM s WHERE s.reference = u.reference)
