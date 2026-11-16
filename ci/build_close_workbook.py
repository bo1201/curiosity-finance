#!/usr/bin/env python3
"""Build the month-end close workbook from the dbt reconciliation models (run after `dbt build`).

Formula-driven: data rows come from the warehouse (support detail, reconciling items, trial balance, P&L sources),
and every balance, difference, unexplained amount, status and flux flag is an Excel / Google Sheets formula.

Tabs
  Close Summary     every balance sheet account (linked to its recon tab), P&L flux / tie-out counts, control checks
  Trial Balance     NetSuite trial balance at the close
  P&L Flux          close month vs prior month / prior year / 3-month average, flagged at the policy thresholds
  P&L Tie-out       close-month GL activity vs the independent source per account
  Proposed AJEs     each reconciling item as a draft adjusting entry (linked to the recon tab)
  <acct> ...        one tab per reconciliation: summary, reconciling items, reviewer notes, support detail
  Control Checks    the 56 close control checks with their exception counts

  python ci/build_close_workbook.py                        # full close workbook, Oct-2026 -> ci/out/
  python ci/build_close_workbook.py --only "1100 AR"       # one account's reconciliation workbook
  python ci/build_close_workbook.py --only "P&L"           # P&L flux + tie-out workbook
  python ci/build_close_workbook.py --list                 # account choices (JSON), used by the GitHub Actions matrix
  python ci/build_close_workbook.py --close 2026-10-31 --upload   # also upload to Google Drive (GDRIVE_* env vars)
"""
from __future__ import annotations

import argparse
import os
import sys
from datetime import date

import duckdb
from openpyxl import Workbook
from openpyxl.formatting.rule import FormulaRule
from openpyxl.styles import Alignment, Border, Font, PatternFill, Side
from openpyxl.utils import get_column_letter

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))

NAVY, LIGHT, INPUT = "1F4E78", "D9EAF7", "FFF2CC"
GREEN, GREEN_FONT, YELLOW, RED, RED_FONT = "C6EFCE", "006100", "FFEB9C", "FFC7CE", "9C0006"
MONEY = '#,##0.00;(#,##0.00);"-"'
PCT = '0.0%;-0.0%;"-"'
DATE = "mm/dd/yyyy"
THIN = Side(style="thin", color="B7B7B7")
BOX = Border(left=THIN, right=THIN, top=THIN, bottom=THIN)

SUM, TB, FLUX, TIE, CC, AJE = "Close Summary", "Trial Balance", "P&L Flux", "P&L Tie-out", "Control Checks", "Proposed AJEs"
THRESH = f"'{SUM}'!$C$5"          # unexplained-difference threshold
FLUX_PCT = f"'{SUM}'!$C$6"
FLUX_AMT = f"'{SUM}'!$C$7"

# recon model -> tab name
RECONS = [
    ("recon_1000_cash_operating", "1000 Cash"),
    ("recon_1010_cash_customer_deposits", "1010 Deposit Cash"),
    ("recon_1100_accounts_receivable", "1100 AR"),
    ("recon_1200_unbilled_receivables", "1200 Unbilled AR"),
    ("recon_1250_2200_contract_balances", "1250-2200 Deferred Rev"),
    ("recon_1300_inventory", "1300 Inventory"),
    ("recon_1400_prepaid_expenses", "1400 Prepaid"),
    ("recon_1450_prepayments_deposits", "1450 Prepayments"),
    ("recon_1500_1800_investments", "1500-1800 Investments"),
    ("recon_1600_loan_receivable", "1600 Loan Receivable"),
    ("recon_1700_1750_fixed_assets", "1700-1750 Fixed Assets"),
    ("recon_1850_2400_2700_lease", "1850-2700 Lease"),
    ("recon_2000_accounts_payable", "2000 AP"),
    ("recon_2010_ramp_card_payable", "2010 Ramp"),
    ("recon_2100_accrued_legal", "2100 Accrued Legal"),
    ("recon_2110_accrued_wages", "2110 Accrued Wages"),
    ("recon_2115_accrued_benefits", "2115 Accrued Benefits"),
    ("recon_2120_accrued_consulting", "2120 Accrued Consulting"),
    ("recon_2130_accrued_compute", "2130 Accrued Compute"),
    ("recon_2150_accrued_partner_fees", "2150 Partner Fees"),
    ("recon_2250_customer_deposits", "2250 Customer Deposits"),
    ("recon_2300_income_tax_payable", "2300 Income Tax"),
    ("recon_2350_sales_tax_payable", "2350 Sales Tax"),
    ("recon_2600_deferred_tax", "2600 Deferred Tax"),
    ("recon_3000_common_stock_apic", "3000 APIC"),
    ("recon_3100_retained_earnings", "3100 Retained Earnings"),
]


# ------------------------------------------------------------------ helpers

def q(s: str) -> str:
    return "'" + s.replace("'", "''") + "'"


def title(ws, text, ncols, sub=None):
    ws.merge_cells(start_row=1, start_column=1, end_row=1, end_column=ncols)
    c = ws.cell(row=1, column=1, value=text)
    c.fill, c.font = PatternFill("solid", fgColor=NAVY), Font(bold=True, color="FFFFFF", size=14)
    c.alignment = Alignment(horizontal="left", vertical="center", indent=1)
    ws.row_dimensions[1].height = 28
    if sub:
        ws.cell(row=2, column=1, value=sub).font = Font(italic=True, color="595959")


def header(ws, row, labels, widths=None):
    for i, label in enumerate(labels, start=1):
        c = ws.cell(row=row, column=i, value=label)
        c.fill, c.font, c.border = PatternFill("solid", fgColor=LIGHT), Font(bold=True), BOX
        c.alignment = Alignment(horizontal="center", vertical="center", wrap_text=True)
    ws.row_dimensions[row].height = 30
    for i, w in enumerate(widths or [], start=1):
        ws.column_dimensions[get_column_letter(i)].width = w


def section(ws, row, text, ncols):
    c = ws.cell(row=row, column=1, value=text)
    c.font = Font(bold=True, size=12, color=NAVY)
    for col in range(1, ncols + 1):
        ws.cell(row=row, column=col).border = Border(bottom=Side(style="medium", color=NAVY))


def fmt(ws, r1, r2, cols, number_format):
    for r in range(r1, r2 + 1):
        for c in cols:
            ws.cell(row=r, column=c).number_format = number_format


def box(ws, r1, r2, ncols):
    for r in range(r1, r2 + 1):
        for c in range(1, ncols + 1):
            ws.cell(row=r, column=c).border = BOX


def status_colors(ws, rng, first_cell):
    ws.conditional_formatting.add(rng, FormulaRule(formula=[f'LEFT({first_cell},10)="Reconciled"'], fill=PatternFill("solid", fgColor=GREEN), font=Font(color=GREEN_FONT, bold=True)))
    ws.conditional_formatting.add(rng, FormulaRule(formula=[f'LEFT({first_cell},11)="Reconciling"'], fill=PatternFill("solid", fgColor=YELLOW), font=Font(bold=True)))
    ws.conditional_formatting.add(rng, FormulaRule(formula=[f'LEFT({first_cell},11)="Unexplained"'], fill=PatternFill("solid", fgColor=RED), font=Font(color=RED_FONT, bold=True)))


def status_formula(diff, unexpl, thresh=THRESH):
    return (f'=IF(ABS({diff})<=1,"Reconciled",IF(ABS({unexpl})<={thresh},'
            f'"Reconciling items - review / adjust","Unexplained difference - investigate"))')


# ------------------------------------------------------------------ tabs

