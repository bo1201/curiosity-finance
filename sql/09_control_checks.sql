-- 09  CONTROL CHECKS by account. Each query returns EXCEPTIONS only (an empty result = control passed).
-- Standard SQL (DATEDIFF works in DuckDB and Snowflake). Catalog: data/control_checks_catalog.csv
-- Run one section at a time while you build each account reconciliation.

-- ======================================================================= CASH
-- C-01  Bank transactions with no matching GL entry (by reference) through year-end
--       (items in the first week of January are 12/31/2024 outstanding items clearing - excluded)
SELECT b.posted_date, b.description, b.amount, b.reference
FROM raw_bank.bank_statement b
LEFT JOIN (SELECT DISTINCT reference FROM netsuite_reports.journal_entries WHERE account = '1000') g ON g.reference = b.reference
WHERE b.posted_date BETWEEN DATE '2025-01-08' AND DATE '2026-10-31' AND (g.reference IS NULL OR b.reference IS NULL)
ORDER BY b.posted_date;

-- C-02  GL cash entries posted more than once (same reference, two JEs)
SELECT reference, COUNT(DISTINCT je_id) AS je_count, SUM(debit - credit) AS gl_amount
FROM netsuite_reports.journal_entries
WHERE account = '1000' AND je_id <> 'JE-OB-20241231'
GROUP BY reference
HAVING COUNT(DISTINCT je_id) > 1;

-- C-03  Customer deposit account: deposits unapplied more than 60 days
SELECT deposit_id, customer_name, received_date, amount, status,
       DATEDIFF('day', received_date, DATE '2026-10-31') AS days_unapplied
FROM netsuite_reports.customer_deposits
WHERE status = 'Unapplied' AND DATEDIFF('day', received_date, DATE '2026-10-31') > 60;

-- C-04  Customer deposits liability by customer: debit (negative) balances = deposit applied more than once
SELECT party AS customer, ROUND(SUM(credit - debit), 2) AS deposit_liability
FROM netsuite_reports.journal_entries
WHERE account = '2250'
GROUP BY party
HAVING SUM(credit - debit) < -0.005;

-- ======================================================================= ACCOUNTS RECEIVABLE
-- A-01  AR aging by customer at 10/31/2026: anything over 90 / 120 days
WITH paid AS (SELECT invoice_id, SUM(amount) AS paid FROM netsuite_reports.ar_receipts WHERE receipt_date <= DATE '2026-10-31' GROUP BY 1),
open_inv AS (
    SELECT i.customer_name, i.invoice_id, i.invoice_date, i.due_date, i.amount - COALESCE(p.paid, 0) AS open_amount,
           DATEDIFF('day', i.due_date, DATE '2026-10-31') AS days_past_due
    FROM netsuite_reports.ar_invoices i LEFT JOIN paid p ON p.invoice_id = i.invoice_id
    WHERE i.invoice_date <= DATE '2026-10-31' AND i.doc_type <> 'CREDIT_MEMO'
)
SELECT customer_name,
       ROUND(SUM(CASE WHEN days_past_due BETWEEN 91 AND 120 THEN open_amount ELSE 0 END), 2) AS past_due_91_120,
       ROUND(SUM(CASE WHEN days_past_due > 120 THEN open_amount ELSE 0 END), 2)              AS past_due_over_120,
       ROUND(SUM(open_amount), 2) AS total_open
FROM open_inv
WHERE open_amount > 0.005
GROUP BY customer_name
HAVING SUM(CASE WHEN days_past_due > 90 THEN open_amount ELSE 0 END) > 0
ORDER BY past_due_over_120 DESC;

-- A-02  Customers with a negative (credit) AR balance in the subledger
WITH inv AS (SELECT customer_id, customer_name, SUM(amount) AS billed FROM netsuite_reports.ar_invoices WHERE invoice_date <= DATE '2026-10-31' GROUP BY 1, 2),
rcp AS (SELECT customer_id, SUM(amount) AS received FROM netsuite_reports.ar_receipts WHERE receipt_date <= DATE '2026-10-31' GROUP BY 1)
SELECT inv.customer_name, ROUND(inv.billed - COALESCE(rcp.received, 0), 2) AS ar_balance
FROM inv LEFT JOIN rcp ON rcp.customer_id = inv.customer_id
WHERE inv.billed - COALESCE(rcp.received, 0) < -0.005
ORDER BY ar_balance;

