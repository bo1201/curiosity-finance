#!/usr/bin/env python3
"""
Build the "finance data room" package (multi-tab .xlsx workbooks + sample contract order forms as HTML)
from ./data, for upload to Google Drive. Everything is derived from the same generated dataset, so it ties to the GL.

Usage:  python generate/build_drive_package.py      (writes ./drive_package)
"""
import html
import os

import pandas as pd
from openpyxl import Workbook
from openpyxl.comments import Comment
from openpyxl.styles import Alignment, Font, PatternFill
from openpyxl.utils import get_column_letter

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
import sys
sys.path.insert(0, os.path.join(ROOT, "load"))
from paths import csv  # noqa: E402
OUT = os.path.join(ROOT, "drive_package")
os.makedirs(OUT, exist_ok=True)
SOURCE = "Source: Curiosity AI practice dataset (generate/generate_data.py, seed 7), Jan-2025 to Oct-2026 (current close: Oct-2026). Fictional data."


def D(name):
    return pd.read_csv(csv(name), dtype={"account": str, "department_id": str, "gl_account": str,
                                                         "revenue_account": str})


HEAD_FILL = PatternFill("solid", fgColor="1F3864")
HEAD_FONT = Font(bold=True, color="FFFFFF")
MONEY_HINTS = ("amount", "salary", "cost", "wages", "taxes", "benefits", "expense", "value", "price", "arr",
               "spend", "fee", "balance", "consideration", "revenue", "cash", "fmv", "minimum", "midpoint", "band_")


def write_book(path, tabs):
    wb = Workbook()
    wb.remove(wb.active)
    for title, df in tabs:
        ws = wb.create_sheet(title[:31])
        df = df.copy()
        ws.append(list(df.columns))
        for row in df.itertuples(index=False):
            ws.append([None if (isinstance(v, float) and pd.isna(v)) else v for v in row])
        for c in ws[1]:
            c.fill, c.font = HEAD_FILL, HEAD_FONT
            c.alignment = Alignment(wrap_text=True, vertical="center")
        ws.freeze_panes = "A2"
        ws["A1"].comment = Comment(f"{SOURCE} {len(df):,} rows.", "Claude")
        for j, col in enumerate(df.columns, 1):
            letter = get_column_letter(j)
            sample = df[col].astype(str).head(200)
            width = min(max([len(str(col))] + [len(str(x)) for x in sample]) + 2, 60)
            ws.column_dimensions[letter].width = max(width, 10)
            lc = str(col).lower()
            if pd.api.types.is_float_dtype(df[col]) and any(h in lc for h in MONEY_HINTS):
                fmt = "#,##0.00"
            elif pd.api.types.is_float_dtype(df[col]) and ("pct" in lc or "rate" in lc or "volatility" in lc or "share" in lc):
                fmt = "0.00%" if df[col].abs().max() <= 1 else "#,##0.0000"
            elif pd.api.types.is_integer_dtype(df[col]) and ("shares" in lc or "qty" in lc or "quantity" in lc or "units" in lc):
                fmt = "#,##0"
            else:
                fmt = None
            if fmt:
                for cell in ws.iter_rows(min_row=2, min_col=j, max_col=j):
                    cell[0].number_format = fmt
    wb.save(path)


# ----------------------------------------------------------------------------- shared data
emp = D("employees.csv")
dept = D("departments.csv")
coa = D("chart_of_accounts.csv")
je = D("journal_entries.csv")
je["amt"] = je.debit - je.credit
fy = je[je.period.between("2026-01", "2026-10")]
pay_emp = D("payroll_register_by_employee.csv")
pay25 = pay_emp[pay_emp.pay_date.between("2026-01-01", "2026-10-31")]
sbc = D("equity_sbc_expense.csv")
sbc25 = sbc[sbc.month.between("2026-01", "2026-10")]

# ----------------------------------------------------------------------------- 01 Departments
hc = emp[emp.termination_date.isna()].groupby("department_id").size()
pay_by_dept = pay25.groupby("department_id").total_cost.sum()
sbc_by_dept = sbc25.groupby("department_id").expense.sum()
opex_by_dept = fy[fy.account.str[0].isin(["5", "6"]) & fy.department_id.notna()].groupby("department_id").amt.sum()
dl = dept.rename(columns={"department_name": "department"}).copy()
dl["cogs_payroll_allocation_pct"] = dl.department_id.map({"230": 0.5, "110": 0.25, "360": 0.6}).fillna(0.0)
dl["headcount_2026_10_31"] = dl.department_id.map(hc).fillna(0).astype(int)
dl["fy26_ytd_payroll_cost"] = dl.department_id.map(pay_by_dept).fillna(0).round(2)
dl["fy26_ytd_stock_comp"] = dl.department_id.map(sbc_by_dept).fillna(0).round(2)
dl["fy26_ytd_total_cost_in_gl"] = dl.department_id.map(opex_by_dept).fillna(0).round(2)
dl["department_lead"] = dl.department_id.map(
    emp.sort_values("hire_date").groupby("department_id").employee_name.first())

