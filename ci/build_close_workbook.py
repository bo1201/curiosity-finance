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


def status_formula(diff, unexpl):
    return (f'=IF(ABS({diff})<=1,"Reconciled",IF(ABS({unexpl})<={THRESH},'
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


def build_recon_tab(wb, con, model, tab, accounts):
    """Returns {account: row} of the summary block for the Close Summary links."""
    ws = wb.create_sheet(tab)
    rows = con.sql(f"select * from recon.{model} order by section, account, key, item_date, reference").df()
    head = open(os.path.join(ROOT, "dbt", "models", "recon", model + ".sql")).read().splitlines()[0].lstrip("- ")
    title(ws, f"{tab} - account reconciliation", 8, head)

    accts = sorted(set(rows.account) | set(a for a in accounts))
    header(ws, 4, ["Account", "Account Name", "GL Balance", "Balance per Source", "Difference (GL - Source)",
                   "Reconciling Items", "Unexplained", "Status"], [12, 34, 18, 18, 18, 18, 16, 30])
    summary_rows = {a: 5 + i for i, a in enumerate(accts)}
    r = 5 + len(accts) + 2

    def table(name, df, cols, labels, money_col):
        nonlocal r
        section(ws, r, name, len(labels))
        r += 1
        header(ws, r, labels)
        first = r + 1
        for _, row in df.iterrows():
            r += 1
            for c, col in enumerate(cols, start=1):
                v = row[col]
                if hasattr(v, "item"):
                    v = v.item()
                if v is not None and v == v:          # skip NaN / NaT
                    ws.cell(row=r, column=c, value=v.date() if hasattr(v, "date") and not isinstance(v, date) else v)
        last = max(r, first - 1)
        if df.empty:
            r += 1
            ws.cell(row=r, column=1, value="(none)").font = Font(italic=True, color="595959")
            last = first - 1
        else:
            box(ws, first, last, len(labels))
            fmt(ws, first, last, [money_col], MONEY)
        r += 2
        return first, last

    items = rows[rows.section == "ITEM"]
    notes = rows[rows.section == "NOTE"]
    src = rows[rows.section == "SOURCE"]
    i1, i2 = table("Reconciling items (effect on GL - source)", items,
                   ["account", "item_type", "key", "reference", "description", "amount"],
                   ["Account", "Item Type", "Key", "Reference", "Description", "Amount", "Proposed Adjustment / Owner"], 6)
    for rr in range(i1, i2 + 1):
        ws.cell(row=rr, column=7).fill = PatternFill("solid", fgColor=INPUT)
    if not notes.empty:
        table("Reviewer notes (do not change the balance)", notes,
              ["account", "item_type", "key", "reference", "description", "amount"],
              ["Account", "Finding", "Key", "Reference", "Description", "Amount"], 6)
    s1, s2 = table("Support detail (balance per source)", src,
                   ["account", "key", "item_date", "reference", "description", "detail", "amount"],
                   ["Account", "Key / Party", "Date", "Reference", "Description", "Detail", "Amount"], 7)
    fmt(ws, s1, s2, [3], DATE)
    for c, w in zip("ABCDEFG", [12, 34, 18, 18, 52, 30, 18]):
        ws.column_dimensions[c].width = max(ws.column_dimensions[c].width or 0, w)

    names = dict(con.sql("select account, account_name from netsuite_reports.chart_of_accounts").fetchall())
    for a, row in summary_rows.items():
        ws.cell(row=row, column=1, value=a)
        ws.cell(row=row, column=2, value=names.get(a, ""))
        ws[f"C{row}"] = f"=SUMIFS('{TB}'!$I:$I,'{TB}'!$A:$A,A{row})"
        ws[f"D{row}"] = f"=SUMIFS($G${s1}:$G${max(s2, s1)},$A${s1}:$A${max(s2, s1)},A{row})" if s2 >= s1 else "=0"
        ws[f"E{row}"] = f"=C{row}-D{row}"
        ws[f"F{row}"] = f"=SUMIFS($F${i1}:$F${max(i2, i1)},$A${i1}:$A${max(i2, i1)},A{row})" if i2 >= i1 else "=0"
        ws[f"G{row}"] = f"=E{row}-F{row}"
        ws[f"H{row}"] = status_formula(f"E{row}", f"G{row}")
    last_sum = 4 + len(accts)
    fmt(ws, 5, last_sum, range(3, 8), MONEY)
    box(ws, 5, last_sum, 8)
    status_colors(ws, f"H5:H{last_sum}", "H5")
    ws.freeze_panes = "A5"
    item_rows = [(rr, ws.cell(row=rr, column=1).value) for rr in range(i1, i2 + 1)] if i2 >= i1 else []
    return summary_rows, item_rows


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
    header(ws, 3, ["AJE #", "Recon Tab", "Account", "Item Type", "Key", "Description", "Debit", "Credit", "Offset Account", "Approve? (Y/N)"],
           [9, 24, 10, 34, 26, 60, 16, 16, 16, 14])
    r = 3
    for n, (tab, row, acct) in enumerate(item_refs, start=1):
        r += 1
        ws.cell(row=r, column=1, value=f"AJE-{n:03d}")
        ws.cell(row=r, column=2, value=tab)
        ws[f"C{r}"] = f"={q(tab)}!A{row}"
        ws[f"D{r}"] = f"={q(tab)}!B{row}"
        ws[f"E{r}"] = f"={q(tab)}!C{row}"
        ws[f"F{r}"] = f"={q(tab)}!E{row}"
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
    section(ws, hdr - 1, "Balance sheet reconciliations", 12)
    header(ws, hdr, ["Account", "Account Name", "GL Balance", "Balance per Source", "Difference", "Reconciling Items",
                     "Unexplained", "Status", "Recon Tab", "Preparer", "Reviewer", "Comments"],
           [10, 40, 18, 18, 18, 18, 16, 32, 24, 14, 14, 40])
    names = dict(con.sql("select account, account_name from netsuite_reports.chart_of_accounts").fetchall())
    bs = [a for (a,) in con.sql("select account from netsuite_reports.trial_balance_monthly where period = '" + close[:7] + "' and statement = 'BS' order by account").fetchall()]
    if only_linked:
        bs = [a for a in bs if a in links]
    r = hdr
    for a in bs:
        r += 1
        ws.cell(row=r, column=1, value=a)
        ws.cell(row=r, column=2, value=names.get(a, ""))
        if a in links:
            tab, row = links[a]
            ref = lambda col: f"={q(tab)}!{col}{row}"  # noqa: E731
            for col, src in zip("CDEFGH", "CDEFGH"):
                ws[f"{col}{r}"] = ref(src)
            ws.cell(row=r, column=9, value=tab)
        else:
            ws[f"C{r}"] = f"=SUMIFS('{TB}'!$I:$I,'{TB}'!$A:$A,A{r})"
            ws.cell(row=r, column=8, value="No reconciliation")
        for col in (10, 11, 12):
            ws.cell(row=r, column=col).fill = PatternFill("solid", fgColor=INPUT)
    last = r
    if last > hdr:
        fmt(ws, hdr + 1, last, range(3, 8), MONEY)
        box(ws, hdr + 1, last, 12)
        status_colors(ws, f"H{hdr + 1}:H{last}", f"H{hdr + 1}")
    else:
        r += 1
        ws.cell(row=r, column=1, value="(no balance sheet accounts in this workbook - see the P&L tabs)").font = Font(italic=True, color="595959")
        last = r

    r = last + 2
    section(ws, r, "Close scorecard", 12)
    score = []
    if last > hdr:
        score += [
            ("Accounts reconciled", f'=COUNTIF(H{hdr + 1}:H{last},"Reconciled")'),
            ("Accounts with reconciling items to review / adjust", f'=COUNTIF(H{hdr + 1}:H{last},"Reconciling*")'),
            ("Accounts with unexplained differences over threshold", f'=COUNTIF(H{hdr + 1}:H{last},"Unexplained*")'),
            ("Total reconciling items (GL - source)", f"=SUM(F{hdr + 1}:F{last})"),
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
    wb = Workbook()
    summary = wb.active
    summary.title = SUM
    tb_total = build_tb(wb, con, period)
    flux_last = build_flux(wb, con) if full or pl else None
    tie_last = build_tieout(wb, con) if full or pl else None
    links, item_refs = {}, []
    for model, tab in RECONS:
        if full or bs or a.only == tab:
            rows, items = build_recon_tab(wb, con, model, tab, [])
            for acct, row in rows.items():
                links[acct] = (tab, row)
            item_refs += [(tab, rr, acct) for rr, acct in items]
    if full or bs:
        build_ajes(wb, item_refs)
    cc_last = build_checks(wb, con) if full or bs else None
    heading = (None if full else f"Curiosity AI, Inc. - Balance Sheet Reconciliation {period}" if bs
               else f"Curiosity AI, Inc. - {a.only} - {period}")
    build_summary(summary, a.close, links, tb_total, flux_last, tie_last, cc_last, con, heading=heading,
                  only_linked=not (full or bs))

    os.makedirs(a.out, exist_ok=True)
    # Drive sorts names digits-first: account sheets (by number), then Balance Sheet, then P&L consolidated
    name = f"Month-End Close - Consolidated {period}" if full else f"{a.only} - Reconciliation {period}"
    if pl:
        name = f"P&L - Consolidated {period}"
    if bs:
        name = f"Balance Sheet - Consolidated {period}"
    path = os.path.join(a.out, name + ".xlsx")
    wb.save(path)
    print(f"Workbook: {path}")

    if a.upload:
        sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
        from drive import RECON, upload
        link = upload(path, RECON + [period], name)
        print(f"Google Drive: {link}")
        if os.environ.get("GITHUB_STEP_SUMMARY"):
            with open(os.environ["GITHUB_STEP_SUMMARY"], "a") as f:
                f.write(f"\n### {name}\n\n[Open in Google Sheets]({link})\n")


if __name__ == "__main__":
    main()