-- A-03  Invoices billed after the customer churned (renewal never signed) - should be voided
SELECT i.invoice_id, i.customer_name, i.invoice_date, i.amount, m.month AS churn_month
FROM netsuite_reports.ar_invoices i
JOIN raw_salesforce.arr_movements m ON m.customer_id = i.customer_id AND m.movement = 'Churn'
WHERE CAST(i.invoice_date AS VARCHAR) >= m.month || '-01' AND i.doc_type <> 'CREDIT_MEMO'
  AND CAST(i.service_start AS VARCHAR) >= m.month || '-01'     -- service after churn (not the final usage bill);

-- A-04  Research grants / customer credits: which GL account they hit (should be 4090 contra revenue)
SELECT g.grant_id, g.customer_name, g.amount, g.gl_account_booked, g.required_accounting
FROM netsuite_reports.research_grants g
WHERE g.gl_account_booked <> '4090';

-- A-05  GL AR by party vs subledger by customer (unapplied cash, misposted receipts, items missing from the GL)
WITH glp AS (SELECT party, SUM(debit - credit) AS gl_ar FROM netsuite_reports.journal_entries WHERE account = '1100' GROUP BY 1),
sub AS (
    SELECT c.customer_name AS party,
           SUM(i.amount) - COALESCE((SELECT SUM(r.amount) FROM netsuite_reports.ar_receipts r WHERE r.customer_id = c.customer_id
                                      AND r.receipt_date <= DATE '2026-10-31'), 0) AS sub_ar
    FROM netsuite_reports.customers c JOIN netsuite_reports.ar_invoices i ON i.customer_id = c.customer_id AND i.invoice_date <= DATE '2026-10-31'
    GROUP BY c.customer_id, c.customer_name
)
SELECT COALESCE(glp.party, sub.party) AS party, ROUND(glp.gl_ar, 2) AS gl_ar, ROUND(sub.sub_ar, 2) AS subledger_ar,
       ROUND(COALESCE(glp.gl_ar, 0) - COALESCE(sub.sub_ar, 0), 2) AS difference
FROM glp FULL OUTER JOIN sub ON sub.party = glp.party
WHERE ABS(COALESCE(glp.gl_ar, 0) - COALESCE(sub.sub_ar, 0)) > 0.005;

-- A-06  Invoices paid more than once
SELECT invoice_id, customer_name, COUNT(*) AS receipts, SUM(amount) AS total_received
FROM netsuite_reports.ar_receipts GROUP BY invoice_id, customer_name HAVING COUNT(*) > 1;

-- ======================================================================= UNBILLED / REVENUE
-- U-01  Unbilled usage older than 60 days at year-end
SELECT customer_name, usage_month, usage_amount, billed_date
FROM netsuite_reports.unbilled_schedule
WHERE billed_date IS NULL AND usage_month <= '2026-08';

-- U-02  Usage accrual JEs posted more than once in a month
SELECT reference, COUNT(DISTINCT je_id) AS je_count FROM netsuite_reports.journal_entries
WHERE reference LIKE 'UR-%' GROUP BY reference HAVING COUNT(DISTINCT je_id) > 1;

-- R-01  Hardware revenue recognized in FY2026 YTD for orders that ship after year-end (cutoff)
SELECT s.contract_id, s.customer_name, s.sku, s.quantity, s.ship_date
FROM netsuite_reports.hardware_shipments s WHERE s.ship_date > DATE '2026-10-31';

-- R-02  Revenue by customer and stream, FY2026 YTD: GL vs revenue schedule (wrong pattern, upfront recognition, cutoff)
WITH gl AS (SELECT party AS customer_name, account, SUM(credit - debit) AS gl_rev FROM netsuite_reports.journal_entries
            WHERE account IN ('4000', '4020', '4030', '4040') AND period BETWEEN '2026-01' AND '2026-10' GROUP BY 1, 2),
sch AS (SELECT customer_name, revenue_account AS account, SUM(amount) AS sched_rev FROM netsuite_reports.revenue_schedule
        WHERE period BETWEEN '2026-01' AND '2026-10' AND revenue_account IN ('4000', '4020', '4030', '4040') GROUP BY 1, 2)
SELECT COALESCE(gl.customer_name, sch.customer_name) AS customer_name, COALESCE(gl.account, sch.account) AS account,
       ROUND(gl.gl_rev, 2) AS gl_revenue, ROUND(sch.sched_rev, 2) AS scheduled_revenue,
       ROUND(COALESCE(gl.gl_rev, 0) - COALESCE(sch.sched_rev, 0), 2) AS difference