em = emp[["employee_id", "employee_name", "title", "level", "department_id", "department", "department_category",
          "manager_id", "location", "hire_date", "termination_date", "cogs_allocation_pct"]].copy()
em["manager_name"] = em.manager_id.map(emp.set_index("employee_id").employee_name)
em["status_2026_10_31"] = em.termination_date.map(lambda x: "Active" if pd.isna(x) else "Terminated")

FS_LINE = {"Revenue": "Revenue", "Other Income": "Other income", "Cost of Revenue": "Cost of revenue",
           "Operating Expense": "Operating expense (by department: R&D / S&M / G&A)", "Income Tax": "Income tax"}
DEFAULT_DEPT = {"5000": "Split by consuming dept (131-134, 110, 120)", "5010": "131-134 product lines",
                "5020": "131, 133, 134, 230", "5030": "110, 120, 134", "5040": "110, 134, 340", "5050": "360",
                "5060": "From payroll (230, 110, 360)", "5070": "360", "6000": "From payroll (employee's dept)",
                "6010": "From payroll (employee's dept)", "6020": "From payroll (employee's dept)",
                "6070": "From Carta (employee's dept)", "6100": "320", "6200": "315 (or per bill)",
                "6300": "Per vendor (Salesforce 210, Slack 340, NetSuite 315, Datadog 110)", "6400": "310",
                "6500": "335", "6600": "340", "6700": "220", "6750": "Per bill (210, 230, 350, 220, 335)",
                "6760": "330 (or per bill)", "6770": "335 / 340", "6780": "335", "6800": "310", "6850": "315"}
cm = coa.copy()
cm["financial_statement_line"] = cm.account_type.map(FS_LINE).fillna("Balance sheet")
cm["department_required"] = cm.account.map(lambda a: "Yes" if a[0] in "56" and a not in ("6900", "6910") else "No")
cm["default_department_rule"] = cm.account.map(DEFAULT_DEPT).fillna("")
cm["fy26_ytd_activity"] = cm.account.map(fy.groupby("account").amt.sum()).fillna(0).round(2)

pl = fy[fy.department_id.notna() & fy.account.str[0].isin(["5", "6"])]
dxa = pl.pivot_table(index=["account", "account_name"], columns="department", values="amt", aggfunc="sum", fill_value=0).round(2)
dxa["Total"] = dxa.sum(axis=1).round(2)
dxa = dxa.reset_index()

write_book(os.path.join(OUT, "01 Department Master.xlsx"), [
    ("Department List", dl), ("Employee Mapping", em), ("COA Mapping", cm), ("Dept x Account FY26 YTD", dxa)])

# ----------------------------------------------------------------------------- 02 Employees & payroll
cost = pay25.groupby(["employee_id"]).agg(gross_wages=("gross_wages", "sum"), employer_taxes=("employer_taxes", "sum"),
                                         benefits=("benefits", "sum")).round(2)
cost["stock_comp"] = sbc25.groupby("employee_id").expense.sum().round(2)
cost = cost.fillna(0)
cost["fully_loaded_cost"] = cost.sum(axis=1).round(2)
ec = emp[["employee_id", "employee_name", "title", "department", "department_category", "annual_salary_2026"]].merge(
    cost.reset_index(), on="employee_id", how="right")
pay_emp["month"] = pay_emp.pay_date.str[:7]
mdc = pay_emp[pay_emp.month.between("2026-01", "2026-10")].pivot_table(
    index="department", columns="month", values="total_cost", aggfunc="sum", fill_value=0).round(2)
mdc["FY2026 YTD"] = mdc.sum(axis=1).round(2)
pr = D("payroll_register.csv")
write_book(os.path.join(OUT, "02 Employee Roster & Payroll.xlsx"), [
    ("Employees", emp), ("Salary Bands (rate table)", D("salary_bands.csv")),
    ("Tax & Benefit Rates", D("payroll_tax_benefit_rates.csv")), ("Employee Cost FY26 YTD", ec),
    ("Monthly Cost by Dept FY26 YTD", mdc.reset_index()),
    ("Payroll Register by Dept", pr[pr.pay_date.between("2025-01-01", "2026-11-30")]),
    ("Benefit Provider Invoices", D("benefit_provider_invoices.csv")), ("Benefit Census", D("benefit_census.csv")),
    ("WA Payroll Tax Filings", D("wa_payroll_tax_filings.csv"))])