def build_tb(wb, con, period):
    ws = wb.create_sheet(TB)
    rows = con.sql(f"""select account, account_name, account_type, statement, normal_balance,
                              beginning_balance, debits, credits, ending_balance
                       from netsuite_reports.trial_balance_monthly where period = '{period}' order by account""").fetchall()
    title(ws, f"Trial Balance - {period} (NetSuite)", 9, "Debit +, credit -. Balance sheet cumulative; P&L fiscal year to date.")
    header(ws, 3, ["Account", "Account Name", "Type", "Statement", "Normal", "Beginning", "Debits", "Credits", "Ending"],
           [10, 44, 16, 10, 9, 17, 17, 17, 17])
    for i, r in enumerate(rows, start=4):
        for c, v in enumerate(r, start=1):
            ws.cell(row=i, column=c, value=v)
    last = 3 + len(rows)
    tot = last + 1
    ws.cell(row=tot, column=2, value="Total (must be 0)").font = Font(bold=True)
    for col in "FGHI":
        ws[f"{col}{tot}"] = f"=SUM({col}4:{col}{last})"
        ws[f"{col}{tot}"].font = Font(bold=True)
    fmt(ws, 4, tot, range(6, 10), MONEY)
    box(ws, 4, last, 9)
    ws.freeze_panes = "C4"
    ws.auto_filter.ref = f"A3:I{last}"
    return tot


AGING = [("Current", "Current"), ("1-30 days past due", "1-30 Days"), ("31-60 days past due", "31-60 Days"),
         ("61-90 days past due", "61-90 Days"), ("91-120 days past due", "91-120 Days"), ("Over 120 days past due", "Over 120 Days")]


def write_ar_aging(ws, r, src, sched_row, val):
    """AR aging schedule: customer subtotal row (bold) with its invoices below; columns Total + aging buckets."""
    import re
    ws.cell(row=r, column=1, value="AR aging schedule by customer (days past due at the close)").font = Font(bold=True, color=NAVY)
    r += 1
    header(ws, r, ["Customer / Invoice", "Invoice Date", "Due Date", "Type", "Total"] + [lab for _, lab in AGING])
    cols = "FGHIJK"
    bucket_col = {b: c for (b, _), c in zip(AGING, cols)}
    s1 = r + 1
    cust_rows = []
    for cust, grp in src.groupby("key", sort=True, dropna=False):
        r += 1
        cr = r
        ws.cell(row=cr, column=1, value=val(cust) or "(no customer)").font = Font(bold=True)
        for c in range(1, 12):
            ws.cell(row=cr, column=c).fill = PatternFill("solid", fgColor=LIGHT)
        for _, d in grp.iterrows():
            r += 1
            ws.cell(row=r, column=1, value=val(d.reference)).alignment = Alignment(indent=2)
            ws.cell(row=r, column=2, value=val(d.item_date)).number_format = DATE
            m = re.search(r"due (\d{4}-\d{2}-\d{2})", d.description or "")
            if m:
                ws.cell(row=r, column=3, value=date.fromisoformat(m.group(1))).number_format = DATE
            ws.cell(row=r, column=4, value=(d.description or "").split(" ")[0].replace("_", " ").title())
            col = bucket_col.get(d.detail, "K")
            ws[f"{col}{r}"] = val(d.amount)
            ws[f"E{r}"] = f"=SUM(F{r}:K{r})"
            ws.row_dimensions[r].outline_level = 1
        for col in "EFGHIJK":
            c = ws[f"{col}{cr}"]
            c.value, c.font = f"=SUM({col}{cr + 1}:{col}{r})", Font(bold=True)
        cust_rows.append(cr)
    s2 = r
    fmt(ws, s1, s2, range(5, 12), MONEY)
    if s2 >= s1:
        box(ws, s1, s2, 11)
    r += 1
    ws.cell(row=r, column=1, value="Total AR per aging").font = Font(bold=True)
    for col in "EFGHIJK":
        c = ws[f"{col}{r}"]
        c.value = ("=" + "+".join(f"{col}{x}" for x in cust_rows)) if cust_rows else 0
        c.number_format, c.font = MONEY, Font(bold=True)
        c.border = Border(top=Side(style="thin"), bottom=Side(style="double"))
    tot = r
    r += 1
    ws.cell(row=r, column=1, value="% of total").font = Font(italic=True)
    for col in "FGHIJK":
        ws[f"{col}{r}"] = f'=IF($E${tot}=0,"",{col}{tot}/$E${tot})'
        ws[f"{col}{r}"].number_format = PCT
    ws.cell(row=sched_row, column=6, value=f"=E{tot}")
    return r