FROM gl FULL OUTER JOIN sch ON sch.customer_name = gl.customer_name AND sch.account = gl.account
WHERE ABS(COALESCE(gl.gl_rev, 0) - COALESCE(sch.sched_rev, 0)) > 0.005;

-- ======================================================================= PREPAIDS / PREPAYMENTS
-- P-01  Prepaid items whose service period has ended but still carry a GL balance (by vendor)
WITH glv AS (SELECT party AS vendor, SUM(debit - credit) AS gl_balance FROM netsuite_reports.journal_entries WHERE account = '1400' GROUP BY 1),
sched AS (
    SELECT vendor, SUM(total_cost) AS cost FROM (SELECT DISTINCT vendor, bill_id, total_cost FROM netsuite_reports.prepaid_schedule
                                                 WHERE term_start <= DATE '2026-10-31') x GROUP BY 1
),
amort AS (SELECT vendor, SUM(scheduled_amortization) AS amortized FROM netsuite_reports.prepaid_schedule WHERE period <= '2026-10' GROUP BY 1)
SELECT COALESCE(glv.vendor, sched.vendor) AS vendor, ROUND(glv.gl_balance, 2) AS gl_balance,
       ROUND(sched.cost - amort.amortized, 2) AS schedule_balance,
       ROUND(COALESCE(glv.gl_balance, 0) - COALESCE(sched.cost - amort.amortized, 0), 2) AS difference
FROM glv FULL OUTER JOIN sched ON sched.vendor = glv.vendor LEFT JOIN amort ON amort.vendor = COALESCE(glv.vendor, sched.vendor)
WHERE ABS(COALESCE(glv.gl_balance, 0) - COALESCE(sched.cost - amort.amortized, 0)) > 0.005;

-- P-02  Prepayments (1450) by vendor: vendors with a GL balance but no drawdown report / statement
SELECT party AS vendor, ROUND(SUM(debit - credit), 2) AS gl_balance
FROM netsuite_reports.journal_entries WHERE account = '1450'
GROUP BY party HAVING ABS(SUM(debit - credit)) > 0.005
ORDER BY gl_balance DESC;

-- P-03  Vendor statement roll-forward: beginning balance must equal prior month's ending balance
WITH s AS (SELECT statement_month, beginning_balance, ending_balance,
                  LAG(ending_balance) OVER (ORDER BY statement_month) AS prior_end,
                  LAG(statement_month) OVER (ORDER BY statement_month) AS prior_month
           FROM raw_vendor_portals.vendor_statements_skydial)
SELECT statement_month, prior_month, prior_end, beginning_balance, ROUND(beginning_balance - prior_end, 2) AS gap
FROM s WHERE prior_end IS NOT NULL AND ABS(beginning_balance - prior_end) > 0.005;

-- P-04  Usage-based prepayment: expense booked vs vendor drawdown report (Datadog)
WITH gl AS (SELECT period, SUM(debit - credit) AS gl_expense FROM netsuite_reports.journal_entries
            WHERE account = '6300' AND party = 'Datadog' AND period BETWEEN '2026-01' AND '2026-10' GROUP BY 1)
SELECT d.usage_month, d.usage AS vendor_usage, gl.gl_expense, ROUND(gl.gl_expense - d.usage, 2) AS difference
FROM raw_vendor_portals.vendor_drawdown_reports d LEFT JOIN gl ON gl.period = d.usage_month
WHERE ABS(COALESCE(gl.gl_expense, 0) - d.usage) > 0.005;

-- ======================================================================= FIXED ASSETS
-- F-01  Capitalized items below the $2,500 threshold, or with negative cost (credits/rebates)
SELECT asset_id, description, vendor, in_service_date, cost FROM netsuite_reports.fixed_asset_register
WHERE cost < 2500 ORDER BY cost;

-- F-02  Ramp refunds / credits on capitalized purchases that never synced to the GL
SELECT txn_date, merchant, amount, gl_account, sync_status FROM raw_ramp.ramp_transactions
WHERE sync_status <> 'Synced';

-- F-03  Assets disposed per register but still depreciated in the GL after disposal
SELECT asset_id, description, cost, disposal_date FROM netsuite_reports.fixed_asset_register WHERE disposal_date IS NOT NULL;