# ----------------------------------------------------------------------------- 03 Equity (Carta)
st = D("equity_stakeholders.csv")
gr = D("equity_option_grants.csv")
ex = D("equity_exercises.csv")
cap = [dict(holder=r.stakeholder_name, holder_type=r.stakeholder_type, share_class=r.share_class, shares=int(r.shares))
       for r in st.itertuples()]
for r in ex.itertuples():
    cap.append(dict(holder=r.employee_name, holder_type="Employee (exercised)", share_class="Common", shares=int(r.shares_exercised)))
cap.append(dict(holder="Options outstanding (employees)", holder_type="Option pool", share_class="Options",
                shares=int(gr.outstanding_options_at_period_end.sum())))
cap.append(dict(holder="Available for future grant", holder_type="Option pool", share_class="Options",
                shares=int(4_000_000 - gr.shares_granted.sum() + gr.cancelled_shares.sum())))
cap = pd.DataFrame(cap)
cap["fully_diluted_pct"] = (cap.shares / cap.shares.sum()).round(6)
sbc_emp = sbc.pivot_table(index=["employee_id", "employee_name", "department"], columns="month", values="expense",
                          aggfunc="sum", fill_value=0).round(2)
sbc_emp["Total"] = sbc_emp.sum(axis=1).round(2)
sbc_dept = sbc.pivot_table(index="department", columns="month", values="expense", aggfunc="sum", fill_value=0).round(2)
sbc_dept["Total"] = sbc_dept.sum(axis=1).round(2)
write_book(os.path.join(OUT, "03 Carta Export - Cap Table & Stock Comp.xlsx"), [
    ("Cap Table 10-31-2026", cap), ("Share Classes", D("equity_share_classes.csv")), ("Stakeholders", st),
    ("Option Grants", gr), ("Vesting Schedule", D("equity_vesting_schedule.csv")),
    ("409A Valuations (rate table)", D("equity_409a_valuations.csv")),
    ("Black-Scholes Inputs", D("equity_black_scholes_assumptions.csv")),
    ("SBC by Employee", sbc_emp.reset_index()), ("SBC by Department", sbc_dept.reset_index()),
    ("SBC Detail (ASC 718)", sbc), ("SBC Cost Table (used for GL)", D("equity_sbc_cost_table.csv")), ("Exercises", ex)])

# ----------------------------------------------------------------------------- 04 Customers
cu = D("customers.csv")
ct = D("contracts.csv")
arr = D("arr_movements.csv")
arr25 = arr[arr.month <= "2026-10"].groupby("customer_id").arr_change.sum().round(2)
last = ct.sort_values(["customer_id", "start_date"]).groupby("customer_id").last()
cu["current_plan_id"] = cu.customer_id.map(last.current_plan_id)
cu["contracts"] = cu.customer_id.map(ct.groupby("customer_id").size())
cu["arr_2026_10_31"] = cu.customer_id.map(arr25).fillna(0).round(2)
cu["status_2026_10_31"] = cu.customer_id.map(
    lambda c: "Churned" if ((arr.customer_id == c) & (arr.movement == "Churn")).any() else "Active")
inv = D("ar_invoices.csv")
rc = D("ar_receipts.csv")
openar = inv[inv.invoice_date <= "2026-10-31"].groupby("customer_id").amount.sum().sub(
    rc[rc.receipt_date <= "2026-10-31"].groupby("customer_id").amount.sum(), fill_value=0).round(2)
cu["ar_balance_2026_10_31"] = cu.customer_id.map(openar).fillna(0).round(2)
seg = cu.groupby("segment").agg(customers=("customer_id", "count"), arr=("arr_2026_10_31", "sum"),
                                ar_balance=("ar_balance_2026_10_31", "sum")).round(2).reset_index()
write_book(os.path.join(OUT, "04 Customer Master.xlsx"), [("Customers", cu), ("Segment Summary", seg),
                                                          ("Customer Deposits", D("customer_deposits.csv")),
                                                          ("Research Grants", D("research_grants.csv"))])

# ----------------------------------------------------------------------------- 05 Contracts
cl = D("contract_lines.csv")
write_book(os.path.join(OUT, "05 Contract Register.xlsx"), [
    ("Contracts", ct), ("Amendments", D("contract_amendments.csv")), ("Contract Lines", cl),
    ("Contract Templates", D("contract_templates.csv")), ("Price Book", D("price_book.csv")),
    ("Products", D("products.csv"))])

