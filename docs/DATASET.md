# Dataset guide — Curiosity AI, Inc. (fictional)

A complete, internally consistent set of **fake** books for a fictional AI SaaS company, built for practicing
month-end close, balance sheet reconciliations, flux analysis, and journal entry testing in SQL/Python
(DuckDB locally → Snowflake later).

> All data is invented. Vendor names (Anthropic, OpenAI, Google Cloud, AWS, Baseten, Salesforce…) are used
> only as realistic labels; every amount, invoice, and customer is fictional.

## The company

**Curiosity AI, Inc.** — founded Jan-2024, sells AI documentation software **and** the recording hardware that goes
with it. **~80% software & services, ~20% hardware.**

| Period | Status | Revenue | Net income |
|---|---|---|---|
| FY2025 (Jan–Dec 2025) | Prior year, closed | ~$81.6M | ~-$13.3M |
| FY2026 YTD (Jan–Oct 2026) | Current year; **Oct-2026 is the month being closed** | ~$142.4M | ~+$13.6M |

500 employees at 10/31/2026 (up from ~160 in Jan-2024). Funded by a $25M Series A (Jan-2024) and an $80M Series B (Jun-2024).
The books run Jan-2024 to Oct-2026. The GL export covers Jan-2025 to Oct-2026 (with a 12/31/2024 opening balance entry);
FY2025 P&L closes to retained earnings at 1/1/2026. All planted problems and reconciliations are as of **10/31/2026**.

### Products and price book

5 products: 3 SaaS + 2 hardware. Each SaaS product has **three tiers plus a usage-based plan** (`price_book.csv`):

| Product | Tier 1 (per seat) | Tier 2 (per seat) | Tier 3 (unlimited seats) | Usage plan (committed minimum + overage) |
|---|---|---|---|---|
| P1 Curiosity Clinical Notes | Essentials $99/provider/mo | Professional (EHR integrated) $179 | Enterprise Unlimited — $1,400/est. provider/yr, min $60K | Pay-per-Encounter $1.75/encounter |
| P2 Curiosity Legal Transcribe | Solo $79/attorney/mo | Firm $139 | Enterprise Unlimited — $1,100/est. attorney/yr, min $40K | Pay-per-Hour $10/audio hour |
| P3 Curiosity Sales Call Intelligence | Starter $49/rep/mo | Pro $99 | Enterprise Unlimited — $800/est. rep/yr, min $30K | Pay-per-Minute $0.06/call minute |
| P4 Edge Recorder Kit (hardware) | $1,200 each (cost $540) | | | |
| P5 Mic Array Add-on (hardware) | $300 each (cost $120) | | | |

### Contract lifecycle (`contracts.csv`, `arr_movements.csv`)

Each customer has a master agreement (`MSA-C####`) and a chain of orders, linked by `parent_contract_id`:

| Order type | What happens | Accounting |
|---|---|---|
| Pilot - free | 2–12 month proof of concept for a small group on Tier 2, no fee | No consideration, so no revenue (ASC 606 contract criteria not met for revenue) |
| Pilot - paid | Same, with a pilot fee invoiced at signing | Fee recognized ratably over the pilot |
| New - Pilot conversion | ~60% of pilots convert at pilot end, usually to Tier 1 or 2 (Tier 3 for large orgs); some get the paid pilot fee credited on the first invoice | Full contract with implementation and hardware; the credit is a discount allocated across the contract |
| Pilot not converted / in progress | The pilot ends without a purchase, or is still running at the Oct-2026 close | Tracked in `arr_movements.csv` and `customers.acquisition_channel` (no ARR) |
| New - Direct | Signs straight onto Enterprise Unlimited (Tier 3) or a usage plan, no pilot | Full contract, SSP allocation |
| Expansion - add seats | Mid-term seat adds, co-termed to the current contract end; kits for new seats at list | New order for the remaining months |
| Renewal / Renewal - Upgrade / - Downgrade / - Contraction | At term end: 5% uplift, seat growth or reduction, tier change, usage plan → unlimited | New term contract |
| Churn | Customer does not renew (~9%) | ARR goes to zero in `arr_movements.csv` |

