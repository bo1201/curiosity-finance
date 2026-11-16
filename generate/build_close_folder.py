#!/usr/bin/env python3
"""Build the month-end close folder for Google Drive: one workbook per account group, each with a reconciliation
template per balance sheet account (GL balance filled in from the trial balance, everything else for you to do)
and the support extracts you need for that group. Plus a close checklist.

Output: drive_package/close_<period>/  (upload to Drive: Finance Data Room / 11 Month-End Close / <period> Close)

  python generate/build_close_folder.py                 # Oct-2026 close
  python generate/build_close_folder.py --close 2026-09-30
"""
import argparse
import os
import sys
from datetime import date, timedelta

import pandas as pd
from openpyxl import Workbook
from openpyxl.styles import Alignment, Border, Font, PatternFill, Side
from openpyxl.utils import get_column_letter

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(ROOT, "load"))
from paths import csv  # noqa: E402

ap = argparse.ArgumentParser()
ap.add_argument("--close", default="2026-10-31")
CLOSE = ap.parse_args().close
P = CLOSE[:7]
FY = CLOSE[:4]
OUT = os.path.join(ROOT, "drive_package", f"close_{P}")
os.makedirs(OUT, exist_ok=True)


def D(name):
    return pd.read_csv(csv(name), dtype={"account": str, "gl_account": str, "revenue_account": str, "department_id": str})


tb = D("trial_balance_monthly")
tb = tb[(tb.period == P) & (tb.statement == "BS")].set_index("account")

# --------------------------------------------------------------------------------------------- support extracts
inv, rcp = D("ar_invoices"), D("ar_receipts")
paid = rcp[rcp.receipt_date <= CLOSE].groupby("invoice_id").amount.sum()
open_ar = inv[inv.invoice_date <= CLOSE].copy()
open_ar["paid_to_date"] = open_ar.invoice_id.map(paid).fillna(0).round(2)
open_ar["open_amount"] = (open_ar.amount - open_ar.paid_to_date).round(2)
open_ar = open_ar[open_ar.open_amount.abs() > 0.005]
open_ar["days_past_due"] = (pd.Timestamp(CLOSE) - pd.to_datetime(open_ar.due_date)).dt.days
open_ar = open_ar[["customer_id", "customer_name", "invoice_id", "doc_type", "invoice_date", "due_date", "amount",
                   "paid_to_date", "open_amount", "days_past_due"]].sort_values(["customer_name", "invoice_date"])

bills, pays = D("ap_bills"), None
open_ap = bills[(bills.gl_posting_date <= CLOSE) & (bills.paid_date.isna() | (bills.paid_date > CLOSE))]

nxt = (date.fromisoformat(CLOSE) + timedelta(days=1)).isoformat()
in_month = lambda df, col: df[df[col].astype(str).str[:7] == P]