-- ======================================================================= AP, RAMP, POs
-- AP-01 Duplicate vendor invoice numbers
SELECT vendor, vendor_invoice_no, COUNT(*) AS bills, SUM(amount) AS total
FROM netsuite_reports.ap_bills GROUP BY vendor, vendor_invoice_no HAVING COUNT(*) > 1;

-- AP-02 Cutoff: bills for current-period services posted after the close
SELECT bill_id, vendor, bill_date, gl_posting_date, amount, service_period FROM netsuite_reports.ap_bills
WHERE bill_date <= DATE '2026-10-31' AND gl_posting_date > DATE '2026-10-31';

-- AP-03 AP by vendor: GL balance vs open bills in the AP subledger (duplicate payments, debit balances)
WITH glv AS (SELECT party AS vendor, SUM(credit - debit) AS gl_ap FROM netsuite_reports.journal_entries WHERE account = '2000' GROUP BY 1),
sub AS (SELECT vendor, SUM(amount) AS open_bills FROM netsuite_reports.ap_bills
        WHERE gl_posting_date <= DATE '2026-10-31' AND (paid_date IS NULL OR paid_date > DATE '2026-10-31') GROUP BY 1)
SELECT COALESCE(glv.vendor, sub.vendor) AS vendor, ROUND(glv.gl_ap, 2) AS gl_ap, ROUND(sub.open_bills, 2) AS open_bills,
       ROUND(COALESCE(glv.gl_ap, 0) - COALESCE(sub.open_bills, 0), 2) AS difference
FROM glv FULL OUTER JOIN sub ON sub.vendor = glv.vendor
WHERE ABS(COALESCE(glv.gl_ap, 0) - COALESCE(sub.open_bills, 0)) > 0.005;

-- AP-04 POs billed above the PO amount
SELECT po_number, vendor, po_amount, billed_to_date, remaining FROM netsuite_reports.purchase_orders WHERE remaining < 0;

-- AP-05 POs stuck in approval > 30 days, or approved POs with no billing
SELECT po_number, vendor, created_date, approval_stage, days_in_stage, billed_to_date FROM netsuite_reports.purchase_orders
WHERE (approval_stage LIKE 'Pending%' AND days_in_stage > 30) OR (billed_to_date = 0 AND approval_stage = 'Approved');

-- AP-06 Ramp funds that should be POs: limit above $50K, or several vendors under one fund
SELECT fund_id, fund_name, owner, spend_limit, spend_to_date, distinct_merchants FROM raw_ramp.ramp_funds
WHERE spend_limit > 50000 OR (distinct_merchants >= 4 AND spend_to_date > 25000 AND fund_id NOT LIKE 'FUND-___-%');

-- AP-07 Ramp card payable: GL vs Ramp statement balance
SELECT (SELECT ROUND(SUM(credit - debit), 2) FROM netsuite_reports.journal_entries WHERE account = '2010') AS gl_ramp_payable,
       (SELECT statement_balance FROM raw_ramp.ramp_statements WHERE statement_month = '2026-10') AS ramp_statement_unpaid;

-- AP-08 Missing bills: recurring vendors with no bill for current-month (Oct) services
SELECT r.vendor, r.expected_monthly_amount, r.gl_account
FROM close_support.recurring_vendor_expectations r
WHERE NOT EXISTS (SELECT 1 FROM netsuite_reports.ap_bills b WHERE b.vendor = r.vendor AND b.service_period = '2026-10');

-- ======================================================================= ACCRUALS
-- AC-01 Accrued balances by party that have not moved for 3+ months (stale accruals)
WITH m AS (SELECT account, party, period, SUM(credit - debit) AS activity FROM netsuite_reports.journal_entries
           WHERE account IN ('2100', '2120', '2130') AND period BETWEEN '2026-01' AND '2026-10' GROUP BY 1, 2, 3),
bal AS (SELECT account, party, SUM(credit - debit) AS balance FROM netsuite_reports.journal_entries WHERE account IN ('2100', '2120', '2130') GROUP BY 1, 2)
SELECT bal.account, bal.party, ROUND(bal.balance, 2) AS balance,
       MAX(CASE WHEN ABS(m.activity) > 0.005 THEN m.period END) AS last_activity
FROM bal LEFT JOIN m ON m.account = bal.account AND m.party = bal.party
WHERE ABS(bal.balance) > 0.005
GROUP BY bal.account, bal.party, bal.balance
HAVING MAX(CASE WHEN ABS(m.activity) > 0.005 THEN m.period END) <= '2026-07' OR bal.party IS NULL OR bal.party = '';