### Commercial terms (50 contract templates)

Templates (`contract_templates.csv`) set the commercial terms of each deal:

- **Term:** 12, 24, 36, or 48 months
- **Billing:** monthly / quarterly / annual in advance, full term upfront, **annual starting at go-live** (implementation
  months 1–3, subscription service and billing start month 4), or **ramped** (year 1 billed at 50%, year 2 at 75%,
  year 3+ at 100%)
- **Payment terms:** Net 15 / 30 / 45 / 60 / 90 — set per invoice, so they can change mid-contract
- **Fees:** discount, implementation (distinct or not), premium support, hardware bundle

46 templates cover the three SaaS products; 4 are hardware-only (kits; kits + mics; kits + 12-month support plan;
mics prepaid at order).

### Amendments (`contract_amendments.csv`)

Multi-year contracts get amended mid-term, often in year 2 or 3. Amendments keep the **same contract ID** and add a new
**version** of the contract lines (`contract_lines.version`, `amendment_id`):

| Amendment type | Example | Accounting |
|---|---|---|
| Upgrade (+ billing change + payment terms change) | Tier 1 → Tier 3 in year 2, annual → quarterly billing, Net 30 → Net 60 | Prospective: unrecognized consideration + new consideration recognized over the remaining term |
| Billing frequency change | Annual → monthly for cash-flow reasons | Prospective (same total); new invoice schedule |
| Payment terms change | Net 30 → Net 90 | No revenue impact; future invoices carry new terms |
| Blend and extend | +12 or +24 months at a 5% uplift | Prospective over the extended term |

Expansions (added seats) are separate **co-termed orders** linked by `parent_contract_id`, and can carry their own
billing frequency and payment terms.

Revenue recognition by element:

| Contract element | Billing | Revenue recognition (ASC 606) | Account |
|---|---|---|---|
| Subscription — per seat or unlimited | Per template frequency, in advance (or from go-live, or ramped) | Ratably (straight-line) over the service term — ramped billing creates contract assets early | 4000 |
| Committed usage (annual minimum) | Quarterly/annual in advance | As consumed; unused commitment recognized as **breakage** at each contract-year end | 4010 |
| Usage overage (above the commitment) | Monthly in arrears | As consumed (via Unbilled Receivables) | 4010 |
| Implementation fee — not distinct | 100% at signing | Ratably over the contract term | 4030 |
| Implementation fee — distinct service | 50% at signing, 50% at go-live (month 3) | Over the 3-month implementation | 4030 |
| Premium support (15% or 20%) | With subscription | Ratably over the term | 4040 |
| Hardware — at list, 50% off, or free in bundle | On shipment (or prepaid at order) | Point in time, on shipment | 4020 |
| Hardware support plan | Upfront | Ratably over 12 months | 4040 |

**Allocation:** each contract's transaction price is allocated to its performance obligations on **relative
standalone selling price** (list price = SSP). When hardware is discounted or free in a bundle, more revenue is
allocated to the hardware than is billed for it, so revenue can run ahead of billing → **contract asset (1250)**.
When billing runs ahead (annual / upfront), the excess is **deferred revenue (2200)**. Mid-term expansions and
upgrades are treated as separate contracts for the added goods/services at their standalone prices (co-termed).

**How it flows to the GL**

```
price_book + contract_templates → contracts (orders) → contract_lines (SSP, billed, allocated) → revenue_schedule
                                        │
                                        └→ billing schedule → ar_invoices + ar_invoice_lines → JE: Dr AR / Cr Deferred Revenue
revenue_schedule → month-end JE: Dr Deferred Revenue / Cr 4000-4040 (by customer and product)
contract waterfall (billed vs recognized) → month-end JE: Dr Contract Assets / Cr Deferred Revenue (auto-reverses)
hardware_shipments → JE at ship date: Dr COGS-Hardware / Cr Inventory
usage_statements → commitment drawdown (in revenue_schedule) + overage: Dr Unbilled / Cr Usage Revenue → invoiced on the 5th
```

