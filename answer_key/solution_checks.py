#!/usr/bin/env python3
"""
SPOILERS. Reference solution: reconciles every balance sheet account at the Oct-2026 close (10/31/2026) (GL vs independent source)
plus key P&L accounts, and shows the unexplained difference. Build your own reconciliations first, then compare.

Run:  python answer_key/solution_checks.py
"""
import os
import sys

import pandas as pd

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(ROOT, "load"))
from paths import csv  # noqa: E402

D = lambda f: pd.read_csv(csv(f), dtype={"account": str, "gl_account": str, "revenue_account": str})
YE, P, FY = "2026-10-31", "2026-10", "2026"

tb = D("trial_balance_monthly.csv")
gl = tb[tb.period == P].set_index("account").ending_balance
je = D("journal_entries.csv")
je["amt"] = je.debit - je.credit
results = []


def rec(account, label, gl_bal, sub_bal, note):
    results.append(dict(account=account, reconciliation=label, gl_balance=round(gl_bal, 2),
                        subledger_balance=round(sub_bal, 2), difference=round(gl_bal - sub_bal, 2), explanation=note))


# ---------------------------------------------------------------- cash
bank = D("bank_statement.csv")
bank_ye = D("bank_statement_month_end_balances.csv").set_index("statement_month").ending_balance[P]
cash = je[(je.account == "1000") & (je.je_id != "JE-OB-20241231")]
gl_refs = cash.groupby("reference").amt.sum()
bank_jan = bank[bank.posted_date > YE].groupby("reference").amount.sum()
timing = round(gl_refs.reindex(bank_jan.index).fillna(0).sum(), 2)
rec("1000", "Operating cash: GL vs bank + timing items", gl["1000"], bank_ye + timing,
    "O1 bank fee, O39 WA payroll tax not in GL; O2 duplicate payment in GL; O3 timing")
bd = D("bank_statement_customer_deposits.csv")
rec("1010", "Deposit account: GL vs deposit bank statement", gl["1010"], bd[bd.posted_date <= YE].amount.sum(), "Should tie")

# ---------------------------------------------------------------- AR, unbilled, deposits
inv = D("ar_invoices.csv")
inv = inv[inv.invoice_date <= YE]
rc = D("ar_receipts.csv")
rc = rc[rc.receipt_date <= YE]
rec("1100", "AR: GL vs invoice/receipt subledger", gl["1100"], inv.amount.sum() - rc.amount.sum(),
    "O4 credit memo not in GL (+), O18 loan payment misposted (-), O64 deposit applied twice (-)")
ub = D("unbilled_schedule.csv")
rec("1200", "Unbilled: GL vs unbilled schedule", gl["1200"],
    ub[(ub.usage_month <= P) & (ub.billed_date.isna() | (ub.billed_date > YE))].usage_amount.sum(), "O8 duplicate accrual")
dep = D("customer_deposits.csv")
rec("2250", "Customer deposits: GL vs deposit register (unapplied)", -gl["2250"],
    dep[dep.status == "Unapplied"].amount.sum(), "O64 deposit applied twice (GL liability lower)")

# ---------------------------------------------------------------- inventory, prepaids, prepayments
mv = D("inventory_movements.csv")
rec("1300", "Inventory: GL vs perpetual subledger", gl["1300"], mv[mv.date <= YE].extended_cost.sum(), "O10 receipt not invoiced")
pp = D("prepaid_schedule.csv")
pp_bal = pp[pp.term_start <= YE].groupby(["item", "bill_id"]).total_cost.first().sum() - pp[pp.period <= P].scheduled_amortization.sum()
rec("1400", "Prepaids: GL vs prepaid schedule", gl["1400"], pp_bal,
    "O11 + O12 residuals, O43 CoreWeave burst never expensed (+); CoreWeave reserved capacity sitting in 1450 (-)")
gcp = D("gcp_commitment_statement.csv")
vdep = D("vendor_deposits.csv")
dd = D("vendor_drawdown_reports.csv")
sky = D("vendor_statements_skydial.csv")
sub1450 = (gcp.remaining_commitment.iloc[-1] + vdep[vdep.vendor == "Baseten"].amount.sum()
           + dd.ending_commit.iloc[-1] + sky.ending_balance.iloc[-1])
rec("1450", "Prepayments: GL vs GCP stmt + deposits + Datadog drawdown + SkyDial stmt", gl["1450"], sub1450,
    "O13, O14, O42 CoreWeave (+240K), O44 Datadog straight-line vs usage, O45 SkyDial missing Sep usage")