def build_recon_tab(wb, con, model, tab, accounts):
    """Reconciliation-template layout, one block per account on the tab:

      Balance per general ledger / per supporting schedule / difference
      Reconciling items (no account column - the block is the account) / unexplained difference / status
      Reviewer notes
      Supporting schedule by vendor: vendor subtotal row + its detail lines (grouped, collapsible), schedule total

    A small 'accounts on this tab' block at the top (rows 5+) keeps the GL / source / items / status per account for
    the Close Summary links. Returns ({account: summary row}, [(item row, account)]).
    """
    ws = wb.create_sheet(tab)
    rows = con.sql(f"select * from recon.{model} order by account, section, key, item_date, reference").df()
    head = open(os.path.join(ROOT, "dbt", "models", "recon", model + ".sql")).read().splitlines()[0].lstrip("- ")
    names = dict(con.sql("select account, account_name from netsuite_reports.chart_of_accounts").fetchall())
    title(ws, f"{tab} - Account Reconciliation", 7, head)
    for c, w in zip("ABCDEFG", [34, 30, 20, 56, 30, 18, 34]):
        ws.column_dimensions[c].width = w
    ar = model == "recon_1100_accounts_receivable"
    if ar:
        for c, w in zip("ABCDEFGHIJK", [40, 14, 13, 40, 16, 16, 16, 16, 16, 16, 16]):
            ws.column_dimensions[c].width = w
    # the GL balance comes straight from the trial balance at the close (no Trial Balance tab needed)
    gl = dict(con.sql("select account, gl_balance from recon.recon_status").fetchall())
    TH = "$H$3"                                                 # unexplained-difference threshold (input)
    ws["G3"] = "Unexplained threshold"
    ws["G3"].font = Font(bold=True)
    ws["H3"] = 1000
    ws["H3"].number_format, ws["H3"].fill = MONEY, PatternFill("solid", fgColor=INPUT)

    accts = sorted(set(rows.account) | set(accounts))
    header(ws, 4, ["Account", "Account Name", "GL Balance", "Balance per Schedule", "Difference", "Reconciling Items", "Unexplained", "Status"])
    ws.column_dimensions["H"].width = 30
    summary_rows = {a: 5 + i for i, a in enumerate(accts)}
    for a, sr in summary_rows.items():
        ws.cell(row=sr, column=1, value=a)
        ws.cell(row=sr, column=2, value=names.get(a, ""))
    last_sum = 4 + len(accts)
    fmt(ws, 5, last_sum, range(3, 8), MONEY)
    box(ws, 5, last_sum, 8)
    status_colors(ws, f"H5:H{last_sum}", "H5")

    def val(v):
        if hasattr(v, "item"):
            v = v.item()
        if v is None or v != v:
            return None
        return v.date() if hasattr(v, "date") and callable(v.date) and not isinstance(v, date) else v

    def label_row(r, text, value=None, bold=False, money_col=6, top=False):
        ws.cell(row=r, column=1, value=text).font = Font(bold=bold)
        if value is not None:
            c = ws.cell(row=r, column=money_col, value=value)
            c.number_format, c.font = MONEY, Font(bold=bold)
            if top:
                c.border = Border(top=Side(style="thin"), bottom=Side(style="double"))

    item_refs = []
    r = last_sum + 2
    for a in accts:
        sub = rows[rows.account == a]
        items, notes, src = sub[sub.section == "ITEM"], sub[sub.section == "NOTE"], sub[sub.section == "SOURCE"]
        sr = summary_rows[a]

        # ---- account banner
        ws.merge_cells(start_row=r, start_column=1, end_row=r, end_column=7)
        c = ws.cell(row=r, column=1, value=f"Account {a} - {names.get(a, '')}")
        c.fill, c.font = PatternFill("solid", fgColor=NAVY), Font(bold=True, color="FFFFFF", size=12)
        r += 2

        # ---- reconciliation
        gl_row, sched_row, diff_row = r, r + 1, r + 2
        label_row(gl_row, "Balance per general ledger", f"=C{sr}")
        label_row(sched_row, "Balance per supporting schedule (below)", "=0")    # set after the schedule is written
        label_row(diff_row, "Difference (GL - schedule)", f"=F{gl_row}-F{sched_row}", bold=True, top=True)
        r = diff_row + 2
        ws.cell(row=r, column=1, value="Reconciling items").font = Font(bold=True, color=NAVY)
        r += 1
        header(ws, r, ["Item", "Vendor / Party", "Reference", "Description", "", "Amount", "Proposed Adjustment / Owner"])
        i1 = r + 1
        for _, it in items.iterrows():
            r += 1
            for col, v in zip((1, 2, 3, 4, 6), (it.item_type, it.key, it.reference, it.description, it.amount)):
                ws.cell(row=r, column=col, value=val(v))
            ws.cell(row=r, column=6).number_format = MONEY
            ws.cell(row=r, column=7).fill = PatternFill("solid", fgColor=INPUT)
            item_refs.append((r, a))
        i2 = r
        if items.empty:
            r += 1
            ws.cell(row=r, column=1, value="(none)").font = Font(italic=True, color="595959")
        else:
            box(ws, i1, i2, 7)
        r += 1
        items_row = r
        label_row(items_row, "Total reconciling items", f"=SUM(F{i1}:F{i2})" if i2 >= i1 else "=0", bold=True, top=True)
        unexpl_row = r + 1
        label_row(unexpl_row, "Unexplained difference (should be 0)", f"=F{diff_row}-F{items_row}", bold=True)
        ws.cell(row=unexpl_row, column=7, value=status_formula(f"F{diff_row}", f"F{unexpl_row}", TH)).font = Font(bold=True)
        status_colors(ws, f"G{unexpl_row}", f"G{unexpl_row}")
        r = unexpl_row + 2

        # ---- reviewer notes
        if not notes.empty:
            ws.cell(row=r, column=1, value="Reviewer notes (do not change the balance)").font = Font(bold=True, color=NAVY)
            r += 1
            header(ws, r, ["Finding", "Vendor / Party", "Reference", "Description", "", "Amount", ""])
            n1 = r + 1
            for _, it in notes.iterrows():
                r += 1
                for col, v in zip((1, 2, 3, 4, 6), (it.item_type, it.key, it.reference, it.description, it.amount)):
                    ws.cell(row=r, column=col, value=val(v))
                ws.cell(row=r, column=6).number_format = MONEY
            box(ws, n1, r, 7)
            r += 2

        # ---- supporting schedule: AR aging by customer
        if ar:
            r = write_ar_aging(ws, r, src, sched_row, val)
        # ---- supporting schedule by vendor
        else:
          ws.cell(row=r, column=1, value="Supporting schedule by vendor / party").font = Font(bold=True, color=NAVY)
          r += 1
          header(ws, r, ["Vendor / Party", "Reference", "Date", "Description", "Detail", "Amount", ""])
          s1 = r + 1
          vendor_cells = []
          for vendor, grp in src.groupby("key", sort=True, dropna=False):
              r += 1
              vr = r
              ws.cell(row=vr, column=1, value=val(vendor) or "(no vendor)").font = Font(bold=True)
              ws.cell(row=vr, column=5, value=f"{len(grp)} line{'s' if len(grp) != 1 else ''}").font = Font(italic=True, color="595959")
              for c in range(1, 8):
                  ws.cell(row=vr, column=c).fill = PatternFill("solid", fgColor=LIGHT)
              for _, d in grp.iterrows():
                  r += 1
                  for col, v in zip((2, 3, 4, 5, 6), (d.reference, d.item_date, d.description, d.detail, d.amount)):
                      ws.cell(row=r, column=col, value=val(v))
                  ws.cell(row=r, column=3).number_format = DATE
                  ws.cell(row=r, column=6).number_format = MONEY
                  ws.row_dimensions[r].outline_level = 1
              sc = ws.cell(row=vr, column=6, value=f"=SUM(F{vr + 1}:F{r})")
              vendor_cells.append(f"F{vr}")
              sc.number_format, sc.font = MONEY, Font(bold=True)
          s2 = r
          r += 1
          label_row(r, "Total per supporting schedule", ("=" + "+".join(vendor_cells)) if vendor_cells else "=0", bold=True, top=True)
          ws.cell(row=sched_row, column=6, value=f"=F{r}")
          if s2 >= s1:
              box(ws, s1, s2, 7)

        # ---- top summary block (feeds the Close Summary)
        ws[f"C{sr}"] = float(gl.get(a) or 0)
        ws[f"D{sr}"] = f"=F{sched_row}"
        ws[f"E{sr}"] = f"=C{sr}-D{sr}"
        ws[f"F{sr}"] = f"=F{items_row}"
        ws[f"G{sr}"] = f"=E{sr}-F{sr}"
        ws[f"H{sr}"] = status_formula(f"E{sr}", f"G{sr}", TH)
        r += 3

    ws.sheet_properties.outlinePr.summaryBelow = False
    ws.freeze_panes = "A5"
    return summary_rows, item_refs


def build_flux(wb, con):
    ws = wb.create_sheet(FLUX)
    df = con.sql("""select account, account_name, account_type, current_month, prior_month, same_month_prior_year,
                           prior_3m_avg, ytd, prior_ytd from recon.pl_flux order by account""").df()
    title(ws, "P&L Flux - close month", 15, "Debit +, credit -. Flag = change vs prior month over both thresholds on Close Summary. Explain every flag.")
    header(ws, 3, ["Account", "Account Name", "Type", "Current Month", "Prior Month", "Same Month PY", "Prior 3-Mo Avg",
                   "YTD", "Prior YTD", "MoM $", "MoM %", "YoY $", "YTD vs PY $", "Flag", "Explanation"],
           [10, 40, 16, 16, 16, 16, 16, 18, 18, 16, 10, 16, 16, 18, 50])
    for i, row in enumerate(df.itertuples(index=False), start=4):
        for c, v in enumerate(row, start=1):
            if v == v and v is not None:
                ws.cell(row=i, column=c, value=v)
        ws[f"J{i}"] = f"=D{i}-E{i}"
        ws[f"K{i}"] = f'=IF(E{i}=0,"",(D{i}-E{i})/ABS(E{i}))'
        ws[f"L{i}"] = f"=D{i}-F{i}"
        ws[f"M{i}"] = f"=H{i}-I{i}"
        ws[f"N{i}"] = f'=IF(AND(ABS(J{i})>{FLUX_AMT},OR(E{i}=0,ABS(J{i})>{FLUX_PCT}*ABS(E{i}))),"Explain","")'
        ws.cell(row=i, column=15).fill = PatternFill("solid", fgColor=INPUT)
    last = 3 + len(df)
    fmt(ws, 4, last, list(range(4, 11)) + [12, 13], MONEY)
    fmt(ws, 4, last, [11], PCT)
    box(ws, 4, last, 15)
    ws.conditional_formatting.add(f"N4:N{last}", FormulaRule(formula=['N4="Explain"'], fill=PatternFill("solid", fgColor=YELLOW), font=Font(bold=True)))
    ws.freeze_panes = "C4"
    return last