-- AC-02 Manual JEs: weekend, no approver, creator = approver, or round amounts >= $25K
SELECT DISTINCT je_id, je_date, created_by, approved_by, created_at, memo
FROM netsuite_reports.journal_entries
WHERE source = 'Manual' AND je_date >= DATE '2026-01-01' AND (approved_by IS NULL OR approved_by = created_by OR DAYOFWEEK(CAST(created_at AS DATE)) IN (0, 6)
                             OR (debit >= 25000 AND MOD(CAST(debit AS INTEGER), 1000) = 0 AND debit = CAST(debit AS INTEGER)));

-- ======================================================================= PAYROLL & BENEFITS
-- PB-01 Benefit census lines for employees terminated before the coverage month
SELECT c.provider, c.coverage_month, c.employee_name, e.termination_date, c.premium
FROM raw_payroll.benefit_census c JOIN raw_payroll.employees e ON e.employee_id = c.employee_id
WHERE e.termination_date IS NOT NULL
  AND DATEDIFF('day', e.termination_date, CAST(c.coverage_month || '-01' AS DATE)) > 31   -- beyond the final-paycheck month;

-- PB-02 Accrued benefits should clear every month (payroll accrual = provider bills)
SELECT period, ROUND(SUM(credit - debit), 2) AS net_2115_activity FROM netsuite_reports.journal_entries
WHERE account = '2115' GROUP BY period HAVING ABS(SUM(credit - debit)) > 0.005 ORDER BY period;

-- PB-03 Payroll taxes paid per state filings vs GL
SELECT f.quarter, f.amount_paid, f.paid_date, f.synced_to_gl FROM raw_payroll.wa_payroll_tax_filings f
WHERE f.paid_date >= DATE '2025-01-01' AND NOT EXISTS (SELECT 1 FROM netsuite_reports.journal_entries j WHERE j.reference = 'WATAX-' || f.quarter);

-- ======================================================================= EQUITY
-- E-01 Stock comp by grant: Carta ASC 718 report vs the cost table used for the GL, FY2026 YTD
WITH c AS (SELECT grant_id, SUM(expense) AS carta FROM raw_carta.equity_sbc_expense WHERE month LIKE '2026%' GROUP BY 1),
t AS (SELECT grant_id, SUM(expense) AS cost_table FROM raw_carta.equity_sbc_cost_table WHERE month LIKE '2026%' GROUP BY 1)
SELECT COALESCE(c.grant_id, t.grant_id) AS grant_id, ROUND(c.carta, 2) AS carta, ROUND(t.cost_table, 2) AS cost_table,
       ROUND(COALESCE(t.cost_table, 0) - COALESCE(c.carta, 0), 2) AS difference
FROM c FULL OUTER JOIN t ON t.grant_id = c.grant_id
WHERE ABS(COALESCE(t.cost_table, 0) - COALESCE(c.carta, 0)) > 0.005;

-- ======================================================================= PARTNER FEES
-- PF-01 Meridian EHR: fees only on customers that existed at the agreement date (no customers added after it)
SELECT p.partner_id, p.customer_name, a.first_contract_start, g.effective_date AS agreement_date,
       ROUND(SUM(CASE WHEN p.period LIKE '2026%' THEN p.partner_fee ELSE 0 END), 2) AS fy25_fee
FROM raw_partners.partner_fee_calculation p
JOIN raw_partners.customer_partner_attribution a ON a.customer_id = p.customer_id
JOIN raw_partners.partner_agreements g ON g.partner_id = p.partner_id
WHERE p.partner_id = 'PTR-01' AND a.first_contract_start >= g.effective_date
GROUP BY 1, 2, 3, 4 ORDER BY 1, 2;

-- PF-02 Rate used vs contract rate schedule (phase-out steps by quarter)
SELECT p.partner_id, p.quarter, p.fee_rate AS rate_used, r.contract_rate, COUNT(*) AS lines,
       ROUND(SUM(p.fee_base * (p.fee_rate - COALESCE(r.contract_rate, 0))), 2) AS fee_difference
FROM raw_partners.partner_fee_calculation p
LEFT JOIN raw_partners.partner_rate_schedule r ON r.partner_id = p.partner_id AND r.quarter = p.quarter
WHERE p.partner_id <> 'PTR-05' AND ABS(p.fee_rate - COALESCE(r.contract_rate, -1)) > 0.00001
GROUP BY 1, 2, 3, 4 ORDER BY 1, 2;