GROUPS = [
    ("01 Cash", ["1000", "1010"], {
        "1000": "Bank statement ending balance (Bank Statement tab)",
        "1010": "Customer deposit account bank statement"},
     [("Bank Statement", lambda: in_month(D("bank_statement"), "posted_date")),
      ("Bank Stmt - After Close", lambda: D("bank_statement").query("posted_date > @CLOSE")),
      ("Month-End Balances", lambda: D("bank_statement_month_end_balances")),
      ("Deposit Acct Statement", lambda: D("bank_statement_customer_deposits"))]),
    ("02 AR, Revenue & Deposits", ["1100", "1200", "1250", "2200", "2250"], {
        "1100": "AR aging - open invoices (Open AR tab)",
        "1200": "Unbilled usage schedule",
        "1250": "Contract asset / deferred revenue waterfall by contract",
        "2200": "Billings less revenue recognized by contract (revenue schedule)",
        "2250": "Customer deposit register"},
     [("Open AR", lambda: open_ar),
      ("Unbilled Schedule", lambda: D("unbilled_schedule").query("usage_month <= @P")),
      ("Customer Deposits", lambda: D("customer_deposits")),
      ("Research Grants", lambda: D("research_grants"))]),
    ("03 Inventory", ["1300"], {"1300": "Physical count x unit cost (Inventory Count tab)"},
     [("Inventory Count", lambda: D("inventory_count_2026_10_31")),
      ("Movements - Month", lambda: in_month(D("inventory_movements"), "date"))]),
    ("04 Prepaids & Prepayments", ["1400", "1450"], {
        "1400": "Prepaid amortization schedule - remaining balance",
        "1450": "Vendor deposit / commitment statements (GCP, Datadog, SkyDial, CoreWeave)"},
     [("Prepaid Schedule", lambda: D("prepaid_schedule")),
      ("Vendor Deposits", lambda: D("vendor_deposits")),
      ("GCP Commitment", lambda: D("gcp_commitment_statement")),
      ("Datadog Drawdown", lambda: D("vendor_drawdown_reports")),
      ("SkyDial Statements", lambda: D("vendor_statements_skydial"))]),
    ("05 Investments & Loan", ["1500", "1600", "1800"], {
        "1500": "Custodian statement - amortized cost, maturing within 12 months",
        "1600": "Loan amortization schedule",
        "1800": "Custodian statement - long-term holdings"},
     [("Investment Statement", lambda: D("investment_statements").query("statement_date == @CLOSE")),
      ("Loan Schedule", lambda: D("loan_amortization_schedule"))]),
    ("06 Fixed Assets & Lease", ["1700", "1710", "1750", "1850", "2400", "2700"], {
        "1700": "Fixed asset register - cost (computer & server)",
        "1710": "Fixed asset register - cost (furniture)",
        "1750": "Fixed asset register - accumulated depreciation",
        "1850": "ASC 842 lease schedule - ROU asset",
        "2400": "ASC 842 lease schedule - current portion",
        "2700": "ASC 842 lease schedule - noncurrent portion"},
     [("FA Register", lambda: D("fixed_asset_register")),
      ("FA Additions Proposal", lambda: D("fixed_asset_additions_proposal")),
      ("Lease Terms", lambda: D("lease_terms")),
      ("Lease Schedule", lambda: D("lease_schedule"))]),
    ("07 AP & Ramp", ["2000", "2010"], {
        "2000": "Open AP bills at the close (Open AP tab)",
        "2010": "Ramp statement balance (unpaid)"},
     [("Open AP", lambda: open_ap),
      ("AP Bills - After Close", lambda: bills.query("bill_date > @CLOSE or gl_posting_date > @CLOSE")),
      ("Purchase Orders", lambda: D("purchase_orders")),
      ("Ramp Statements", lambda: D("ramp_statements")),
      ("Ramp Txns - Month", lambda: in_month(D("ramp_transactions"), "txn_date")),
      ("Recurring Vendors", lambda: D("recurring_vendor_expectations"))]),
    ("08 Accrued Liabilities", ["2100", "2110", "2115", "2120", "2130", "2150"], {
        "2100": "Law firm month-end fee estimate",
        "2110": "Payroll register - days worked but unpaid at month-end",
        "2115": "Benefit provider invoices vs payroll withholdings",
        "2120": "Consultant timesheets for the month",
        "2130": "Vendor usage dashboards for the month",
        "2150": "Partner fee calculation for unbilled months"},
     [("Legal Estimates", lambda: D("legal_fee_estimates")),
      ("Timesheets", lambda: D("consulting_timesheets")),
      ("Compute Usage", lambda: D("compute_usage").query("usage_month >= @FY")),
      ("Benefit Invoices", lambda: D("benefit_provider_invoices").query("coverage_month >= @FY")),
      ("Partner Fees", lambda: D("partner_fee_calculation").query("period >= @FY"))]),
    ("09 Taxes", ["2300", "2350", "2600"], {
        "2300": "Tax provision workpaper less estimated payments",
        "2350": "Sales tax collected vs returns filed",
        "2600": "Deferred tax roll-forward (provision workpaper)"},
     [("Tax Provision", lambda: D("tax_provision_workpaper")),
      ("Tax Payments", lambda: D("tax_payments")),
      ("Sales Tax Returns", lambda: D("sales_tax_returns"))]),
    ("10 Equity", ["3000", "3100"], {
        "3000": "Carta cap table + exercises + stock comp to date",
        "3100": "Prior-year close: opening retained earnings + FY2025 net income"},
     [("Exercises", lambda: D("equity_exercises")),
      ("SBC by Month", lambda: D("equity_sbc_expense").groupby("month", as_index=False).expense.sum())]),
]

HDR = PatternFill("solid", fgColor="1F3864")
INPUT = PatternFill("solid", fgColor="FFF2CC")
CALC = PatternFill("solid", fgColor="E2EFDA")
thin = Side(style="thin", color="BFBFBF")
BOX = Border(left=thin, right=thin, top=thin, bottom=thin)
MONEY = '#,##0.00;(#,##0.00);"-"'