def build_tieout(wb, con):
    ws = wb.create_sheet(TIE)
    df = con.sql("select account, account_name, source, source_activity from recon.pl_tieout order by account").df()
    title(ws, "P&L Tie-out - close-month GL activity vs independent source", 8, "GL activity = trial balance ending - beginning for the month.")
    header(ws, 3, ["Account", "Account Name", "Source", "GL Activity", "Source Activity", "Difference", "Status", "Explanation"],
           [10, 40, 56, 18, 18, 16, 24, 50])
    for i, row in enumerate(df.itertuples(index=False), start=4):
        ws.cell(row=i, column=1, value=row.account)
        ws.cell(row=i, column=2, value=row.account_name)
        ws.cell(row=i, column=3, value=row.source)
        ws.cell(row=i, column=5, value=row.source_activity)
        ws[f"D{i}"] = f"=SUMIFS('{TB}'!$I:$I,'{TB}'!$A:$A,A{i})-SUMIFS('{TB}'!$F:$F,'{TB}'!$A:$A,A{i})"
        ws[f"F{i}"] = f"=D{i}-E{i}"
        ws[f"G{i}"] = f'=IF(ABS(F{i})<=1,"Ties",IF(ABS(F{i})<={THRESH},"Within threshold","Investigate"))'
        ws.cell(row=i, column=8).fill = PatternFill("solid", fgColor=INPUT)
    last = 3 + len(df)
    fmt(ws, 4, last, [4, 5, 6], MONEY)
    box(ws, 4, last, 8)
    ws.conditional_formatting.add(f"G4:G{last}", FormulaRule(formula=['G4="Investigate"'], fill=PatternFill("solid", fgColor=RED), font=Font(color=RED_FONT, bold=True)))
    ws.conditional_formatting.add(f"G4:G{last}", FormulaRule(formula=['G4="Ties"'], fill=PatternFill("solid", fgColor=GREEN), font=Font(color=GREEN_FONT)))
    ws.freeze_panes = "C4"
    return last


def build_ajes(wb, item_refs):
    """One draft adjusting entry line per reconciling item; amounts are formulas linked to the recon tabs."""
    ws = wb.create_sheet(AJE)
    title(ws, "Proposed adjusting journal entries (draft - for review)", 10,
          "Each reconciling item corrected in the GL: GL higher than support -> credit the account; lower -> debit it. "
          "Fill in the offsetting account and approve or reject.")
    header(ws, 3, ["AJE #", "Recon Tab", "Account", "Item", "Vendor / Party", "Description", "Debit", "Credit", "Offset Account", "Approve? (Y/N)"],
           [9, 24, 10, 34, 26, 60, 16, 16, 16, 14])
    r = 3
    for n, (tab, row, acct) in enumerate(item_refs, start=1):
        r += 1
        ws.cell(row=r, column=1, value=f"AJE-{n:03d}")
        ws.cell(row=r, column=2, value=tab)
        ws.cell(row=r, column=3, value=acct)
        ws[f"D{r}"] = f"={q(tab)}!A{row}"
        ws[f"E{r}"] = f"={q(tab)}!B{row}"
        ws[f"F{r}"] = f"={q(tab)}!D{row}"
        ws[f"G{r}"] = f"=IF({q(tab)}!F{row}<0,-{q(tab)}!F{row},0)"
        ws[f"H{r}"] = f"=IF({q(tab)}!F{row}>0,{q(tab)}!F{row},0)"
        for c in (9, 10):
            ws.cell(row=r, column=c).fill = PatternFill("solid", fgColor=INPUT)
    last = max(r, 4)
    tot = last + 1
    ws.cell(row=tot, column=6, value="Total").font = Font(bold=True)
    ws[f"G{tot}"] = f"=SUM(G4:G{last})"
    ws[f"H{tot}"] = f"=SUM(H4:H{last})"
    fmt(ws, 4, tot, [7, 8], MONEY)
    box(ws, 4, last, 10)
    ws.freeze_panes = "A4"


def build_checks(wb, con):
    ws = wb.create_sheet(CC)
    cat = con.sql("select check_id, account, control, what_it_tests, frequency from close_support.control_checks_catalog order by check_id").fetchall()
    have = {t for (t,) in con.sql("select table_name from information_schema.tables where table_schema = 'control_check_results'").fetchall()}
    title(ws, "Close control checks - exception counts", 6, "From dbt build (control_check_results). Each exception needs a disposition.")
    header(ws, 3, ["Check", "Account", "Control", "What it tests", "Frequency", "Exceptions"], [10, 12, 44, 70, 12, 12])
    for i, (cid, acct, control, what, freq) in enumerate(cat, start=4):
        base = "cc_" + cid.lower().replace("-", "_")
        tables = [t for t in have if t == base or t.startswith(base + "_")]
        n = sum(con.sql(f"select count(*) from control_check_results.{t}").fetchall()[0][0] for t in tables) if tables else None
        for c, v in enumerate([cid, acct, control, what, freq, n], start=1):
            ws.cell(row=i, column=c, value=v)
        ws.cell(row=i, column=4).alignment = Alignment(wrap_text=True, vertical="top")
    last = 3 + len(cat)
    box(ws, 4, last, 6)
    ws.conditional_formatting.add(f"F4:F{last}", FormulaRule(formula=["F4>0"], fill=PatternFill("solid", fgColor=YELLOW), font=Font(bold=True)))
    ws.freeze_panes = "A4"
    return last