Revenue, deferred revenue, and hardware COGS lines carry a `product_id` (NetSuite **class**), so you can build a
P&L by product.

**Customers (500)** are named for what they do and grouped into four segments that match the product lines:
Healthcare → Clinical Notes (e.g. "Harbor Primary Care"), Legal → Legal Transcribe ("Juniper Employment Law Firm"),
Sales Teams and Contact Centers → Sales Call Intelligence ("Mission Insurance Agency", "Orchard Help Desk Outsourcing").
See `customers.csv`.

**Vendors (500)** are also self-describing ("Fremont Monitor & Peripherals", "Ocean Event Productions",
"Lakeview Plumbing & Repair", "Seaside Tech Staffing") with a category in `vendors.csv`. Key suppliers include the
compute vendors (Anthropic, OpenAI, Google Cloud with a 2026 committed-use prepayment, AWS, Baseten), the hardware
contract manufacturer, the law firm, and SaaS tools.

## Quick start and folder layout

See the repository [README](../README.md).

## Data dictionary — which file reconciles which account

| Account | GL source | Independent support to reconcile against |
|---|---|---|
| Master data | | `customers.csv`, `vendors.csv`, `products.csv`, `price_book.csv`, `contract_templates.csv`, `departments.csv`, `chart_of_accounts.csv` |
| Contracts & ARR | | `contracts.csv` (orders by type, current vs original terms), `contract_lines.csv` (by version), `contract_amendments.csv`, `arr_movements.csv`, `usage_statements.csv` |
| 1000 Cash | `journal_entries`, `trial_balance_monthly` | `bank_statement.csv` (through 1/15/2026), `bank_statement_month_end_balances.csv` |
| 1100 Accounts Receivable | " | `ar_invoices.csv` (incl. credit memos), `ar_receipts.csv`, `customers.csv` |
| 1200 Unbilled Receivables | " | `unbilled_schedule.csv` (usage overage), `usage_statements.csv` |
| 1300 Inventory | " | `inventory_movements.csv` (perpetual), `hardware_shipments.csv`, `inventory_count_2026-10-31.csv` |
| 1400 Prepaid Expenses | " | `prepaid_schedule.csv` |
| 1450 Prepayments & Deposits | " | `gcp_commitment_statement.csv`, `vendor_deposits.csv` |
| 1500 Short-term Investments | " | `investment_statements.csv` (T-bills) |
| 1600 Loan Receivable | " | `loan_amortization_schedule.csv` |
| 1700/1710/1750 Fixed Assets & A/D | " | `fixed_asset_register.csv` |
| 1800 Long-term Investments | " | `investment_statements.csv` (CD, equity investment) |
| 2000 Accounts Payable | " | `ap_bills.csv` (includes Nov-2026 bills for subsequent-disbursement testing) |
| 2100 Accrued Legal | " | `legal_fee_estimates.csv`, `ap_bills.csv` |
| 2110 Accrued Salaries & Wages | " | `payroll_register.csv`, `payroll_register_by_employee.csv` |
| 3000 APIC / 6070 Stock comp | " | `equity_sbc_expense.csv`, `equity_exercises.csv`, `equity_option_grants.csv` |
| 2120 Accrued Consulting | " | `consulting_timesheets.csv` |
| 2130 Accrued Compute | " | `compute_usage.csv`, `gcp_commitment_statement.csv`, `ap_bills.csv` |
| 1250 Contract Assets / 2200 Deferred Revenue | " | contract waterfall: `ar_invoice_lines.csv` (billed) vs `revenue_schedule.csv` (recognized); `contracts.csv`, `contract_lines.csv` |
| 2300 Income Tax Payable | " | `tax_provision_workpaper.csv`, `tax_payments.csv` |
| 2600 Deferred Income Tax | " | `tax_provision_workpaper.csv` |
| 4000–4040 Revenue | " | `revenue_schedule.csv` (by product/stream), `unbilled_schedule.csv` (usage), `hardware_shipments.csv` (cutoff) |
| 5000–5040 Compute COGS | " | `compute_usage.csv`, `ap_bills.csv`, `gcp_commitment_statement.csv` |
| 6xxx Operating expenses | " | `ap_bills.csv`, `payroll_register.csv`, `prepaid_schedule.csv`, `fixed_asset_register.csv` |