# ---------------------------------------------------------------- investments, loan, fixed assets, lease
st = D("investment_statements.csv")
st = st[st.statement_date == YE]
rec("1500", "ST investments: GL vs broker amortized cost", gl["1500"], st[st.holding_id.str.startswith("TB")].amortized_cost.sum(), "O15")
rec("1800", "LT investments: GL vs statements (cost)", gl["1800"], st[~st.holding_id.str.startswith("TB")].original_cost.sum(), "Ties; see O16/O17")
ln = D("loan_amortization_schedule.csv")
rec("1600", "Loan receivable: GL vs amortization schedule", gl["1600"], ln[ln.due_date <= YE].ending_principal.iloc[-1], "O18")
fa = D("fixed_asset_register.csv")
live = fa[fa.disposal_date.isna() | (fa.disposal_date > YE)]
rec("1700+1710", "FA cost: GL vs register (excl. disposals)", gl["1700"] + gl["1710"], live.cost.sum(),
    "O20 disposed server; O19/O40/O41 sit inside both (policy / refund / credit-line issues)")
ls = D("lease_schedule.csv").set_index("month")
rec("1850", "ROU asset: GL vs lease schedule", gl["1850"], ls.loc[P, "rou_asset_end"], "Should tie")
rec("2400", "Lease liability - current: GL vs schedule", -gl["2400"], ls.loc[P, "current_liability_end"], "O60 (split not updated)")
rec("2700", "Lease liability - noncurrent: GL vs schedule", -gl["2700"], ls.loc[P, "noncurrent_liability_end"], "O60")

# ---------------------------------------------------------------- liabilities
ap = D("ap_bills.csv")
ap_open = ap[(ap.gl_posting_date <= YE) & (ap.paid_date.isna() | (ap.paid_date > YE))].amount.sum()
rec("2000", "AP: GL vs open bills (GL date <= YE)", -gl["2000"], ap_open, "O2 AWS debit balance (GL lower)")
rs_ = D("ramp_statements.csv").set_index("statement_month")
rec("2010", "Ramp card payable: GL vs Oct Ramp statement (unpaid)", -gl["2010"], rs_.loc[P, "statement_balance"],
    "O40 refund not synced (GL higher)")
rec("2100", "Accrued legal: GL vs law firm estimate", -gl["2100"],
    D("legal_fee_estimates.csv").query("service_month == @P").estimated_fees.sum(), "O23")
pr = D("payroll_register.csv")
acc = 0
for _, p in pr.iterrows():
    if p.pay_date > YE and p.period_start <= YE:
        acc += p.total_cost / 14 * ((min(pd.Timestamp(p.period_end), pd.Timestamp(YE)) - pd.Timestamp(p.period_start)).days + 1)
rec("2110", "Accrued wages: GL vs payroll register calc", -gl["2110"], acc, "Ties at period-end; O24 (missed Jan-2026 accrual) reversed itself")
rec("2115", "Accrued benefits: GL vs zero (benefits accrued via payroll should equal provider bills)", -gl["2115"], 0.0,
    "O56 Cigna overbilling terminated employees (debit balance)")
rec("2120", "Accrued consulting: GL vs Oct timesheets", -gl["2120"],
    D("consulting_timesheets.csv").query("service_month == @P").amount.sum(), "O25 + O34")
cu = D("compute_usage.csv")
dec = cu[cu.usage_month == P]
rec("2130", "Accrued compute: GL vs Oct usage (+GCP overage)", -gl["2130"],
    dec[dec.vendor != "Google Cloud"].usage_cost.sum() + gcp[gcp.usage_month == P].overage_billed.sum(),
    "O26 under-accrual, O27 stale accrual + estimate variance")
rs = D("revenue_schedule.csv")
il = D("ar_invoice_lines.csv").merge(D("ar_invoices.csv")[["invoice_id", "invoice_date", "doc_type"]], on="invoice_id")
il = il[(il.invoice_date <= YE) & il.doc_type.isin(["CONTRACT", "HARDWARE"]) & (il.element != "Sales Tax")]
net_c = il.groupby("contract_id").amount.sum().subtract(rs[rs.period <= P].groupby("contract_id").amount.sum(), fill_value=0)
rec("2200", "Deferred revenue: GL vs contract waterfall", -gl["2200"], net_c[net_c > 0].sum(), "O28 + O36 + O37 (GL lower)")
rec("1250", "Contract assets: GL vs contract waterfall", gl["1250"], -net_c[net_c < 0].sum(), "Should tie")
tr = D("sales_tax_returns.csv")
rec("2350", "Sales tax payable: GL vs tax collected for unfiled periods", -gl["2350"],
    tr[tr.status != "Filed"].tax_collected_per_billing.sum(), "O62 under-remitted CA Q2-2026 (GL higher)")
