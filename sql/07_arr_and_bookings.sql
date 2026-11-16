-- 07  SaaS metrics from the contract lifecycle: ARR waterfall, bookings by order type, tier migration

-- a) ARR waterfall by quarter: new, expansion, upgrade, renewal changes, churn
SELECT SUBSTR(month, 1, 4) || '-Q' || CAST(CAST(FLOOR((CAST(SUBSTR(month, 6, 2) AS INTEGER) - 1) / 3) + 1 AS INTEGER) AS VARCHAR) AS quarter,
       ROUND(SUM(CASE WHEN movement LIKE 'New%' THEN arr_change ELSE 0 END), 0)            AS new_arr,
       ROUND(SUM(CASE WHEN movement = 'Expansion' THEN arr_change ELSE 0 END), 0)            AS expansion_arr,
       ROUND(SUM(CASE WHEN movement IN ('Upgrade', 'Renewal - Upgrade') THEN arr_change ELSE 0 END), 0) AS upgrade_arr,
       ROUND(SUM(CASE WHEN movement IN ('Renewal', 'Renewal - Contraction', 'Renewal - Downgrade') THEN arr_change ELSE 0 END), 0) AS renewal_change_arr,
       ROUND(SUM(CASE WHEN movement = 'Churn' THEN arr_change ELSE 0 END), 0)                AS churned_arr,
       ROUND(SUM(arr_change), 0)                                                             AS net_new_arr
FROM raw_salesforce.arr_movements
GROUP BY 1
ORDER BY 1;

-- b) FY2026 YTD bookings (total contract value) by order type and plan tier
SELECT order_type, tier, COUNT(*) AS contracts, ROUND(SUM(total_contract_value), 0) AS bookings_tcv,
       ROUND(SUM(arr_change), 0) AS arr_change
FROM raw_salesforce.contracts
WHERE start_date BETWEEN DATE '2026-01-01' AND DATE '2026-10-31'
GROUP BY order_type, tier
ORDER BY order_type, tier;

-- c) Tier migrations: customers whose plan changed (e.g. Tier 1 -> Tier 3)
WITH ordered AS (
    SELECT customer_id, customer_name, start_date, order_type, plan_id, tier,
           LAG(tier) OVER (PARTITION BY customer_id ORDER BY start_date, contract_id) AS prior_tier
    FROM raw_salesforce.contracts
    WHERE plan_id <> ''
)
SELECT customer_name, start_date, order_type, prior_tier, tier
FROM ordered
WHERE prior_tier IS NOT NULL AND prior_tier <> tier
ORDER BY start_date;

-- d) Committed-usage customers: consumption vs commitment and overage (FY2026 YTD)
SELECT u.contract_id, c.customer_name, c.plan_id, u.usage_unit,
       SUM(u.units) AS units, ROUND(SUM(u.usage_value), 2) AS usage_value,
       ROUND(SUM(u.commitment_consumed), 2) AS commitment_consumed, ROUND(SUM(u.overage), 2) AS overage_billed
FROM raw_product.usage_statements u JOIN raw_salesforce.contracts c ON c.contract_id = u.contract_id
WHERE u.usage_month BETWEEN '2026-01' AND '2026-10'
GROUP BY u.contract_id, c.customer_name, c.plan_id, u.usage_unit
ORDER BY overage_billed DESC
LIMIT 25;

-- e) Contract amendments: what changed and how it was accounted for
SELECT a.effective_date, a.customer_name, a.contract_id, a.amendment_type,
       a.old_plan || ' -> ' || a.new_plan AS plan_change,
       a.old_billing_frequency || ' -> ' || a.new_billing_frequency AS billing_change,
       a.old_payment_terms || ' -> ' || a.new_payment_terms AS payment_terms_change,
       a.old_end_date, a.new_end_date, a.unrecognized_consideration_carried, a.new_consideration
FROM raw_salesforce.contract_amendments a
ORDER BY a.effective_date;

-- f) One amended contract, all versions: lines and invoices before/after the amendment
SELECT version, amendment_id, line_no, element, plan_id, allocated_transaction_price, recognition_start, recognition_end
FROM raw_salesforce.contract_lines
WHERE contract_id = (SELECT contract_id FROM raw_salesforce.contract_amendments WHERE amendment_type LIKE 'Upgrade%' ORDER BY effective_date LIMIT 1)
ORDER BY version, line_no;

-- g) Pilot funnel: pilots started, converted, not converted, still running (by product and pilot type)
SELECT c.primary_product, c.acquisition_channel, COUNT(*) AS customers
FROM netsuite_reports.customers c
GROUP BY 1, 2
ORDER BY 1, 2;

-- h) Pilot economics: free vs paid pilots, conversion rate, and fees credited on conversion
WITH pilots AS (
    SELECT customer_id, CASE WHEN order_type LIKE 'Pilot - paid%' THEN 'Paid' ELSE 'Free' END AS pilot_type,
           total_contract_value AS pilot_fee
    FROM raw_salesforce.contracts WHERE order_type LIKE 'Pilot%'
),
conv AS (SELECT DISTINCT customer_id FROM raw_salesforce.contracts WHERE order_type = 'New - Pilot conversion'),
credits AS (SELECT l.customer_id, SUM(l.billed_value) AS credit FROM raw_salesforce.contract_lines l WHERE l.element = 'Pilot Credit' GROUP BY 1)
SELECT p.pilot_type, COUNT(*) AS pilots, SUM(CASE WHEN v.customer_id IS NOT NULL THEN 1 ELSE 0 END) AS converted,
       ROUND(100.0 * SUM(CASE WHEN v.customer_id IS NOT NULL THEN 1 ELSE 0 END) / COUNT(*), 1) AS conversion_pct,
       ROUND(SUM(p.pilot_fee), 0) AS pilot_fees, ROUND(-SUM(COALESCE(cr.credit, 0)), 0) AS fees_credited_on_conversion
FROM pilots p LEFT JOIN conv v ON v.customer_id = p.customer_id LEFT JOIN credits cr ON cr.customer_id = p.customer_id
GROUP BY 1;