**Ledger notes**
- `journal_entries.csv` = opening balance entry (`JE-OB-20241231`) + every entry line from Jan-2025 to Oct-2026. Columns include
  source, party (customer/vendor), reference, created_by, approved_by, and created_at timestamp for JE testing.
- `trial_balance_monthly.csv` = beginning, debits, credits, ending for every account, Jan-2025 to Oct-2026 (P&L resets each January).
  Debits are positive, credits negative.
- `reference` links GL lines to subledgers (invoice IDs, bill IDs, payment IDs, receipt IDs).

## Edge cases and control checks

The data deliberately contains the messy situations a real close runs into, so that every account reconciliation
has something to find. Each control check in `sql/09_control_checks.sql` returns **exceptions only**; the catalog
(`close_support.control_checks_catalog`) lists 56 checks by account, what each tests, its data sources, and frequency.

| Area | Situations in the data | Supporting files |
|---|---|---|
| Cash (1000, 1010) | Payroll-tax payments that never synced to the GL, bank fees, duplicate payments, deposits in transit; a separate customer-deposit account where deposits should come in and sweep out | `bank_statement*.csv`, `wa_payroll_tax_filings.csv`, `customer_deposits.csv` |
| AR (1100) | Aging over 90/120 days, customers who stopped paying, negative balances from research grants and overpayments, invoices billed after churn, unapplied / misposted cash | `ar_invoices.csv`, `ar_receipts.csv`, `research_grants.csv`, `arr_movements.csv` |
| Customer deposits (2250) | Stale unapplied deposit, deposit applied twice | `customer_deposits.csv` |
| Prepaids (1400) / Prepayments (1450) | Fixed-term GPU capacity booked as a prepayment, service-ended balances, usage commitment amortized straight-line vs vendor drawdown, vendor statement with a missing month | `prepaid_schedule.csv`, `vendor_drawdown_reports.csv`, `vendor_statements_skydial.csv`, `gcp_commitment_statement.csv` |
| Fixed assets | Below-threshold items, a vendor rebate set up as a negative asset, a Ramp refund never synced (asset still depreciating), disposal not booked | `fixed_asset_register.csv`, `fixed_asset_additions_proposal.csv`, `ramp_transactions.csv` |
| AP, Ramp & POs (2000, 2010) | Duplicate invoices, cutoff, overbilled PO, POs stuck in security/finance approval, funds that should be POs (> $50K, several vendor trials in one fund), missing recurring bills | `ap_bills.csv`, `purchase_orders.csv`, `ramp_funds.csv`, `ramp_transactions.csv`, `ramp_statements.csv`, `recurring_vendor_expectations.csv` |
| Accruals | Under-accruals vs estimates/usage, stale and unsupported accruals, missing month-end accruals | `legal_fee_estimates.csv`, `compute_usage.csv`, `consulting_timesheets.csv` |
| Benefits (2115) | Carrier still billing terminated employees | `benefit_provider_invoices.csv`, `benefit_census.csv` |
| Partner revenue share (2150, 5090) | Five partners, five fee rules: phase-out rate by quarter (10% to 2%) for existing customers only, 3% once revenue is recognized AND paid, include list, portal-reported revenue, an unsigned agreement. Errors: customers added after the agreement date, rate not stepped down, non-EHR customers, pilot conversions, fee before payment, off-list and missing list customers, portal report missing a customer, fee with no executed agreement | `partner_agreements.csv`, `partner_rate_schedule.csv`, `partner_include_list.csv`, `partner_portal_submissions.csv`, `customer_partner_attribution.csv`, `partner_fee_calculation.csv`, `ar_receipts.csv` |
| Leases (1850, 2400, 2700) | ASC 842 operating lease with escalations; current/noncurrent split not updated | `lease_terms.csv`, `lease_schedule.csv` |
| Sales tax (2350) | Return under-reported vs billing; tax-exempt customer without a certificate | `sales_tax_returns.csv`, `customers.csv` |
| Equity (6070, 3000) | Forfeiture not booked; RSU valued at the wrong 409A in the SBC cost table | `equity_sbc_expense.csv`, `equity_sbc_cost_table.csv` |

