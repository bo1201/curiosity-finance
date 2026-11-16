-- 02  Month-over-month flux on every P&L and balance sheet account
-- Flags moves > 25% AND > $25,000 (adjust thresholds to your materiality).

WITH m AS (
    SELECT period, account, account_name, statement,
           CASE WHEN statement = 'PL' THEN debits - credits ELSE ending_balance END AS amount
    FROM netsuite_reports.trial_balance_monthly
),
f AS (
    SELECT period, account, account_name, statement, amount,
           LAG(amount) OVER (PARTITION BY account ORDER BY period) AS prior_amount
    FROM m
)
SELECT period, account, account_name, statement,
       ROUND(prior_amount, 0)                    AS prior_month,
       ROUND(amount, 0)                          AS current_month,
       ROUND(amount - prior_amount, 0)           AS change,
       ROUND(100.0 * (amount - prior_amount) / NULLIF(ABS(prior_amount), 0), 1) AS pct_change
FROM f
WHERE prior_amount IS NOT NULL
  AND ABS(amount - prior_amount) > 25000
  AND ABS(amount - prior_amount) > 0.25 * ABS(prior_amount)
ORDER BY period, account;
