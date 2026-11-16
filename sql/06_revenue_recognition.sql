-- 06  Revenue recognition walkthrough: contract -> performance obligations -> schedule -> GL
-- ASC 606: price allocated on relative standalone selling price (SSP). Subscription and support ratable,
-- implementation ratable (not distinct) or over the implementation (distinct), hardware at shipment.

-- a) One contract end to end: template, lines (SSP vs billed vs allocated), and schedule
SELECT c.contract_id, c.customer_name, t.template_name, c.start_date, c.end_date, c.total_ssp, c.total_contract_value
FROM raw_salesforce.contracts c JOIN raw_salesforce.contract_templates t ON t.template_id = c.template_id
WHERE c.contract_id = (SELECT contract_id FROM raw_salesforce.contract_lines WHERE ABS(allocation_difference) > 0
                       ORDER BY ABS(allocation_difference) DESC LIMIT 1);

SELECT line_no, element, product_name, quantity, ssp_list_value, billed_value, allocated_transaction_price,
       allocation_difference, revenue_account, recognition_method, recognition_start, recognition_end
FROM raw_salesforce.contract_lines
WHERE contract_id = (SELECT contract_id FROM raw_salesforce.contract_lines WHERE ABS(allocation_difference) > 0
                     ORDER BY ABS(allocation_difference) DESC LIMIT 1)
ORDER BY line_no;

-- b) FY2026 YTD revenue by product and stream: schedule vs GL
WITH sched AS (
    SELECT product_id, revenue_account AS account, SUM(amount) AS schedule_amt
    FROM netsuite_reports.revenue_schedule WHERE period BETWEEN '2026-01' AND '2026-10'
    GROUP BY 1, 2
),
gl AS (
    SELECT product_id, account, SUM(credit - debit) AS gl_amt
    FROM netsuite_reports.journal_entries
    WHERE account IN ('4000', '4020', '4030', '4040') AND period BETWEEN '2026-01' AND '2026-10'
    GROUP BY 1, 2
)
SELECT COALESCE(s.product_id, g.product_id) AS product_id, COALESCE(s.account, g.account) AS account,
       ROUND(s.schedule_amt, 2) AS schedule, ROUND(g.gl_amt, 2) AS gl, ROUND(g.gl_amt - s.schedule_amt, 2) AS difference
FROM sched s FULL OUTER JOIN gl g ON g.product_id = s.product_id AND g.account = s.account
ORDER BY 1, 2;

-- c) Deferred revenue / contract asset waterfall at 10/31/2026 by contract
WITH billed AS (
    SELECT l.contract_id, SUM(l.amount) AS billed
    FROM netsuite_reports.ar_invoice_lines l JOIN netsuite_reports.ar_invoices i ON i.invoice_id = l.invoice_id
    WHERE i.invoice_date <= DATE '2026-10-31' AND i.doc_type IN ('CONTRACT', 'HARDWARE')
    GROUP BY 1
),
recog AS (
    SELECT contract_id, SUM(amount) AS recognized FROM netsuite_reports.revenue_schedule WHERE period <= '2026-10' GROUP BY 1
)
SELECT SUM(CASE WHEN COALESCE(b.billed, 0) - COALESCE(r.recognized, 0) > 0
                THEN COALESCE(b.billed, 0) - COALESCE(r.recognized, 0) ELSE 0 END) AS deferred_revenue_per_subledger,
       SUM(CASE WHEN COALESCE(b.billed, 0) - COALESCE(r.recognized, 0) < 0
                THEN COALESCE(r.recognized, 0) - COALESCE(b.billed, 0) ELSE 0 END) AS contract_assets_per_subledger,
       (SELECT -ending_balance FROM netsuite_reports.trial_balance_monthly WHERE period = '2026-10' AND account = '2200') AS deferred_revenue_gl,
       (SELECT ending_balance FROM netsuite_reports.trial_balance_monthly WHERE period = '2026-10' AND account = '1250') AS contract_assets_gl
FROM billed b FULL OUTER JOIN recog r ON r.contract_id = b.contract_id;

-- d) Hardware cutoff: revenue recognized vs shipments
SELECT s.contract_id, s.customer_name, s.sku, s.quantity, s.ship_date, s.shipment_id
FROM netsuite_reports.hardware_shipments s
WHERE s.ship_date > DATE '2026-10-31';