tx = D("tax_provision_workpaper.csv")
rec("2300", "Income tax payable: GL vs provision - payments", -gl["2300"],
    tx.current_tax_expense.sum() - D("tax_payments.csv").amount.sum(), "O29")
rec("2600", "Deferred tax: GL vs workpaper cumulative", -gl["2600"], tx.deferred_tax_expense.sum(), "O30")

# ---------------------------------------------------------------- P&L
fy = rs[rs.period.str.startswith(FY) & (rs.period <= P)].groupby("revenue_account").amount.sum()
for acct, label, note in [("4000", "SaaS subscription", "O28"), ("4020", "Hardware", "O37"),
                          ("4030", "Implementation", "O36"), ("4040", "Support", "Should tie")]:
    rec(acct, f"{label} revenue FY26 YTD: GL vs revenue schedule", -gl[acct], fy.get(acct, 0), note)
rec("4010", "Usage revenue FY26 YTD: GL vs commit schedule + overage", -gl["4010"],
    fy.get("4010", 0) + ub[ub.usage_month.str.startswith(FY) & (ub.usage_month <= P)].usage_amount.sum(), "O8")
sbc = D("equity_sbc_expense.csv")
rec("6070", "Stock comp FY26 YTD: GL vs Carta ASC 718 report", gl["6070"], sbc[sbc.month.str.startswith(FY) & (sbc.month <= P)].expense.sum(),
    "O38 forfeiture not recorded (+), O57 RSU cost-table error (-)")
# partner fees recomputed independently from the agreements, rate schedule, include list, revenue schedule and cash
ag = D("partner_agreements.csv").set_index("partner_id")
att = D("customer_partner_attribution.csv").set_index("customer_id")
rsch = D("partner_rate_schedule.csv").set_index(["partner_id", "quarter"]).contract_rate
incl = set(D("partner_include_list.csv").customer_id)
rcp = D("ar_receipts.csv")
rcp["period"] = rcp.receipt_date.astype(str).str[:7]
cashm = rcp.groupby(["customer_id", "period"]).amount.sum()
rv = D("revenue_schedule.csv")
rv = rv[rv.element.isin(["Subscription", "Amended Subscription", "Pilot Subscription"]) & (rv.period <= P)]
rv = rv.join(att[["partner_id", "ehr_system", "acquisition_channel", "first_contract_start"]], on="customer_id")
rv = rv[rv.partner_id.notna() & (rv.partner_id != "")]
rv["quarter"] = rv.period.str[:4] + "-Q" + ((rv.period.str[5:7].astype(int) - 1) // 3 + 1).astype(str)
def elig(r):
    if ag.loc[r.partner_id, "agreement_status"] != "Executed":
        return False
    if r.partner_id == "PTR-01":
        return r.ehr_system == "Meridian EHR" and str(r.first_contract_start) < "2024-07-01"
    if r.partner_id == "PTR-02":
        return r.ehr_system == "Meridian EHR" and (r.acquisition_channel != "Pilot - converted"
                                                   or r.element == "Pilot Subscription")
    if r.partner_id == "PTR-03":
        return r.customer_id in incl
    if r.partner_id == "PTR-04":
        return r.ehr_system == "Summit Health Records"
    return False
rv = rv[rv.apply(elig, axis=1)]
fees = []
for r in rv[rv.partner_id != "PTR-02"].itertuples():
    fees.append((r.period, r.partner_id, r.amount * rsch.get((r.partner_id, r.quarter), 0.0)))
periods = [f"{y}-{m:02d}" for y in (2024, 2025, 2026) for m in range(1, 13) if f"{y}-{m:02d}" <= P]
for cid, g in rv[rv.partner_id == "PTR-02"].groupby("customer_id"):
    cr = cc = cb = 0.0
    for p in periods:
        cr += g[g.period == p].amount.sum()
        cc += cashm.get((cid, p), 0.0)
        earned = min(cr, cc)
        fees.append((p, "PTR-02", 0.03 * (earned - cb)))
        cb = earned
fees = pd.DataFrame(fees, columns=["period", "partner_id", "fee"])
rec("5090", "Partner fees FY26 YTD: GL vs fees recomputed per agreements", gl["5090"],
    fees[fees.period.str.startswith(FY)].fee.sum(), "O58 O59 O65 O66 O67 O68 O71 (+), O69 O70 (-)")
rec("2150", "Accrued partner fees 10/31/26: GL vs Oct-26 fees per agreements (Q3 already billed)", -gl["2150"],
    fees[fees.period == P].fee.sum(), "Oct share of the partner-fee items")

out = pd.DataFrame(results)
pd.set_option("display.width", 230, "display.max_colwidth", 80)
print(out.to_string(index=False))