def build_summary(ws, close, links, tb_total_row, flux_last, tie_last, cc_last, con, heading=None, only_linked=False):
    title(ws, heading or f"Curiosity AI, Inc. - Month-End Close {close}", 12,
          "Every balance and status below is a formula linked to the reconciliation tabs. Debit +, credit -.")
    for r, (label, val, f) in enumerate([("Close date", date.fromisoformat(close), DATE),
                                         ("Trial balance (must be 0)", f"='{TB}'!I{tb_total_row}", MONEY),
                                         ("Unexplained difference threshold", 1000, MONEY),
                                         ("Flux threshold - % change", 0.25, PCT),
                                         ("Flux threshold - $ change", 25000, MONEY)], start=3):
        ws.cell(row=r, column=1, value=label).font = Font(bold=True)
        c = ws.cell(row=r, column=3, value=val)
        c.number_format = f
        if r >= 5:
            c.fill = PatternFill("solid", fgColor=INPUT)
    for r, label in enumerate(["Prepared by", "Date prepared", "Reviewed by", "Date reviewed"], start=3):
        ws.cell(row=r, column=7, value=label).font = Font(bold=True)
        ws.cell(row=r, column=8).fill = PatternFill("solid", fgColor=INPUT)
        ws.cell(row=r, column=8).border = BOX

    hdr = 10
    names = dict(con.sql("select account, account_name from netsuite_reports.chart_of_accounts").fetchall())
    bs = [a for (a,) in con.sql("select account from netsuite_reports.trial_balance_monthly where period = '" + close[:7] + "' and statement = 'BS' order by account").fetchall()]
    if only_linked:
        bs = [a for a in bs if a in links]
    cols = ["Account", "Account Name", "GL Balance", "Per Account Recon", "Difference", "Reconciling Items",
            "Unexplained", "Status", "Recon Tab", "Preparer", "Reviewer", "Comments"]
    account_cells = []          # (row) of every account line, for the scorecard

    def account_line(r, a, sign):
        ws.cell(row=r, column=1, value=a)
        ws.cell(row=r, column=2, value=names.get(a, "")).alignment = Alignment(indent=2)
        if a in links:
            tab, row = links[a]
            neg = "-" if sign < 0 else ""
            for col in "CDEFG":                         # straight from the face of the account recon tab
                ws[f"{col}{r}"] = f"={neg}{q(tab)}!{col}{row}"
            ws[f"H{r}"] = f"={q(tab)}!H{row}"
            ws.cell(row=r, column=9, value=tab)
        else:
            ws[f"C{r}"] = f"={'-' if sign < 0 else ''}SUMIFS('{TB}'!$I:$I,'{TB}'!$A:$A,A{r})"
            ws.cell(row=r, column=8, value="No reconciliation")
        for col in (10, 11, 12):
            ws.cell(row=r, column=col).fill = PatternFill("solid", fgColor=INPUT)
        account_cells.append(r)

    def total_line(r, label, rows, level):
        ws.cell(row=r, column=1, value=label).font = Font(bold=True)
        if level == 1:
            ws.cell(row=r, column=1).alignment = Alignment(indent=1)
        for col in "CDEFG":
            c = ws.cell(row=r, column=" CDEFG".index(col) + 2, value=("=" + "+".join(f"{col}{x}" for x in rows)) if rows else 0)
            c.font = Font(bold=True)
            c.border = Border(top=Side(style="thin"), bottom=Side(style="double" if level == 0 else "thin"))

    if only_linked:
        section(ws, hdr - 1, "Balance sheet reconciliations", 12)
        header(ws, hdr, cols, [10, 40, 18, 18, 18, 18, 16, 32, 24, 14, 14, 40])
        r = hdr
        for a in bs:
            r += 1
            account_line(r, a, 1)
        last = r
        if last == hdr:
            r += 1
            ws.cell(row=r, column=1, value="(no balance sheet accounts in this workbook - see the P&L tabs)").font = Font(italic=True, color="595959")
            last = r
    else:
        # Balance sheet statement: every line straight from the face of its account recon tab.
        # Liabilities and equity are shown as positive amounts (credit balances x -1).
        current_assets = {"1000", "1010", "1100", "1200", "1250", "1300", "1400", "1450", "1500", "1600"}
        current_liabs = {"2000", "2010", "2100", "2110", "2115", "2120", "2130", "2150", "2200", "2250", "2300", "2350", "2400"}
        types = dict(con.sql("select account, account_type from netsuite_reports.chart_of_accounts").fetchall())
        assets = [a for a in bs if types.get(a, "").endswith("Asset")]
        liabs = [a for a in bs if types.get(a) == "Liability"]
        equity = [a for a in bs if types.get(a) == "Equity"]
        layout = [
            ("ASSETS", 1, [("Current assets", [a for a in assets if a in current_assets]),
                           ("Non-current assets", [a for a in assets if a not in current_assets])], "TOTAL ASSETS"),
            ("LIABILITIES", -1, [("Current liabilities", [a for a in liabs if a in current_liabs]),
                                 ("Non-current liabilities", [a for a in liabs if a not in current_liabs])], "TOTAL LIABILITIES"),
            ("EQUITY", -1, [("Shareholders' equity", equity)], "TOTAL EQUITY"),
        ]
        ws.cell(row=hdr - 1, column=1, value=f"Balance Sheet Reconciliation as of {date.fromisoformat(close):%B %d, %Y}").font = Font(bold=True, size=13, color=NAVY)
        header(ws, hdr, cols, [10, 44, 18, 18, 18, 18, 16, 32, 24, 14, 14, 40])
        r = hdr
        totals = {}
        for heading_text, sign, groups, total_label in layout:
            r += 1
            c = ws.cell(row=r, column=1, value=heading_text)
            c.font = Font(bold=True, color="FFFFFF")
            for col in range(1, 13):
                ws.cell(row=r, column=col).fill = PatternFill("solid", fgColor=NAVY)
            group_totals = []
            for group, accts in groups:
                r += 1
                label(r, group, indent=1, bold=True)
                lines = []
                for a in accts:
                    r += 1
                    account_line(r, a, sign)
                    lines.append(r)
                if heading_text == "EQUITY":
                    r += 1
                    label(r, "Current-year net income (P&L year to date)", indent=2)
                    ws[f"C{r}"] = f"=-SUMIFS('{TB}'!$I:$I,'{TB}'!$D:$D,\"PL\")"
                    ws[f"D{r}"] = f"=C{r}"
                    for col in "EFG":
                        ws[f"{col}{r}"] = f"=C{r}-D{r}" if col == "E" else 0
                    ws.cell(row=r, column=8, value="Per P&L (see P&L - Consolidated)")
                    lines.append(r)
                r += 1
                total_line(r, f"Total {group.lower()}", lines, 1)
                group_totals.append(r)
            r += 1
            total_line(r, total_label, group_totals, 0)
            totals[heading_text] = r
            r += 1
        r += 1
        total_line(r, "TOTAL LIABILITIES & EQUITY", [totals["LIABILITIES"], totals["EQUITY"]], 0)
        tle = r
        r += 1
        label(r, "Check: total assets - total liabilities & equity (must be 0)", italic=True)
        ws[f"C{r}"] = f"=C{totals['ASSETS']}-C{tle}"
        ws[f"C{r}"].font = Font(bold=True)
        last = r
    fmt(ws, hdr + 1, last, range(3, 8), MONEY)
    for x in account_cells:
        for col in range(1, 13):
            ws.cell(row=x, column=col).border = BOX
    status_colors(ws, f"H{hdr + 1}:H{last}", f"H{hdr + 1}")

    r = last + 2
    section(ws, r, "Close scorecard", 12)
    score = []
    if account_cells:
        score += [
            ("Accounts reconciled", f'=COUNTIF(H{hdr + 1}:H{last},"Reconciled")'),
            ("Accounts with reconciling items to review / adjust", f'=COUNTIF(H{hdr + 1}:H{last},"Reconciling*")'),
            ("Accounts with unexplained differences over threshold", f'=COUNTIF(H{hdr + 1}:H{last},"Unexplained*")'),
            ("Total reconciling items (GL - source)", "=" + "+".join(f"F{x}" for x in account_cells) if account_cells else "=0"),
        ]
    if flux_last:
        score.append(("P&L accounts flagged for flux explanation", f"=COUNTIF('{FLUX}'!N4:N{flux_last},\"Explain\")"))
    if tie_last:
        score.append(("P&L tie-outs to investigate", f"=COUNTIF('{TIE}'!G4:G{tie_last},\"Investigate\")"))
    if cc_last:
        score += [("Control checks with exceptions", f"=COUNTIF('{CC}'!F4:F{cc_last},\">0\")"),
                  ("Control check exceptions (rows)", f"=SUM('{CC}'!F4:F{cc_last})")]
    for label, formula in score:
        r += 1
        ws.cell(row=r, column=1, value=label)
        ws.merge_cells(start_row=r, start_column=1, end_row=r, end_column=2)
        c = ws.cell(row=r, column=3, value=formula)
        c.font = Font(bold=True)
        c.number_format = MONEY if "Total" in label else "0"
    ws.freeze_panes = f"C{hdr + 1}"



# ------------------------------------------------------------------ P&L statement (flux) and P&L by department

PL_SECTIONS = [  # (heading, account_type, sign to show natural amounts, total label)
    ("REVENUE", "Revenue", -1, "Total revenue"),
    ("COST OF REVENUE", "Cost of Revenue", 1, "Total cost of revenue"),
    ("GROSS PROFIT", None, None, None),
    ("OPERATING EXPENSES", "Operating Expense", 1, "Total operating expenses"),
    ("OPERATING INCOME (LOSS)", None, None, None),
    ("OTHER INCOME", "Other Income", -1, "Total other income"),
    ("INCOME (LOSS) BEFORE INCOME TAXES", None, None, None),
    ("INCOME TAX EXPENSE", "Income Tax", 1, "Total income tax expense"),
    ("NET INCOME (LOSS)", None, None, None),
]
COMPUTED = {  # computed line -> (plus totals, minus totals)
    "GROSS PROFIT": (["REVENUE"], ["COST OF REVENUE"]),
    "OPERATING INCOME (LOSS)": (["GROSS PROFIT"], ["OPERATING EXPENSES"]),
    "INCOME (LOSS) BEFORE INCOME TAXES": (["OPERATING INCOME (LOSS)", "OTHER INCOME"], []),
    "NET INCOME (LOSS)": (["INCOME (LOSS) BEFORE INCOME TAXES"], ["INCOME TAX EXPENSE"]),
}