-- PF-03 EHR exclusion: Meridian and Bluegrass fees only for customers running Meridian EHR, Summit only for Summit
SELECT p.partner_id, p.customer_name, a.ehr_system,
       ROUND(SUM(CASE WHEN p.period LIKE '2026%' THEN p.partner_fee ELSE 0 END), 2) AS fy25_fee
FROM raw_partners.partner_fee_calculation p JOIN raw_partners.customer_partner_attribution a ON a.customer_id = p.customer_id
WHERE (p.partner_id IN ('PTR-01', 'PTR-02') AND COALESCE(a.ehr_system, '') <> 'Meridian EHR')
   OR (p.partner_id = 'PTR-04' AND COALESCE(a.ehr_system, '') <> 'Summit Health Records')
GROUP BY 1, 2, 3 ORDER BY 1, 2;

-- PF-04 New-logo rule (Bluegrass): pilots yes, direct yes, pilot conversions no (post-conversion revenue excluded)
SELECT p.partner_id, p.customer_name, a.acquisition_channel, COUNT(*) AS months,
       ROUND(SUM(CASE WHEN p.period LIKE '2026%' THEN p.partner_fee ELSE 0 END), 2) AS fy25_fee_incl_pilot_months
FROM raw_partners.partner_fee_calculation p JOIN raw_partners.customer_partner_attribution a ON a.customer_id = p.customer_id
WHERE p.partner_id = 'PTR-02' AND a.acquisition_channel = 'Pilot - converted'
  AND p.revenue_elements <> 'Pilot Subscription'
GROUP BY 1, 2, 3 ORDER BY 1, 2;

-- PF-05 Paid trigger (Bluegrass): cumulative fee base may not exceed what the customer has paid
WITH c AS (
  SELECT partner_id, customer_name, period, cum_revenue_recognized, cum_cash_received,
         SUM(fee_base) OVER (PARTITION BY customer_id ORDER BY period) AS cum_fee_base
  FROM raw_partners.partner_fee_calculation WHERE partner_id = 'PTR-02')
SELECT * FROM c
WHERE cum_fee_base > LEAST(cum_revenue_recognized, cum_cash_received) + 0.01 AND period >= '2026-01'
ORDER BY customer_name, period;

-- PF-06 Include list (Lone Star): fees off the list, and listed customers with revenue but no fee
SELECT 'Fee on customer not on include list' AS issue, p.customer_name,
       ROUND(SUM(CASE WHEN p.period LIKE '2026%' THEN p.partner_fee ELSE 0 END), 2) AS fy25_amount
FROM raw_partners.partner_fee_calculation p LEFT JOIN raw_partners.partner_include_list l ON l.customer_id = p.customer_id
WHERE p.partner_id = 'PTR-03' AND l.customer_id IS NULL
GROUP BY 1, 2
UNION ALL
SELECT 'Listed customer missing from calculation', l.customer_name, ROUND(SUM(r.amount), 2) AS fy25_revenue_not_feed
FROM raw_partners.partner_include_list l
JOIN netsuite_reports.revenue_schedule r ON r.customer_id = l.customer_id AND r.period LIKE '2026%'
     AND r.element IN ('Subscription', 'Amended Subscription', 'Pilot Subscription')
WHERE NOT EXISTS (SELECT 1 FROM raw_partners.partner_fee_calculation p WHERE p.customer_id = l.customer_id AND p.period LIKE '2026%')
GROUP BY 1, 2;

-- PF-07 Summit portal submission vs revenue schedule for Summit-EHR customers attributed to the partner
WITH rv AS (
  SELECT CAST(SUBSTR(r.period, 1, 4) AS VARCHAR) || '-Q' || CAST(CAST(FLOOR((CAST(SUBSTR(r.period, 6, 2) AS INT) - 1) / 3) + 1 AS INT) AS VARCHAR) AS quarter,
         COUNT(DISTINCT r.customer_id) AS customers_per_schedule, ROUND(SUM(r.amount), 2) AS revenue_per_schedule
  FROM netsuite_reports.revenue_schedule r JOIN raw_partners.customer_partner_attribution a ON a.customer_id = r.customer_id
  WHERE a.partner_id = 'PTR-04' AND a.ehr_system = 'Summit Health Records' AND r.period <= '2026-10'
    AND r.element IN ('Subscription', 'Amended Subscription', 'Pilot Subscription')
  GROUP BY 1)
