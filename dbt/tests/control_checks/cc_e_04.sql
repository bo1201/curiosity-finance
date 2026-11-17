-- E-04  Financing activity: Carta cap table vs GL equity by transaction date (2025+, excluding SBC and option exercises)
-- Returns one row per exception. Generated from sql/10_added_controls.sql by dbt/scripts/sync_from_sql.py
{{ config(tags=['control_check', 'e']) }}

WITH c AS (SELECT issue_date AS d, SUM(-shares * price_per_share) AS carta FROM {{ source('raw_carta', 'equity_stakeholders') }}
           WHERE issue_date BETWEEN DATE '{{ prior_fy_start() }}' AND DATE '{{ close_date() }}' GROUP BY 1),
     g AS (SELECT je_date AS d, SUM(debit - credit) AS gl FROM {{ source('netsuite_reports', 'journal_entries') }}
           WHERE account = '3000' AND je_date BETWEEN DATE '{{ prior_fy_start() }}' AND DATE '{{ close_date() }}'
             AND COALESCE(reference, '') NOT LIKE 'SBC-%' AND COALESCE(reference, '') NOT LIKE 'EX-%' GROUP BY 1)
SELECT COALESCE(c.d, g.d) AS transaction_date, c.carta, g.gl, COALESCE(g.gl, 0) - COALESCE(c.carta, 0) AS difference
FROM c FULL OUTER JOIN g ON c.d = g.d
WHERE ABS(COALESCE(g.gl, 0) - COALESCE(c.carta, 0)) > 0.005