def write_pl_statement(ws, r, accounts, num_cols, fill_line, ncols):
    """Statement-style P&L rows from row r+1. accounts: [(account, name, account_type)].
    num_cols: column letters that get totals; fill_line(row, account, sign) writes one account line.
    Returns (last row, {line label: row}, [account rows])."""
    def label(row, text, indent=0, bold=False):
        c = ws.cell(row=row, column=2, value=text)
        c.font, c.alignment = Font(bold=bold), Alignment(indent=indent)

    def sum_row(row, rows, double=False):
        for col in num_cols:
            c = ws[f"{col}{row}"]
            c.value = ("=" + "+".join(f"{col}{x}" for x in rows)) if rows else 0
            c.font = Font(bold=True)
            c.border = Border(top=Side(style="thin"), bottom=Side(style="double" if double else "thin"))

    at, acct_rows = {}, []
    for heading, atype, sign, total_label in PL_SECTIONS:
        r += 1
        if atype is None:                                   # computed subtotal line
            plus, minus = COMPUTED[heading]
            label(r, heading, bold=True)
            for col in num_cols:
                c = ws[f"{col}{r}"]
                c.value = "=" + "+".join(f"{col}{at[p]}" for p in plus) + "".join(f"-{col}{at[m]}" for m in minus)
                c.font = Font(bold=True)
                c.border = Border(top=Side(style="thin"), bottom=Side(style="double" if heading.startswith("NET") else "thin"))
            for c in range(1, ncols + 1):
                ws.cell(row=r, column=c).fill = PatternFill("solid", fgColor=LIGHT)
            at[heading] = r
            r += 1
            continue
        label(r, heading, bold=True)
        lines = []
        for acct, name, t in accounts:
            if t != atype:
                continue
            r += 1
            ws.cell(row=r, column=1, value=acct)
            label(r, name, indent=2)
            fill_line(r, acct, sign)
            lines.append(r)
            acct_rows.append(r)
        r += 1
        label(r, total_label, indent=1, bold=True)
        sum_row(r, lines)
        at[heading] = r
    return r, at, acct_rows


def build_pl(wb, con, period):
    """'P&L' tab: statement layout with flux columns (sorted by account within each section)."""
    ws = wb.active
    ws.title = "P&L"
    df = {r[0]: r for r in con.sql("""select f.account, f.account_name, c.account_type, f.current_month, f.prior_month,
                                              f.same_month_prior_year, f.ytd, f.prior_ytd
                                       from recon.pl_flux f join netsuite_reports.chart_of_accounts c using (account)
                                       order by f.account""").fetchall()}
    accounts = [(a, v[1], v[2]) for a, v in df.items()]
    title(ws, f"Curiosity AI, Inc. - Income Statement and Flux {period}", 12,
          "Revenue and income shown positive, expenses positive. Flag = month-over-month change over both thresholds; explain every flag.")
    for r, (lab, val, f) in enumerate([("Flux threshold - % change", 0.25, PCT), ("Flux threshold - $ change", 25000, MONEY)], start=3):
        ws.cell(row=r, column=2, value=lab).font = Font(bold=True)
        c = ws.cell(row=r, column=3, value=val)
        c.number_format, c.fill = f, PatternFill("solid", fgColor=INPUT)
    hdr = 6
    header(ws, hdr, ["Account", "Description", "Current Month", "Prior Month", "MoM $", "MoM %", "Same Month PY",
                     "YoY $", "YTD", "Prior YTD", "Flag", "Explanation"], [10, 46, 17, 17, 16, 10, 17, 16, 18, 18, 10, 50])

    def fill(r, a, sign):
        v = df[a]
        for col, x in zip("CDGIJ", (v[3], v[4], v[5], v[6], v[7])):
            ws[f"{col}{r}"] = sign * float(x or 0)
        ws[f"K{r}"] = f'=IF(AND(ABS(E{r})>$C$4,OR(D{r}=0,ABS(E{r})>$C$3*ABS(D{r}))),"Explain","")'
        ws.cell(row=r, column=12).fill = PatternFill("solid", fgColor=INPUT)

    last, at, acct_rows = write_pl_statement(ws, hdr, accounts, list("CDGIJ"), fill, 12)
    for r in range(hdr + 1, last + 1):                      # change columns on every line, totals included
        if ws[f"C{r}"].value is not None:
            ws[f"E{r}"] = f"=C{r}-D{r}"
            ws[f"F{r}"] = f'=IF(D{r}=0,"",(C{r}-D{r})/ABS(D{r}))'
            ws[f"H{r}"] = f"=C{r}-G{r}"
            for col in "EFH":
                ws[f"{col}{r}"].font = Font(bold=bool(ws[f"C{r}"].font.bold))
    fmt(ws, hdr + 1, last, [3, 4, 5, 7, 8, 9, 10], MONEY)
    fmt(ws, hdr + 1, last, [6], PCT)
    for r in acct_rows:
        for c in range(1, 13):
            ws.cell(row=r, column=c).border = BOX
    ws.conditional_formatting.add(f"K{hdr + 1}:K{last}", FormulaRule(formula=[f'K{hdr + 1}="Explain"'], fill=PatternFill("solid", fgColor=YELLOW), font=Font(bold=True)))
    r = last + 2
    tb_ni = -con.sql(f"select sum(ending_balance) from netsuite_reports.trial_balance_monthly where period = '{period}' and statement = 'PL'").fetchall()[0][0]
    ws.cell(row=r, column=2, value="Check: YTD net income vs trial balance (must be 0)").font = Font(italic=True)
    ws[f"I{r}"] = f"=I{at['NET INCOME (LOSS)']}-{round(tb_ni, 2)}"
    ws[f"I{r}"].number_format, ws[f"I{r}"].font = MONEY, Font(bold=True)
    ws.freeze_panes = f"C{hdr + 1}"