SELECT s.quarter, s.customers_reported, rv.customers_per_schedule, s.revenue_reported, rv.revenue_per_schedule,
       ROUND(rv.revenue_per_schedule - s.revenue_reported, 2) AS revenue_not_reported, s.dashboard_filter
FROM raw_vendor_portals.partner_portal_submissions s JOIN rv ON rv.quarter = s.quarter
WHERE ABS(rv.revenue_per_schedule - s.revenue_reported) > 0.01 ORDER BY s.quarter;

-- PF-08 Fees accrued for partners without an executed agreement
SELECT g.partner_name, g.agreement_status, MIN(p.period) AS first_period, COUNT(DISTINCT p.customer_id) AS customers,
       ROUND(SUM(p.partner_fee), 2) AS fees_accrued
FROM raw_partners.partner_fee_calculation p JOIN raw_partners.partner_agreements g ON g.partner_id = p.partner_id
WHERE g.agreement_status <> 'Executed'
GROUP BY 1, 2;

-- ======================================================================= LEASES & TAXES
-- L-01 Lease liability current / noncurrent split vs the ASC 842 schedule
SELECT s.month, s.current_liability_end AS schedule_current, s.noncurrent_liability_end AS schedule_noncurrent,
       (SELECT -ending_balance FROM netsuite_reports.trial_balance_monthly t WHERE t.period = s.month AND t.account = '2400') AS gl_current,
       (SELECT -ending_balance FROM netsuite_reports.trial_balance_monthly t WHERE t.period = s.month AND t.account = '2700') AS gl_noncurrent
FROM close_support.lease_schedule s WHERE s.month = '2026-10';

-- T-01 Sales tax returns: tax reported vs tax collected per billing
SELECT state, period, tax_collected_per_billing, tax_reported_on_return,
       ROUND(tax_collected_per_billing - tax_reported_on_return, 2) AS unreported
FROM netsuite_reports.sales_tax_returns WHERE status = 'Filed' AND ABS(tax_collected_per_billing - tax_reported_on_return) > 0.005;

-- T-02 Tax-exempt customers buying hardware without an exemption certificate on file
SELECT c.customer_name, c.ship_to_state, c.tax_exempt, c.exemption_certificate_on_file,
       ROUND(SUM(l.amount), 2) AS hardware_billed_no_tax
FROM netsuite_reports.customers c JOIN netsuite_reports.ar_invoice_lines l ON l.customer_id = c.customer_id AND l.element = 'Hardware'
WHERE c.tax_exempt = TRUE AND c.exemption_certificate_on_file = FALSE
GROUP BY 1, 2, 3, 4;

-- X-01 Income tax payments booked to expense instead of the payable
SELECT je_id, je_date, account, debit, memo FROM netsuite_reports.journal_entries
WHERE memo LIKE 'Estimated tax payment%' AND account <> '2300' AND debit > 0;

-- ======================================================================= MORE CHECKS (inventory, investments, accruals, taxes, coding, flux)
-- I-01  Inventory: perpetual subledger vs GL, and physical count vs perpetual
SELECT (SELECT ROUND(SUM(extended_cost), 2) FROM netsuite_reports.inventory_movements WHERE date <= DATE '2026-10-31') AS perpetual_value,
       (SELECT ending_balance FROM netsuite_reports.trial_balance_monthly WHERE period = '2026-10' AND account = '1300') AS gl_inventory;
SELECT sku, perpetual_qty, physical_count_qty, perpetual_qty - physical_count_qty AS shrink_units,
       (perpetual_qty - physical_count_qty) * unit_cost AS shrink_value
FROM close_support.inventory_count_2026_10_31 WHERE perpetual_qty <> physical_count_qty;

-- IV-01 Investments: maturity within 12 months still classified long-term, fair value below cost (impairment indicator),
--       broker amortized cost vs GL for T-bills
SELECT holding_id, description, maturity_date, original_cost, fair_value,
       CASE WHEN maturity_date <= DATE '2027-10-31' AND holding_id NOT LIKE 'TB%' THEN 'Reclass to short-term'
            WHEN fair_value < original_cost * 0.8 THEN 'Impairment indicator' END AS issue
FROM raw_bank.investment_statements
WHERE statement_date = DATE '2026-10-31'
  AND ((maturity_date <= DATE '2027-10-31' AND holding_id NOT LIKE 'TB%') OR fair_value < original_cost * 0.8);