# ----------------------------------------------------------------------------- 06 Vendors
ve = D("vendors.csv")
ap = D("ap_bills.csv")
ap25 = ap[ap.gl_posting_date.between("2026-01-01", "2026-10-31")]
ve["fy26_ytd_spend"] = ve.vendor_name.map(ap25.groupby("vendor").amount.sum()).fillna(0).round(2)
ve["fy26_ytd_bills"] = ve.vendor_name.map(ap25.groupby("vendor").size()).fillna(0).astype(int)
ve["default_gl_account"] = ve.vendor_name.map(ap.groupby("vendor").gl_account.agg(lambda x: x.mode().iat[0] if len(x.mode()) else None))
vd = je[je.party.notna() & je.department.notna()].groupby("party").department.agg(lambda x: x.mode().iat[0])
ve["default_department"] = ve.vendor_name.map(vd)
cat = ve.groupby("category").agg(vendors=("vendor_id", "count"), fy26_ytd_spend=("fy26_ytd_spend", "sum")).round(2).reset_index()
key_terms = pd.DataFrame([
    dict(vendor="CoreWeave", service="Reserved GPU capacity + on-demand burst", billing="Reserved: annual in advance; burst: per invoice", terms="Net 30", accounting="Reserved capacity = prepaid 1400 amortized to COGS 5005; burst expensed in service period"),
    dict(vendor="Datadog", service="Observability (usage commitment)", billing="Annual commitment drawn down by usage", terms="Net 30", accounting="Prepayment 1450, expense per vendor drawdown report"),
    dict(vendor="SkyDial Communications", service="Telephony credits (contact-center product)", billing="Quarterly top-ups", terms="Net 30", accounting="Prepayment 1450, usage per monthly statement to COGS 5007"),
    dict(vendor="Anthropic", service="Claude API (tokens)", billing="Monthly in arrears", terms="Net 30", accounting="Accrue usage at month-end (auto-reverse); COGS 5010"),
    dict(vendor="OpenAI", service="OpenAI API (tokens)", billing="Monthly in arrears", terms="Net 30", accounting="Accrue usage at month-end (auto-reverse); COGS 5020"),
    dict(vendor="Google Cloud", service="Vertex AI / Compute Engine", billing="2026 committed-use prepayment, then overage monthly", terms="Net 10 (commit) / Net 30", accounting="Prepayment 1450 drawn down monthly; overage accrued; COGS 5030"),
    dict(vendor="Amazon Web Services", service="EC2 / S3 / RDS", billing="Monthly in arrears", terms="Net 30", accounting="Accrue usage; COGS 5040"),
    dict(vendor="Baseten", service="Dedicated GPU inference", billing="Monthly in arrears; $75K refundable capacity deposit (Jan-2026)", terms="Net 30", accounting="Deposit 1450; usage COGS 5000"),
    dict(vendor="Shenzhen Audio Device Manufacturing", service="Hardware contract manufacturer", billing="Per purchase order", terms="Net 45", accounting="Inventory 1300 (GRNI at receipt)"),
    dict(vendor="Harbor & Pike Law Firm LLP", service="Outside counsel", billing="Monthly in arrears", terms="Net 30", accounting="Accrue firm estimate monthly; 6100"),
    dict(vendor="Mission Bay Office Leasing", service="HQ office lease", billing="Monthly on the 1st", terms="Net 5", accounting="Rent 6500"),
])
write_book(os.path.join(OUT, "06 Vendor Master.xlsx"), [
    ("Vendors", ve), ("Category Summary", cat), ("Key Supplier Terms", key_terms),
    ("Purchase Orders", D("purchase_orders.csv")), ("Ramp Funds", D("ramp_funds.csv")),
    ("Ramp Transactions", D("ramp_transactions.csv")), ("Ramp Statements", D("ramp_statements.csv")),
    ("Recurring Vendors", D("recurring_vendor_expectations.csv"))])
write_book(os.path.join(OUT, "07 Partner Revenue Share.xlsx"), [
    ("Partner Agreements", D("partner_agreements.csv")), ("Rate Schedule", D("partner_rate_schedule.csv")),
    ("Include List", D("partner_include_list.csv")), ("Customer Attribution", D("customer_partner_attribution.csv")),
    ("Fee Calculation", D("partner_fee_calculation.csv")), ("Summit Portal Submissions", D("partner_portal_submissions.csv"))])
write_book(os.path.join(OUT, "08 HQ Lease - ASC 842.xlsx"), [
    ("Lease Terms", D("lease_terms.csv")), ("Lease Schedule", D("lease_schedule.csv"))])
write_book(os.path.join(OUT, "09 Close Control Checks.xlsx"), [("Control Checks Catalog", D("control_checks_catalog.csv"))])