def build_pl_by_department(wb, con, period, measure):
    """Statement rows x departments (by department id, grouped R&D / S&M / G&A with subtotals), plus total and TB check."""
    label_txt = "Current Month" if measure == "current_month" else "YTD"
    ws = wb.create_sheet(f"P&L by Department - {'Month' if measure == 'current_month' else 'YTD'}")
    data = con.sql(f"""select account, department_category, department_id, department, {measure} as amt
                       from recon.pl_by_department""").fetchall()
    accounts = con.sql("""select account, account_name, account_type from netsuite_reports.chart_of_accounts
                          where statement = 'PL' order by account""").fetchall()
    tb = dict(con.sql(f"""select account, {'ending_balance - beginning_balance' if measure == 'current_month' else 'ending_balance'}
                          from netsuite_reports.trial_balance_monthly where period = '{period}' and statement = 'PL'""").fetchall())
    depts = sorted({(cat, did, d) for _, cat, did, d, _ in data}, key=lambda x: (x[1] == "", x[1]))
    order = ["R&D", "S&M", "G&A", "Unmapped", ""]
    amounts = {}
    for a, cat, did, d, amt in data:
        amounts[(a, did)] = amounts.get((a, did), 0) + float(amt)

    cols, col_of, cat_cols, c = [], {}, {}, 3            # build the column plan
    for cat in order:
        members = [x for x in depts if x[0] == cat]
        if not members:
            continue
        first = c
        for _, did, d in members:
            cols.append((get_column_letter(c), f"{did} {d}".strip() if did else d, "dept", did))
            col_of[did] = get_column_letter(c)
            c += 1
        if cat in ("R&D", "S&M", "G&A"):
            cols.append((get_column_letter(c), f"Total {cat}", "cat", (get_column_letter(first), get_column_letter(c - 1))))
            cat_cols[cat] = get_column_letter(c)
            c += 1
    total_col = get_column_letter(c)
    tb_col = get_column_letter(c + 1)
    chk_col = get_column_letter(c + 2)
    ncols = c + 2

    title(ws, f"Curiosity AI, Inc. - P&L by Department - {label_txt} {period}", min(ncols, 14),
          "Departments in department-id order, grouped R&D / S&M / G&A. Revenue, other income and tax carry no department.")
    hdr = 4
    labels = ["Account", "Description"] + [h for _, h, _, _ in cols] + ["Total", "Per Trial Balance", "Check"]
    header(ws, hdr, labels, [10, 44] + [15] * (len(cols) + 3))
    for col, h, kind, _ in cols:
        if kind == "cat":
            ws[f"{col}{hdr}"].fill = PatternFill("solid", fgColor=NAVY)
            ws[f"{col}{hdr}"].font = Font(bold=True, color="FFFFFF")
    ws.row_dimensions[hdr].height = 60

    def fill(r, a, sign):
        for col, _, kind, ref in cols:
            if kind == "dept":
                v = amounts.get((a, ref))
                if v:
                    ws[f"{col}{r}"] = sign * v
            else:
                ws[f"{col}{r}"] = f"=SUM({ref[0]}{r}:{ref[1]}{r})"
        dept_cols = [col for col, _, kind, _ in cols if kind == "dept"]
        ws[f"{total_col}{r}"] = "=" + "+".join(f"{x}{r}" for x in dept_cols)
        ws[f"{tb_col}{r}"] = sign * float(tb.get(a) or 0)
        ws[f"{chk_col}{r}"] = f"={total_col}{r}-{tb_col}{r}"

    num_cols = [col for col, _, _, _ in cols] + [total_col, tb_col, chk_col]
    last, at, acct_rows = write_pl_statement(ws, hdr, accounts, num_cols, fill, ncols)
    fmt(ws, hdr + 1, last, range(3, ncols + 1), MONEY)
    for r in acct_rows:
        for cc in range(1, ncols + 1):
            ws.cell(row=r, column=cc).border = BOX
    for cat, col in cat_cols.items():
        for r in range(hdr + 1, last + 1):
            ws[f"{col}{r}"].font = Font(bold=True)
    ws.conditional_formatting.add(f"{chk_col}{hdr + 1}:{chk_col}{last}",
                                  FormulaRule(formula=[f"ABS({chk_col}{hdr + 1})>=0.01"], fill=PatternFill("solid", fgColor=RED), font=Font(color=RED_FONT, bold=True)))
    ws.freeze_panes = f"C{hdr + 1}"


# ------------------------------------------------------------------ consolidation from the account recon runs

CURRENT_ASSETS = {"1000", "1010", "1100", "1200", "1250", "1300", "1400", "1450", "1500", "1600"}
CURRENT_LIABS = {"2000", "2010", "2100", "2110", "2115", "2120", "2130", "2150", "2200", "2250", "2300", "2350", "2400"}


def face_path(out, tab):
    import re
    return os.path.join(out, "faces", re.sub(r"[^a-z0-9]+", "-", tab.lower()).strip("-") + ".json")


def write_face(con, out, tab, model, close, link):
    """What one account recon run hands to the Balance Sheet consolidation: the face of its recon + its sheet link."""
    import json
    accts = [r[0] for r in con.sql(f"select distinct account from recon.{model}").fetchall()]
    rows = con.sql(f"""select s.account, s.account_name, c.account_type, s.gl_balance, s.balance_per_source, s.difference,
                              s.reconciling_items, s.unexplained, s.status
                       from recon.recon_status s join netsuite_reports.chart_of_accounts c using (account)
                       where s.account in ({','.join("'" + x + "'" for x in accts)}) order by s.account""").fetchall()
    keys = ["account", "name", "type", "gl", "per_recon", "difference", "items", "unexplained", "status"]
    face = {"tab": tab, "close": close, "url": link, "accounts": [dict(zip(keys, r)) for r in rows]}
    os.makedirs(os.path.dirname(face_path(out, tab)), exist_ok=True)
    json.dump(face, open(face_path(out, tab), "w"), indent=1, default=float)


def build_balance_sheet(ws, close, faces, net_income):
    """Single-tab balance sheet: one line per account, taken from that account's recon run (its face + sheet link)."""
    period = close[:7]
    title(ws, f"Curiosity AI, Inc. - Balance Sheet Reconciliation {period}", 12,
          "Each line comes from that account's reconciliation run (Recon <account>); open the account recon from the link. "
          "Liabilities and equity shown as positive amounts.")
    for r, (label, val, f) in enumerate([("Balance sheet date", date.fromisoformat(close), DATE),
                                         ("Unexplained difference threshold", 1000, MONEY)], start=3):
        ws.cell(row=r, column=1, value=label).font = Font(bold=True)
        c = ws.cell(row=r, column=3, value=val)
        c.number_format = f
    for r, label in enumerate(["Prepared by", "Date prepared", "Reviewed by", "Date reviewed"], start=3):
        ws.cell(row=r, column=8, value=label).font = Font(bold=True)
        ws.cell(row=r, column=9).fill = PatternFill("solid", fgColor=INPUT)
        ws.cell(row=r, column=9).border = BOX

    lines = {}
    for face in faces:
        for acct in face["accounts"]:
            lines[acct["account"]] = (acct, face["tab"], face.get("url"))
    hdr = 9
    header(ws, hdr, ["Account", "Description", "GL Balance", "Per Account Recon", "Difference", "Reconciling Items",
                     "Unexplained", "Status", "Account Recon", "Preparer", "Reviewer", "Comments"],
           [10, 44, 18, 18, 18, 18, 16, 34, 26, 14, 14, 40])
    by_type = lambda t: sorted(a for a, (x, _, _) in lines.items() if x["type"] in t)  # noqa: E731
    assets, liabs, equity = by_type(("Asset", "Contra-Asset")), by_type(("Liability",)), by_type(("Equity",))
    layout = [
        ("ASSETS", 1, [("Current assets", [a for a in assets if a in CURRENT_ASSETS]),
                       ("Non-current assets", [a for a in assets if a not in CURRENT_ASSETS])], "TOTAL ASSETS"),
        ("LIABILITIES", -1, [("Current liabilities", [a for a in liabs if a in CURRENT_LIABS]),
                             ("Non-current liabilities", [a for a in liabs if a not in CURRENT_LIABS])], "TOTAL LIABILITIES"),
        ("EQUITY", -1, [("Shareholders' equity", equity)], "TOTAL EQUITY"),
    ]
    account_rows, totals, r = [], {}, hdr

    # Statement style: every label in the Description column, hierarchy shown by indent and bold.
    #   ASSETS (bold)  >  Current assets (bold, indent 1)  >  account lines (indent 2)
    #   Total current assets (bold, indent 1)  >  TOTAL ASSETS (bold, double underline)
    def label(r, text, indent=0, bold=False, italic=False):
        c = ws.cell(row=r, column=2, value=text)
        c.font, c.alignment = Font(bold=bold, italic=italic), Alignment(indent=indent)

    def total(r, text, rows, level):
        label(r, text, indent=1 if level == 1 else 0, bold=True)
        for col in "CDEFG":
            c = ws[f"{col}{r}"]
            c.value = ("=" + "+".join(f"{col}{x}" for x in rows)) if rows else 0
            c.font = Font(bold=True)
            c.border = Border(top=Side(style="thin"), bottom=Side(style="double" if level == 0 else "thin"))

    for heading_text, sign, groups, total_label in layout:
        r += 1
        label(r, heading_text, bold=True)
        for col in range(1, 13):
            ws.cell(row=r, column=col).border = Border(bottom=Side(style="medium", color=NAVY))
        group_totals = []
        for group, accts in groups:
            r += 1
            label(r, group, indent=1, bold=True)
            rows = []
            for a in accts:
                r += 1
                x, tab, url = lines[a]
                ws.cell(row=r, column=1, value=a)
                label(r, x["name"], indent=2)
                for col, k in zip("CDEFG", ["gl", "per_recon", "difference", "items", "unexplained"]):
                    ws[f"{col}{r}"] = sign * float(x[k])
                ws[f"H{r}"] = x["status"]
                if url:
                    ws[f"I{r}"] = f'=HYPERLINK("{url}","{tab}")'
                    ws[f"I{r}"].font = Font(color="0563C1", underline="single")
                else:
                    ws[f"I{r}"] = tab
                for col in (10, 11, 12):
                    ws.cell(row=r, column=col).fill = PatternFill("solid", fgColor=INPUT)
                for col in range(1, 13):
                    ws.cell(row=r, column=col).border = BOX
                rows.append(r)
                account_rows.append(r)
            if heading_text == "EQUITY":
                r += 1
                label(r, "Current-year net income (P&L year to date)", indent=2)
                ws[f"C{r}"] = net_income
                ws[f"D{r}"] = f"=C{r}"
                ws[f"E{r}"], ws[f"F{r}"], ws[f"G{r}"] = 0, 0, 0
                ws[f"H{r}"] = "P&L year to date per trial balance (see P&L - Consolidated)"
                rows.append(r)
            r += 1
            total(r, f"Total {group.lower()}", rows, 1)
            group_totals.append(r)
        r += 1
        total(r, total_label, group_totals, 0)
        totals[heading_text] = r
        r += 1
    r += 1
    total(r, "TOTAL LIABILITIES & EQUITY", [totals["LIABILITIES"], totals["EQUITY"]], 0)
    tle = r
    r += 1
    label(r, "Check: total assets - total liabilities & equity (must be 0)", italic=True)
    ws[f"C{r}"] = f"=C{totals['ASSETS']}-C{tle}"
    ws[f"C{r}"].font = Font(bold=True)
    last = r
    fmt(ws, hdr + 1, last, range(3, 8), MONEY)
    status_colors(ws, f"H{hdr + 1}:H{last}", f"H{hdr + 1}")

    r = last + 2
    section(ws, r, "Close scorecard", 12)
    for label, formula, nf in [
        ("Accounts reconciled", f'=COUNTIF(H{hdr + 1}:H{last},"Reconciled")', "0"),
        ("Accounts with reconciling items to review / adjust", f'=COUNTIF(H{hdr + 1}:H{last},"Reconciling*")', "0"),
        ("Accounts with unexplained differences over threshold", f'=COUNTIF(H{hdr + 1}:H{last},"Unexplained*")', "0"),
        ("Accounts with no recon run", f'=COUNTIF(H{hdr + 1}:H{last},"Missing*")', "0"),
    ]:
        r += 1
        ws.cell(row=r, column=1, value=label)
        ws.merge_cells(start_row=r, start_column=1, end_row=r, end_column=2)
        c = ws.cell(row=r, column=3, value=formula)
        c.font, c.number_format = Font(bold=True), nf
    ws.freeze_panes = f"C{hdr + 1}"