`customers.csv` also carries ship-to state, tax-exempt status and certificate, and EHR system; `contracts.csv` carries
`new_logo_flag` (pilots and direct deals) and `new_customer_flag` (pilots, pilot conversions and direct deals).

## People and equity

- **Employees** (`employees.csv`): 571 people ever employed, 500 active at 10/31/2026, with title, level, department, location, manager, hire/termination
  dates, salary (2024, 2025 and 2026 after 4% annual raises), and new-hire option grant. Salary bands by title are in `salary_bands.csv`.
- **Payroll** is built bottom-up: `payroll_register_by_employee.csv` (biweekly) applies the rate table in
  `payroll_tax_benefit_rates.csv` — Social Security up to the wage base, Medicare, FUTA/CA SUI/ETT on the first $7,000,
  $1,150/month medical, 4% 401(k) match. It rolls up to `payroll_register.csv` (by department) and to the GL:
  6000 Salaries & Wages, 6010 Employer Payroll Taxes, 6020 Employee Benefits, and 5060 for the cost-of-revenue share.
- **Equity (Carta-style exports)**: `equity_share_classes.csv`, `equity_stakeholders.csv` (founders, Series A
  and Series B investors), `equity_option_grants.csv` (4-year / 1-year cliff options, strike = 409A FMV, Black-Scholes fair value),
  `equity_vesting_schedule.csv`, `equity_409a_valuations.csv`, `equity_black_scholes_assumptions.csv`,
  `equity_exercises.csv`, and `equity_sbc_expense.csv` — the ASC 718 expense report by employee, month, and
  department (straight-line, forfeitures recognized as they occur). The GL books it monthly: Dr 6070 Stock-Based
  Compensation (by department) / Cr 3000 APIC; option exercises: Dr Cash / Cr APIC.

## Departments

Every cost of revenue **and** operating expense line carries a department (`department_id`, `department`,
`department_category` in `journal_entries.csv`; list in `departments.csv`). The P&L line (cost of revenue vs. opex)
comes from the **account**; the function (R&D / S&M / G&A) comes from the **department** — so cost of revenue is
spread across all three categories, the way it is in a real ERP.

| Category | Departments |
|---|---|
| R&D | 110 Engineering - Platform · 120 Engineering - ML & AI · 131 Product - Clinical Documentation · 132 Product - Legal Transcription · 133 Product - Sales Call Intelligence · 134 Product - Platform & API |
| S&M | 210 Sales · 220 Marketing · 230 Customer Success |
| G&A | 310 Finance (FP&A & Treasury) · 315 Accounting · 320 Legal · 330 Human Resources · 335 Workplace & Facilities · 340 IT & Security · 350 Executive · 360 Supply Chain & Fulfillment |

How cost of revenue lands in departments:
- **Compute (5000–5040)** is charged to the departments whose workloads use it — mostly the four product service
  lines and Engineering (R&D), plus Customer Success's support copilot (S&M) and IT & Security tooling (G&A).
- **Personnel (5060)**: 50% of Customer Success, 25% of Engineering - Platform (on-call infra), and 60% of Supply Chain
  payroll is cost of revenue; the rest of each department's payroll is opex (6000).