# ----------------------------------------------------------------------------- sample contract order forms (HTML -> Google Docs)
bs = D("billing_schedule.csv")
am = D("contract_amendments.csv")
pb = D("price_book.csv").set_index("plan_id")
tpl = D("contract_templates.csv").set_index("template_id")
DOCS = os.path.join(OUT, "sample_contracts")
import shutil
shutil.rmtree(DOCS, ignore_errors=True)   # rebuild the samples from scratch so no stale contracts remain
os.makedirs(DOCS, exist_ok=True)
CSS = ("body{font-family:Arial;font-size:10.5pt} h1{font-size:16pt;color:#1F3864} h2{font-size:12pt;color:#1F3864}"
       " table{border-collapse:collapse;width:100%} td,th{border:1px solid #999;padding:4px} th{background:#D9E1F2}")


def money(x):
    return f"-${-x:,.2f}" if x < 0 else f"${x:,.2f}"


def order_form(cid, title):
    c = ct[ct.contract_id == cid].iloc[0]
    t = tpl.loc[c.template_id]
    lines = cl[(cl.contract_id == cid) & (cl.version == 1)]
    bills = bs[bs.contract_id == cid]
    amds = am[am.contract_id == cid]
    if len(amds):
        bills = bills[bills.invoice_date < amds.effective_date.min()]
    plan = pb.loc[c.plan_id] if isinstance(c.plan_id, str) and c.plan_id in pb.index else None
    h = [f"<html><head><style>{CSS}</style></head><body>",
         f"<h1>{'PILOT AGREEMENT' if c.order_type.startswith('Pilot') else 'ORDER FORM'} — {html.escape(title)}</h1>",
         "<p><b>Practice document — fictional company and customer.</b></p>",
         f"<p><b>Provider:</b> Curiosity AI, Inc., San Francisco, CA<br><b>Customer:</b> {html.escape(c.customer_name)} "
         f"({c.customer_id})<br><b>Order ID:</b> {cid} &nbsp; <b>Order type:</b> {html.escape(c.order_type)}<br>"
         f"<b>Master agreement:</b> {c.master_agreement_id} (Curiosity AI Master Subscription Agreement)"
         + (f"<br><b>Parent order:</b> {c.parent_contract_id}" if isinstance(c.parent_contract_id, str) and c.parent_contract_id else "")
         + "</p>",
         "<h2>1. Term</h2>",
         f"<p>Order effective date: {c.start_date}. Subscription term: {int(c.term_months)} months, ending {c.end_date}. "
         + ("Auto-renews for successive 12-month terms unless either party gives 60 days' notice."
            if t.auto_renew and not c.order_type.startswith("Pilot") else "") + "</p>"]
    if plan is not None:
        h.append(f"<h2>2. Plan</h2><p><b>{html.escape(plan.plan_name)}</b> ({html.escape(str(plan.tier))}) — "
                 f"{html.escape(plan.pricing_model)}; list price {money(plan.list_price)} {html.escape(plan.pricing_unit)}"
                 + (f", annual minimum {money(plan.annual_minimum)}" if plan.annual_minimum else "") + ".</p>")
    h.append("<h2>3. Fees</h2><table><tr><th>#</th><th>Item</th><th>Product</th><th>Qty</th><th>List value</th>"
             "<th>Contract price</th></tr>")
    for r in lines.itertuples():
        h.append(f"<tr><td>{r.line_no}</td><td>{html.escape(r.element)}</td><td>{html.escape(r.product_name)}</td>"
                 f"<td>{r.quantity}</td><td>{money(r.ssp_list_value)}</td><td>{money(r.billed_value)}</td></tr>")
    h.append(f"<tr><td colspan=5><b>Total contract value</b></td><td><b>{money(c.total_contract_value)}</b></td></tr></table>")
    if t.subscription_discount_pct:
        h.append(f"<p>Subscription discount: {t.subscription_discount_pct:.0%} off list.</p>")
    h.append(f"<h2>4. Billing and payment</h2><p>Billing: {html.escape(c.billing_frequency)}. Payment terms: "
             f"{html.escape(c.payment_terms)} from invoice date. Late amounts accrue 1% per month.</p>")
    if len(bills):
        h.append("<table><tr><th>Invoice date</th><th>Item</th><th>Service period</th><th>Amount</th><th>Terms</th></tr>")
        for r in bills.itertuples():
            per = f"{r.service_start} to {r.service_end}" if isinstance(r.service_start, str) else "—"
            h.append(f"<tr><td>{r.invoice_date}</td><td>{html.escape(r.element)}</td><td>{per}</td><td>{money(r.amount)}</td>"
                     f"<td>{html.escape(r.terms)}</td></tr>")
        h.append("</table>")
    if len(amds):
        h.append(f"<p><i>Billing after {amds.effective_date.min()} is governed by amendment {amds.amendment_id.iat[0]}.</i></p>")
    extra = []
    if "go-live" in c.billing_frequency:
        extra.append("Implementation occurs in months 1–3. Subscription service and subscription billing begin at go-live (month 4).")
    if "ramped" in c.billing_frequency:
        extra.append("Ramped fees: contract year 1 at 50%, year 2 at 75%, year 3 onward at 100% of the subscription fee.")
    if "Committed Usage" in set(lines.element):
        extra.append(f"Customer commits to the annual minimum shown above. Usage is charged at the plan rate and drawn down "
                     f"against the commitment; usage above the commitment is invoiced monthly in arrears. Unused "
                     f"commitment does not roll over and expires at the end of each contract year.")
    if c.order_type.startswith("Pilot"):
        extra.append(f"Pilot (proof of concept) for a limited group of users. "
                     + ("No fee is charged for the pilot. " if c.total_contract_value == 0 else
                        "The pilot fee is invoiced at signing. ")
                     + "The pilot ends on the end date above unless the parties sign a subscription order form; "
                       "there is no obligation to purchase.")
    if "Pilot Credit" in set(lines.element):
        extra.append("Customer completed a paid pilot; the pilot fee shown as a credit is applied against the first invoice "
                     "under this order.")
    if "Hardware" in set(lines.element):
        extra.append("Hardware ships FOB shipping point; title and risk pass on shipment. 1-year limited warranty.")
    if "Implementation" in set(lines.element):
        extra.append("Implementation and onboarding services (EHR/CRM integration, configuration, training) delivered "
                     "over approximately 3 months" + (", billed 50% at signing and 50% at go-live." if t.implementation.startswith("Distinct")
                                                      else ", billed at signing."))
    if "Premium Support" in set(lines.element):
        extra.append(f"Premium support ({t.premium_support_pct:.0%} of subscription): 24x7, 1-hour P1 response.")
    if extra:
        h.append("<h2>5. Additional terms</h2><ul>" + "".join(f"<li>{x}</li>" for x in extra) + "</ul>")
    h.append("<h2>Signatures</h2><table><tr><td>Curiosity AI, Inc.<br><br>By: ____________________<br>Name: VP Sales</td>"
             f"<td>{html.escape(c.customer_name)}<br><br>By: ____________________<br>Name: Authorized signatory</td></tr></table>")
    h.append("</body></html>")
    return "\n".join(h)