def recon_tab(wb, acct, source_hint):
    r = tb.loc[acct] if acct in tb.index else None
    ws = wb.create_sheet(f"Recon {acct}")
    ws.column_dimensions["A"].width = 46
    for c in "BCDE":
        ws.column_dimensions[c].width = 22
    ws["A1"] = f"Account reconciliation - {acct} {r.account_name if r is not None else ''}"
    ws["A1"].font = Font(bold=True, size=13)
    ws["A2"] = f"Period: {P} (close date {CLOSE})    Company: Curiosity AI, Inc. (practice data)"
    rows = [
        ("A. Balance per general ledger (trial balance)", float(r.ending_balance) if r is not None else 0.0, CALC),
        ("B. Balance per supporting source", None, INPUT),
        ("    Source", source_hint, INPUT),
        ("C. Difference (A - B)", "=B4-B5", CALC),
    ]
    for i, (label, val, fill) in enumerate(rows, start=4):
        ws.cell(i, 1, label).font = Font(bold=label[0] != " ")
        c = ws.cell(i, 2, val)
        c.fill, c.border = fill, BOX
        if label[0] != " ":
            c.number_format = MONEY
    ws["A10"] = "Reconciling items"
    ws["A10"].font = Font(bold=True)
    heads = ["Description", "Amount (effect on A - B)", "Type (timing / error / explained)", "Proposed AJE / action", "Cleared by (date)"]
    for j, h in enumerate(heads, start=1):
        c = ws.cell(11, j, h)
        c.font, c.fill = Font(bold=True, color="FFFFFF"), HDR
        c.alignment = Alignment(wrap_text=True)
    for i in range(12, 27):
        for j in range(1, 6):
            c = ws.cell(i, j)
            c.fill, c.border = INPUT, BOX
            if j == 2:
                c.number_format = MONEY
    ws["A28"], ws["B28"] = "Total reconciling items", "=SUM(B12:B26)"
    ws["A29"], ws["B29"] = "Unexplained difference (C - total) - must be 0 or below $1,000 threshold", "=B7-B28"
    for a in ("A28", "A29"):
        ws[a].font = Font(bold=True)
    for b in ("B28", "B29"):
        ws[b].number_format, ws[b].fill, ws[b].border = MONEY, CALC, BOX
    ws["A31"] = "Prepared by / date"
    ws["A32"] = "Reviewed by / date"
    for a in ("B31", "B32"):
        ws[a].fill, ws[a].border = INPUT, BOX
    ws["A34"] = "Policies: reconciliation threshold $1,000; accruals auto-reverse day 1; investments maturing within 12 months are short-term."
    ws["A34"].font = Font(italic=True, color="808080")


def data_tab(wb, name, df):
    ws = wb.create_sheet(name[:31])
    cols = list(df.columns)
    for j, c in enumerate(cols, start=1):
        cell = ws.cell(1, j, c)
        cell.font, cell.fill = Font(bold=True, color="FFFFFF"), HDR
    for i, row in enumerate(df.itertuples(index=False), start=2):
        for j, v in enumerate(row, start=1):
            ws.cell(i, j, None if (isinstance(v, float) and pd.isna(v)) else v)
    for j, c in enumerate(cols, start=1):
        ws.column_dimensions[get_column_letter(j)].width = min(45, max(10, len(str(c)) + 2,
                                                                     *(len(str(x)) + 1 for x in df[c].head(50))))
    ws.freeze_panes = "A2"
    return len(df)


checklist = []
for folder, accts, hints, support in GROUPS:
    wb = Workbook()
    wb.remove(wb.active)
    for a in accts:
        recon_tab(wb, a, hints[a])
        name = tb.loc[a].account_name if a in tb.index else ""
        bal = float(tb.loc[a].ending_balance) if a in tb.index else 0.0
        checklist.append(dict(group=folder, account=a, account_name=name, gl_balance=round(bal, 2),
                              source=hints[a], preparer="", reviewer="", due="BD5", status="Not started"))
    for name, fn in support:
        data_tab(wb, name, fn().reset_index(drop=True))
    path = os.path.join(OUT, f"{folder} - Recons {P}.xlsx")
    wb.save(path)
    print(f"{os.path.basename(path):<45} {os.path.getsize(path) / 1e6:5.2f} MB")

wb = Workbook()
ws = wb.active
ws.title = "Close Checklist"
ck = pd.DataFrame(checklist)
data_tab(wb, "tmp", ck)
wb.remove(ws)
wb["tmp"].title = "Close Checklist"
tasks = pd.DataFrame([
    ("BD1", "Bank and Ramp feeds complete through month-end; post bank fees and interest", "01 Cash / 07 AP & Ramp"),
    ("BD1", "Payroll, benefits and payroll-tax filings posted; wage accrual booked", "08 Accrued Liabilities"),
    ("BD2", "Revenue: invoices, usage accrual, revenue schedule posted; deferred revenue / contract asset reclass", "02 AR, Revenue & Deposits"),
    ("BD2", "Compute, legal, consulting and partner-fee accruals booked from dashboards / estimates", "08 Accrued Liabilities"),
    ("BD3", "Prepaid amortization, depreciation, lease entry; inventory count tie-out", "03 / 04 / 06"),
    ("BD3", "Stock comp from Carta; income tax provision; sales tax", "09 Taxes / 10 Equity"),
    ("BD4", "All balance sheet reconciliations prepared; control checks run (GitHub Actions close report)", "all"),
    ("BD5", "Review, AJEs posted, flux explained, period locked in NetSuite", "all"),
], columns=["business_day", "task", "folder"])
data_tab(wb, "Close Calendar", tasks)
wb.save(os.path.join(OUT, f"00 Close Checklist {P}.xlsx"))
print(f"00 Close Checklist {P}.xlsx  ({len(ck)} accounts)")