- **Hardware (5050) and freight (5070)** sit in Supply Chain & Fulfillment (G&A).

Payroll is split by department in both the GL and `payroll_register.csv` (with headcount). Revenue, balance sheet,
and income tax lines have no department.

## NetSuite tables (schema `raw_netsuite`)

The same general ledger, shaped like NetSuite data synced to Snowflake (SuiteAnalytics Connect / Fivetran).
They load into the `raw_netsuite` schema (e.g. `raw_netsuite.transactionaccountingline`). There is no ready-made trial balance — you build it with joins
(see `sql/05_netsuite_trial_balance.sql`).

| Table | What it holds | Key joins |
|---|---|---|
| `transaction` | One row per transaction. `type` = Journal, CustInvc, CustPymt, VendBill, VendPymt, ItemShip, Deposit | `postingperiod` → accountingperiod.id, `entity` → entity.id, `createdby` → employee.id |
| `transactionline` | Line detail: department, class (product), entity, memo, `mainline` flag | `transaction` → transaction.id, `department` → department.id |
| `transactionaccountingline` | GL impact per line: account, debit, credit, amount | (`transaction`, `transactionline`) → transactionline (`transaction`, `id`); `account` → account.id |
| `account` | Chart of accounts with NetSuite `accttype` (Bank, AcctRec, COGS, Expense…) | |
| `accountingperiod` | Months, quarters, and fiscal year with `parent` hierarchy | |
| `department` | Categories (R&D, S&M, G&A) as parents of departments | `parent` → department.id |
| `classification` | Products (NetSuite "class") | transactionline.`class` → classification.id |
| `entity`, `customer`, `vendor`, `employee`, `subsidiary` | Master data by internal ID | |

Subledgers from other systems (billing, bank, payroll, usage dashboards, law firm estimates) live in their own schemas (`raw_bank`, `raw_payroll`, `raw_vendor_portals`, ...) — in real
life you reconcile NetSuite against exactly these kinds of outside sources.

## Company accounting policies (use these in your reconciliations)

- **Capitalization threshold:** $2,500. Straight-line depreciation, full month in month placed in service.
  Laptops 36 months, servers 60 months, furniture 84 months.
- **Accruals** (compute, legal, consulting, wages) are booked at month-end and **auto-reverse on day 1** of the next
  month; vendor invoices are then booked to expense when received.
- **Compute accrual basis:** vendor usage dashboard export at month-end (`compute_usage.csv`).
- **Legal accrual basis:** law firm's month-end fee estimate.
- **Wage accrual:** days worked but unpaid at month-end (biweekly payroll, paid Friday after period end).
- **Reconciliation threshold:** investigate unreconciled differences > $1,000; flux > 25% and > $25,000.
- Investments maturing within 12 months of the balance sheet date are classified as short-term.

## Suggested workflow

1. Run `01_tb_integrity.sql` — confirm the ledger is complete and balanced.
2. Run `02_flux_analysis.sql` — note every unusual move; each one needs an explanation.
3. Use `03_cash_reconciliation.sql` as the pattern and build a reconciliation for **each balance sheet account**:
   GL balance → subledger/support balance → list of reconciling items → unexplained difference.
4. Do JE testing on `journal_entries.csv`: weekend/after-hours postings, round amounts, missing approver,
   creator = approver, unusual users, manual entries to COGS or revenue.
5. Propose adjusting journal entries for every error you find.
6. Compare with `answer_key/answer_key.csv` and `python answer_key/solution_checks.py`.

There are **68 planted items** across cash, AR, unbilled, inventory, prepaids, prepayments, investments,
loan receivable, fixed assets, AP, every accrual, deferred revenue, revenue recognition (wrong pattern, cutoff),
income taxes, stock comp, revenue, COGS, and opex.
A few are legitimate items that only need explaining — not every flux is an error.

## Moving to Snowflake

See the repository [README](../README.md#snowflake): `python load/load.py --target snowflake`, then `dbt build --target snowflake`.