def amendment_doc(aid):
    a = am[am.amendment_id == aid].iloc[0]
    c = ct[ct.contract_id == a.contract_id].iloc[0]
    newl = cl[(cl.contract_id == a.contract_id) & (cl.amendment_id == aid)]
    bills = bs[(bs.contract_id == a.contract_id) & (bs.invoice_date >= a.effective_date)]
    h = [f"<html><head><style>{CSS}</style></head><body>",
         f"<h1>AMENDMENT {aid} TO ORDER FORM {a.contract_id}</h1>",
         "<p><b>Practice document — fictional company and customer.</b></p>",
         f"<p>This amendment between Curiosity AI, Inc. and {html.escape(a.customer_name)} ({a.customer_id}) is effective "
         f"{a.effective_date} and modifies Order Form {a.contract_id} (effective {c.start_date}).</p>",
         "<h2>1. Changes</h2><table><tr><th>Term</th><th>Before</th><th>After</th></tr>",
         f"<tr><td>Plan</td><td>{a.old_plan}</td><td>{a.new_plan}</td></tr>",
         f"<tr><td>Billing frequency</td><td>{html.escape(a.old_billing_frequency)}</td><td>{html.escape(a.new_billing_frequency)}</td></tr>",
         f"<tr><td>Payment terms</td><td>{a.old_payment_terms}</td><td>{a.new_payment_terms}</td></tr>",
         f"<tr><td>End date</td><td>{a.old_end_date}</td><td>{a.new_end_date}</td></tr></table>",
         f"<p>Amendment type: <b>{html.escape(a.amendment_type)}</b>.</p>"]
    if len(newl):
        h.append("<h2>2. Fees for the remaining term</h2><table><tr><th>Item</th><th>Qty</th><th>Contract price</th></tr>")
        for r in newl.itertuples():
            h.append(f"<tr><td>{html.escape(r.element)}</td><td>{r.quantity}</td><td>{money(r.billed_value)}</td></tr>")
        h.append("</table><p>Invoices already issued under the original order remain payable. Unbilled amounts under the "
                 "original order for periods after the effective date are replaced by the fees above.</p>")
    if len(bills):
        h.append("<h2>3. Revised billing schedule</h2><table><tr><th>Invoice date</th><th>Item</th><th>Amount</th><th>Terms</th></tr>")
        for r in bills.itertuples():
            h.append(f"<tr><td>{r.invoice_date}</td><td>{html.escape(r.element)}</td><td>{money(r.amount)}</td><td>{r.terms}</td></tr>")
        h.append("</table>")
    h.append("<p>All other terms of the Order Form and Master Subscription Agreement remain unchanged.</p>")
    h.append("<h2>Signatures</h2><table><tr><td>Curiosity AI, Inc.<br><br>By: ____________________</td>"
             f"<td>{html.escape(a.customer_name)}<br><br>By: ____________________</td></tr></table></body></html>")
    return "\n".join(h)