PL = "P&L"
BS = "Balance Sheet"
FULL = "All accounts"


def choices() -> list[str]:
    return [tab for _, tab in RECONS] + [PL]


def last_month_end() -> str:
    first = date.today().replace(day=1)
    from datetime import timedelta
    return (first - timedelta(days=1)).isoformat()


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--close", default=os.environ.get("CLOSE_DATE") or None, help="month-end YYYY-MM-DD (default: last month-end)")
    ap.add_argument("--db", default=os.path.join(ROOT, "warehouse", "curiosity.duckdb"))
    ap.add_argument("--out", default=os.path.join(ROOT, "ci", "out"))
    ap.add_argument("--only", default=FULL, help="one account tab (e.g. '1100 AR'), 'Balance Sheet', 'P&L', or 'All accounts'")
    ap.add_argument("--list", action="store_true", help="print the account choices as JSON and exit")
    ap.add_argument("--matrix", help="print the GitHub Actions job list (JSON) for an account choice and exit")
    ap.add_argument("--upload", action="store_true")
    a = ap.parse_args()
    if a.list:
        import json
        print(json.dumps(choices()))
        return
    if a.matrix:
        import json
        print(json.dumps(choices() + [FULL] if a.matrix == FULL else [a.matrix]))
        return
    if a.only not in choices() + [FULL, BS]:
        sys.exit(f"--only must be one of: {', '.join(choices() + [BS, FULL])}")
    a.close = a.close or last_month_end()
    period = a.close[:7]
    con = duckdb.connect(a.db, read_only=True)

    full, pl, bs = a.only == FULL, a.only == PL, a.only == BS
    os.makedirs(a.out, exist_ok=True)
    sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

    if pl:
        wb = Workbook()
        build_pl(wb, con, period)
        build_pl_by_department(wb, con, period, "current_month")
        build_pl_by_department(wb, con, period, "ytd")
        build_tb(wb, con, period)
        build_tieout(wb, con)
        name = f"P&L - Consolidated {period}"
    elif bs:
        # Consolidate from the account recon runs (their faces); any account without a run is filled from the warehouse.
        import json
        faces = []
        for model, tab in RECONS:
            fp = face_path(a.out, tab)
            if not os.path.exists(fp):
                write_face(con, a.out, tab, model, a.close, None)
                fp = face_path(a.out, tab)
            faces.append(json.load(open(fp)))
        wb = Workbook()
        ni = -con.sql(f"select sum(ending_balance) from netsuite_reports.trial_balance_monthly where period = '{period}' and statement = 'PL'").fetchall()[0][0]
        build_balance_sheet(wb.active, a.close, faces, round(ni, 2))
        wb.active.title = "Balance Sheet"
        name = f"Balance Sheet - Consolidated {period}"
    elif a.only in dict((t, m) for m, t in RECONS):
        # one account: just its reconciliation tab (GL balance straight from the trial balance)
        wb = Workbook()
        wb.remove(wb.active)
        model = dict((t, m) for m, t in RECONS)[a.only]
        build_recon_tab(wb, con, model, a.only, [])
        name = f"{a.only} - Reconciliation {period}"
    else:
        wb = Workbook()
        summary = wb.active
        summary.title = SUM
        tb_total = build_tb(wb, con, period)
        flux_last = build_flux(wb, con) if full or pl else None
        tie_last = build_tieout(wb, con) if full or pl else None
        links, item_refs = {}, []
        for model, tab in RECONS:
            if full or a.only == tab:
                rows, items = build_recon_tab(wb, con, model, tab, [])
                for acct, row in rows.items():
                    links[acct] = (tab, row)
                item_refs += [(tab, rr, acct) for rr, acct in items]
        if full:
            build_ajes(wb, item_refs)
        cc_last = build_checks(wb, con) if full else None
        heading = None if full else f"Curiosity AI, Inc. - {a.only} - {period}"
        build_summary(summary, a.close, links, tb_total, flux_last, tie_last, cc_last, con, heading=heading, only_linked=not full)
        # Drive sorts names digits-first: account sheets (by number), then Balance Sheet, then P&L consolidated
        name = f"Month-End Close - Consolidated {period}" if full else f"{a.only} - Reconciliation {period}"
        if pl:
            name = f"P&L - Consolidated {period}"

    path = os.path.join(a.out, name + ".xlsx")
    wb.save(path)
    print(f"Workbook: {path}")

    link = None
    if a.upload:
        from drive import RECON, arrange, upload
        link = upload(path, RECON + [period], name)
        print(f"Google Drive: {link}")
        arrange(RECON + [period])            # 1000 ... 3100, then Balance Sheet, then P&L
        if os.environ.get("GITHUB_STEP_SUMMARY"):
            with open(os.environ["GITHUB_STEP_SUMMARY"], "a") as f:
                f.write(f"\n### {name}\n\n[Open in Google Sheets]({link})\n")
    model = dict((t, m) for m, t in RECONS).get(a.only)
    if model:
        write_face(con, a.out, a.only, model, a.close, link)      # handed to the Balance Sheet consolidation


if __name__ == "__main__":
    main()