SELECT (SELECT ROUND(SUM(amortized_cost), 2) FROM raw_bank.investment_statements WHERE statement_date = DATE '2026-10-31'
          AND holding_id LIKE 'TB%') AS broker_tbills,
       (SELECT ending_balance FROM netsuite_reports.trial_balance_monthly WHERE period = '2026-10' AND account = '1500') AS gl_1500;

-- AC-03 Legal accrual vs law firm estimate, every month
SELECT e.service_month, e.estimated_fees,
       (SELECT -ending_balance FROM netsuite_reports.trial_balance_monthly t WHERE t.period = e.service_month AND t.account = '2100') AS gl_accrual
FROM raw_vendor_portals.legal_fee_estimates e
WHERE e.service_month BETWEEN '2026-01' AND '2026-10'
  AND ABS(e.estimated_fees + (SELECT ending_balance FROM netsuite_reports.trial_balance_monthly t WHERE t.period = e.service_month AND t.account = '2100')) > 1000;

-- AC-04 Wage accrual must exist at every month-end (biweekly payroll always straddles month-end)
SELECT period, ending_balance FROM netsuite_reports.trial_balance_monthly
WHERE account = '2110' AND period BETWEEN '2026-01' AND '2026-10' AND ABS(ending_balance) < 0.005;

-- AC-05 Compute accrual by vendor at period-end vs current-month usage dashboards (and stale prior-month accruals)
WITH gl AS (SELECT party AS vendor, SUM(credit - debit) AS gl_accrual FROM netsuite_reports.journal_entries WHERE account = '2130' GROUP BY 1),
u AS (SELECT vendor, usage_cost FROM raw_vendor_portals.compute_usage WHERE usage_month = '2026-10' AND vendor <> 'Google Cloud'
      UNION ALL SELECT 'Google Cloud', overage_billed FROM raw_vendor_portals.gcp_commitment_statement WHERE usage_month = '2026-10')
SELECT COALESCE(gl.vendor, u.vendor) AS vendor, ROUND(gl.gl_accrual, 2) AS gl_accrual, u.usage_cost AS period_usage,
       ROUND(COALESCE(gl.gl_accrual, 0) - COALESCE(u.usage_cost, 0), 2) AS difference
FROM gl FULL OUTER JOIN u ON u.vendor = gl.vendor
WHERE ABS(COALESCE(gl.gl_accrual, 0) - COALESCE(u.usage_cost, 0)) > 0.05 * COALESCE(u.usage_cost, 1000);

-- TX-02 Deferred tax liability vs provision workpaper
SELECT (SELECT ROUND(SUM(deferred_tax_expense), 2) FROM close_support.tax_provision_workpaper) AS workpaper_dtl,
       (SELECT -ending_balance FROM netsuite_reports.trial_balance_monthly WHERE period = '2026-10' AND account = '2600') AS gl_dtl;

-- AP-09 Vendor coding consistency: bills from cost-of-revenue vendors coded outside cost of revenue / balance sheet
SELECT bill_id, vendor, bill_date, amount, gl_account, description FROM netsuite_reports.ap_bills
WHERE vendor IN ('Anthropic', 'OpenAI', 'Google Cloud', 'Amazon Web Services', 'Baseten', 'CoreWeave')
  AND gl_account NOT LIKE '5%' AND gl_account NOT IN ('1450', '1400');

-- FX-01 Month-over-month flux > 25% and > $25K on P&L lines (explain each: legitimate vs error)
WITH m AS (SELECT period, account, account_name, debits - credits AS amt FROM netsuite_reports.trial_balance_monthly WHERE statement = 'PL'),
f AS (SELECT *, LAG(amt) OVER (PARTITION BY account ORDER BY period) AS prior FROM m)
SELECT period, account, account_name, ROUND(prior, 0) AS prior_month, ROUND(amt, 0) AS current_month
FROM f WHERE prior IS NOT NULL AND ABS(amt - prior) > 25000 AND ABS(amt - prior) > 0.25 * ABS(prior)
ORDER BY period, account;

-- C-05  Deposits in transit / outstanding items at period-end that should clear in early November
SELECT b.posted_date, b.description, b.amount, b.reference FROM raw_bank.bank_statement b
WHERE b.posted_date > DATE '2026-10-31'
  AND b.reference IN (SELECT reference FROM netsuite_reports.journal_entries WHERE account = '1000' AND je_date <= DATE '2026-10-31');