def pick(mask, by="total_contract_value"):
    sub = ct[mask].sort_values(by)
    return sub.iloc[len(sub) // 2].contract_id     # a typical (median-size) deal


lines_by = cl.groupby("contract_id").element.agg(set)
picks = [
    ("New - Tier 1 per seat with hardware bundle", pick(ct.order_type.str.startswith("New") & (ct.tier == "Tier 1") &
                                                        ct.contract_id.map(lambda x: "Hardware" in lines_by.get(x, set())))),
    ("Direct - Enterprise Unlimited, billing at go-live", pick((ct.order_type == "New - Direct") & (ct.tier == "Tier 3") &
                                                            ct.billing_frequency.str.contains("go-live"))),
    ("New - Ramped 50-75-100 pricing", pick(ct.order_type.str.startswith("New") & ct.billing_frequency.str.contains("ramped"))),
    ("Direct - Usage-based committed minimum", pick((ct.order_type == "New - Direct") & (ct.tier == "Usage"))),
    ("Pilot - free", pick(ct.order_type.str.startswith("Pilot - free"), by="seats")),
    ("Pilot - paid", pick(ct.order_type.str.startswith("Pilot - paid"))),
    ("Pilot conversion - pilot fee credited", pick((ct.order_type == "New - Pilot conversion") &
                                                   ct.contract_id.map(lambda x: "Pilot Credit" in lines_by.get(x, set())))),
    ("Expansion - add seats, co-termed", pick(ct.order_type.str.startswith("Expansion"))),
    ("Renewal with change", pick(ct.order_type.str.startswith("Renewal -"))),
    ("Hardware-only order", pick(ct.plan_id.isna() & ct.order_type.str.startswith("New"))),
]
for title, cid in picks:
    name = f"{'Pilot Agreement' if title.startswith('Pilot -') else 'Order Form'} {cid} - {ct[ct.contract_id == cid].customer_name.iat[0]} ({title})"
    with open(os.path.join(DOCS, name + ".html"), "w") as f:
        f.write(order_form(cid, title))
up = am[am.amendment_type.str.startswith("Upgrade") & am.amendment_type.str.contains("payment terms")]
up = up if len(up) else am[am.amendment_type.str.startswith("Upgrade")]
for aid in [up.iloc[0].amendment_id, am[am.amendment_type.str.startswith("Blend")].iloc[0].amendment_id]:
    a = am[am.amendment_id == aid].iloc[0]
    with open(os.path.join(DOCS, f"Amendment {aid} - {a.customer_name} ({a.amendment_type}).html"), "w") as f:
        f.write(amendment_doc(aid))
    with open(os.path.join(DOCS, f"Order Form {a.contract_id} - {a.customer_name} (original, before amendment).html"), "w") as f:
        f.write(order_form(a.contract_id, "Original order (see amendment)"))
for f in sorted(os.listdir(OUT)) + sorted(os.listdir(DOCS)):
    print(f)

# ----------------------------------------------------------------------------- Read Me (generated so it always matches the data)
_tb = D("trial_balance_monthly.csv")
def _pl(period):
    t = _tb[(_tb.period == period) & (_tb.statement == "PL")].set_index("account").ending_balance
    return -t[t.index.str.startswith("40")].sum(), -t.sum()
_r25, _n25 = _pl("2025-12")
_r26, _n26 = _pl("2026-10")
_rs = D("revenue_schedule.csv")
_r = _rs[_rs.period.between("2026-01", "2026-10")]
_hw = _r[_r.element.isin(["Hardware", "Hardware Support"])].amount.sum() / _r.amount.sum()
_emp = D("employees.csv")
_act = (_emp.termination_date.isna() | (_emp.termination_date > "2026-10-31")).sum()
_cu = D("customers.csv")
_ch = _cu.acquisition_channel.value_counts()
_n_checks = len(D("control_checks_catalog.csv"))
_m = lambda v: f"${v / 1e6:,.1f}M" if v >= 0 else f"-${-v / 1e6:,.1f}M"
_esc = html.escape
_rows = [
    ("01 Departments", "Department Master", "Department List · Employee Mapping · COA Mapping · Dept x Account FY26 YTD"),
    ("02 Employees & Payroll", "Employee Roster & Payroll", "Employees · Salary Bands · Tax & Benefit Rates · Employee Cost FY26 YTD · Monthly Cost by Dept · Payroll Register by Dept · Benefit Provider Invoices · Benefit Census · WA Payroll Tax Filings"),
    ("03 Equity (Carta)", "Carta Export - Cap Table & Stock Comp", "Cap Table · Share Classes · Stakeholders · Option Grants (incl. RSUs) · Vesting · 409A · Black-Scholes · SBC by Employee / Department · SBC Detail · SBC Cost Table (used for GL) · Exercises"),
    ("04 Customers", "Customer Master", "Customers (segment, channel, plan, ARR, AR, tax status, EHR) · Segment Summary · Customer Deposits · Research Grants"),
    ("05 Contracts", "Contract Register + Sample Contracts", "Contracts (with new-logo / new-customer flags) · Amendments · Contract Lines · Templates · Price Book · Products"),
    ("06 Vendors", "Vendor Master", "Vendors · Category Summary · Key Supplier Terms · Purchase Orders · Ramp Funds · Ramp Transactions · Ramp Statements · Recurring Vendors"),
    ("07 Partners", "Partner Revenue Share", "Partner Agreements · Rate Schedule · Include List · Customer Attribution · Fee Calculation · Summit Portal Submissions"),
    ("08 Leases", "HQ Lease - ASC 842", "Lease Terms · Lease Schedule"),
    ("09 Close & Controls", "Close Control Checks", "Control Checks Catalog (by account, what it tests, sources, frequency)"),
]
readme = f"""<html><body style="font-family:Arial;font-size:10.5pt">
<h1>Curiosity AI – Finance Data Room (Oct-2026 close)</h1>
<p><b>Practice data.</b> Curiosity AI, Inc. is a fictional AI documentation company (3 SaaS products + 2 hardware products). Every file here is generated from one dataset, so the numbers tie to the general ledger, trial balance, and subledgers in the companion practice package (curiosity-ai-accounting-demo.zip).</p>
<p><b>Periods:</b> books run Jan-2024 to Oct-2026. FY2025 is the prior closed year; FY2026 is open and Oct-2026 is the month being closed and reconciled.</p>
<p><b>At a glance:</b> FY2025 revenue {_m(_r25)}, net income {_m(_n25)}. FY2026 YTD (Jan–Oct) revenue {_m(_r26)} (~{1 - _hw:.0%} software &amp; services, ~{_hw:.0%} hardware), net income {_m(_n26)}. {_act} active employees at 10/31/2026 in {len(D("departments.csv"))} departments; {len(_cu)} customers; 500 vendors; {len(D("contracts.csv"))} contracts, pilots and orders; {len(D("contract_amendments.csv"))} amendments; {len(D("equity_option_grants.csv"))} equity grants (options and RSUs). Funded by a $25M Series A (Jan-2024) and an $80M Series B (Jun-2024).</p>
<p><b>How customers arrive:</b> {_ch.get("Direct", 0)} direct; {_ch.get("Pilot - converted", 0)} converted from a pilot; {_ch.get("Pilot - not converted", 0)} pilots not converted; {_ch.get("Pilot - in progress at year-end", 0)} pilots still running at 10/31/2026; {_ch.get("Direct (hardware)", 0)} hardware-only buyers.</p>
<p><b>Built for account reconciliation practice:</b> the Oct-2026 books contain real-world close problems in every area (aged and negative AR, research-grant credits, stale deposits, prepayments vs prepaids, vendor statement gaps, Ramp refunds, funds that should be POs, overbilled POs, missing bills, benefit overbilling, partner-fee eligibility, lease classification, sales tax, stock comp). The {_n_checks} control checks in 09 Close Control Checks each surface one or more of them.</p>
<h2>Folder map</h2>
<table border="1" cellpadding="4" style="border-collapse:collapse">
<tr><th>Folder</th><th>File</th><th>Tabs</th></tr>
{"".join(f"<tr><td>{_esc(a)}</td><td>{_esc(b)}</td><td>{_esc(c)}</td></tr>" for a, b, c in _rows)}
</table>
<p>Sample contracts (05 Contracts / Sample Contracts): free and paid pilots, a pilot conversion with the fee credited, direct Enterprise Unlimited billed from go-live, direct usage commitment, per-seat with hardware, ramped pricing, a co-termed expansion, a renewal with a change, a hardware-only order, and contracts shown as the original order plus an amendment.</p>
</body></html>"""
open(os.path.join(OUT, "Read Me.html"), "w").write(readme)
print("Read Me written")
