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
import re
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
    ("recon_1900_2900_intercompany", "1900-2900 Intercompany"),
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


AGING = [("Current", "Current"), ("1-30", "1-30 Days"), ("31-60", "31-60 Days"),
         ("61-90", "61-90 Days"), ("91-120", "91-120 Days"), ("Over 120", "Over 120 Days")]
BREAKS = ("In GL, not in support", "In support, not in GL", "GL and support differ")
ROLL_LABELS = {
    "Billing": "Invoices billed", "CashReceipts": "Cash receipts", "AP": "Vendor bills", "AP Payment": "Vendor payments",
    "Accrual": "Accruals and reversals", "RevRec": "Revenue recognition", "Recurring": "Recurring entries (amortization / depreciation)",
    "Manual": "Manual journal entries", "Payroll": "Payroll", "Bank": "Bank entries", "Investments": "Investment activity",
    "Inventory": "Inventory relief (shipments)", "Ramp": "Ramp card sync", "Opening Balance": "Opening balance entry",
}
PASS, FAIL = "✅ Pass", "❌ Fail"


def _val(v):
    if hasattr(v, "item"):
        v = v.item()
    if v is None or v != v:
        return None
    return v.date() if hasattr(v, "date") and callable(v.date) and not isinstance(v, date) else v


def checks_for(con, accts):
    """Control checks whose catalog 'account' covers any of these accounts (e.g. '1100 / 2200', '2100-2130', 'All')."""
    out = []
    for cid, acct, control, what in con.sql("select check_id, account, control, what_it_tests from close_support.control_checks_catalog order by check_id").fetchall():
        nums = set(re.findall(r"\d{4}", acct or ""))
        for lo, hi in re.findall(r"(\d{4})-(\d{4})", acct or ""):
            nums |= {a for a in accts if lo <= a <= hi}
        if (acct or "").strip() == "All" or nums & set(accts):
            out.append((cid, acct, control, what))
    return out


def check_rows(con, cid, ledger_wide=False, accts=()):
    """Exception rows of one check (dbt store_failures tables cc_<id>, cc_<id>_2 ...). None = not run.
    Ledger-wide checks (catalog account 'All') keep only exceptions whose journal entry posts to these accounts;
    returns ('skip', None) when the exceptions can't be tied to an account."""
    have = {t for (t,) in con.sql("select table_name from information_schema.tables where table_schema = 'control_check_results'").fetchall()}
    base = "cc_" + cid.lower().replace("-", "_")
    tables = sorted(t for t in have if t == base or t.startswith(base + "_"))
    if not tables:
        return None, None
    cols, rows = None, []
    for t in tables:
        df = con.sql(f"select * from control_check_results.{t}").df()
        if ledger_wide:
            if "je_id" not in df.columns:
                return "skip", None
            touching = {j for (j,) in con.sql("select distinct je_id from netsuite_reports.journal_entries where account in ("
                                              + ",".join(f"'{x}'" for x in accts) + ")").fetchall()}
            df = df[df.je_id.isin(touching)]
            if df.empty:
                return "skip", None       # nothing flagged posts to this account - not relevant to this recon
        cols = cols or list(df.columns)
        rows += [[_val(x) for x in r] for r in df.itertuples(index=False)]
    return cols, rows


_PLAN = None


def get_plan(con):
    global _PLAN
    if _PLAN is None:
        import adjustments
        _PLAN = adjustments.Plan(con, RECONS)
    return _PLAN


def _link(cell, sheet, row, text):
    from openpyxl.worksheet.hyperlink import Hyperlink
    cell.value = text
    cell.hyperlink = Hyperlink(ref=cell.coordinate, location=f"{q(sheet)}!A{row}", display=text)
    cell.font = Font(color="0563C1", underline="single", bold=True)


def _note(cell, text):
    cell.value = text
    cell.font = Font(italic=True, color="595959")
    cell.alignment = Alignment(wrap_text=True, vertical="top")


def build_proposed_jes(wb, con, code, tab, F, accts, face_items, check_rows_info, chk, names):
    """'<acct> Proposed JEs': one draft adjusting entry per reconciling item / control-check exception that needs one.
    Item entries are formulas on the face's item amounts; reconciling items and exception rows link to their entry."""
    import adjustments
    plan = get_plan(con)
    je_name = f"{code} Proposed JEs"
    je = wb.create_sheet(je_name)
    names = dict(names, **adjustments.NEW_ACCOUNTS)
    title(je, f"{je_name} - proposed adjusting journal entries ({CLOSE_DATE_SQL})", 9,
          "Draft entries for review and approval. Amounts for reconciling items are linked to the face; each reconciling item "
          "and control-check exception links here.")
    header(je, 3, ["AJE #", "Date", "Account", "Account Name", "Debit", "Credit", "Description", "Source", "Approved (Y/N)"],
           [16, 12, 10, 40, 16, 16, 70, 44, 12])
    close = date.fromisoformat(CLOSE_DATE_SQL)
    state = {"r": 3}
    first_row = {}

    def entry(aje, lines, memo, source):
        """lines: (account, debit, credit) - formulas or numbers."""
        if aje in first_row:
            return
        r = state["r"] + 1
        first_row[aje] = r
        for acct, dr, cr in lines:
            je.cell(row=r, column=1, value=aje).font = Font(bold=True)
            je.cell(row=r, column=2, value=close).number_format = DATE
            je.cell(row=r, column=3, value=acct)
            je.cell(row=r, column=4, value=names.get(acct, ""))
            je.cell(row=r, column=5, value=dr).number_format = MONEY
            je.cell(row=r, column=6, value=cr).number_format = MONEY
            je.cell(row=r, column=7, value=memo).alignment = Alignment(wrap_text=True, vertical="top")
            je.cell(row=r, column=8, value=source).alignment = Alignment(wrap_text=True, vertical="top")
            je.cell(row=r, column=9).fill = PatternFill("solid", fgColor=INPUT)
            for c in range(1, 10):
                je.cell(row=r, column=c).border = BOX
            r += 1
        state["r"] = r                      # leaves a blank row between entries

    # ---- entries for reconciling items (amounts linked to the face)
    by_aje = {}
    for row, it in face_items:
        d = plan.get(it)
        if d and d["kind"] == "entry":
            by_aje.setdefault(d["aje"], []).append((row, it, d))
    for aje, members in sorted(by_aje.items()):
        row, it, d = members[0]
        x = "+".join(f"{F}!F{m[0]}" for m in members)
        src = "Reconciling item: " + ", ".join(f"{m[1]['item_type']} - {m[1]['key']}" for m in members)[:240]
        if d.get("lines"):
            lines = [(acct, round(max(amt, 0), 2) or None, round(max(-amt, 0), 2) or None) for acct, amt in d["lines"] if abs(amt) >= 0.005]
        else:
            lines = [(it["account"], f"=MAX(-({x}),0)", f"=MAX({x},0)"), (d["offset"], f"=MAX({x},0)", f"=MAX(-({x}),0)")]
        entry(aje, lines, d["memo"], src)

    # ---- entries for control-check exceptions (owned by the first balance sheet account the check covers)
    check_dec = {}
    n = 0
    for cid, acct, cols, exc, sheet_rows, je_col in check_rows_info:
        ents, per_row = adjustments.check_entries(cid, cols, exc, con)
        owner = min([x for x in re.findall(r"\d{4}", acct or "") if x < "4000"] or [accts[0]])
        ids = []
        for e in ents:
            if owner in accts:
                n += 1
                aje = f"AJE-{owner}-C{n:02d}"
                entry(aje, [(acct_, round(max(amt, 0), 2) or None, round(max(-amt, 0), 2) or None) for acct_, amt in e["lines"] if abs(amt) >= 0.005],
                      e["memo"], f"Control check {cid}")
                ids.append(aje)
            else:
                ids.append(None)
        check_dec[cid] = (per_row, ids, owner)

    if not first_row:
        je.cell(row=4, column=1, value="No adjusting entries proposed for this reconciliation.").font = Font(italic=True, color="595959")
        state["r"] = 5
    r = state["r"] + 1
    je.cell(row=r, column=4, value="Total").font = Font(bold=True)
    for col in "EF":
        c = je[f"{col}{r}"]
        c.value, c.number_format, c.font = (f"=SUM({col}4:{col}{r - 1})" if first_row else 0), MONEY, Font(bold=True)
        c.border = Border(top=Side(style="thin"), bottom=Side(style="double"))
    je.cell(row=r + 1, column=4, value="Check: debits = credits (must be 0)").font = Font(italic=True)
    je[f"E{r + 1}"] = f"=E{r}-F{r}"
    je[f"E{r + 1}"].number_format = MONEY

    # ---- everything reviewed that needs no entry (or is booked elsewhere), with the reason
    reviewed = []
    for row, it in face_items:
        d = plan.get(it) or {"kind": "none", "memo": "Investigate"}
        if d["kind"] == "none" or (d["kind"] == "covered" and d["aje"] not in first_row):
            why = d["memo"] if d["kind"] == "none" else f"Booked as {d['aje']} in the {d['owner']} reconciliation"
            reviewed.append(("Reconciling item", f"{it['item_type']} - {it['key']}", it["amount"], why))
    for cid, acct, cols, exc, sheet_rows, je_col in check_rows_info:
        per_row, ids, owner = check_dec[cid]
        for i in range(len(sheet_rows)):
            d = per_row.get(i, {})
            if d.get("kind") == "none":
                reviewed.append((f"Control check {cid}", f"Exception {i + 1}", None, d["memo"]))
            elif d.get("kind") == "entry" and not ids[d["entry"]]:
                reviewed.append((f"Control check {cid}", f"Exception {i + 1}", None, f"Entry booked in the {owner} reconciliation"))
    rr = r + 4
    je.cell(row=rr, column=1, value="Items reviewed - no entry proposed here").font = Font(bold=True, size=12, color=NAVY)
    rr += 1
    for c_, lab in enumerate(["Source", "Item", "", "", "Amount", "", "Reason / Disposition", "", ""], start=1):
        cell = je.cell(row=rr, column=c_, value=lab or None)
        cell.fill, cell.font, cell.border = PatternFill("solid", fgColor=LIGHT), Font(bold=True), BOX
    if not reviewed:
        rr += 1
        je.cell(row=rr, column=1, value="(none)").font = Font(italic=True, color="595959")
    for src_, item_, amt_, why in reviewed:
        rr += 1
        je.cell(row=rr, column=1, value=src_)
        je.merge_cells(start_row=rr, start_column=2, end_row=rr, end_column=4)
        je.cell(row=rr, column=2, value=item_)
        if amt_ is not None:
            je.cell(row=rr, column=5, value=round(amt_, 2)).number_format = MONEY
        je.merge_cells(start_row=rr, start_column=7, end_row=rr, end_column=9)
        je.cell(row=rr, column=7, value=why).alignment = Alignment(wrap_text=True, vertical="top")
        for c_ in range(1, 10):
            je.cell(row=rr, column=c_).border = BOX
    je.freeze_panes = "A4"

    # ---- links: face reconciling items
    for row, it in face_items:
        d = plan.get(it) or {"kind": "none", "memo": "Investigate - no entry proposed"}
        cell = wb[tab].cell(row=row, column=7)
        if d["kind"] in ("entry", "covered") and d["aje"] in first_row:
            _link(cell, je_name, first_row[d["aje"]], d["aje"] + (" (same entry)" if d["kind"] == "covered" else ""))
        elif d["kind"] == "covered":
            _note(cell, f"{d['aje']} - booked in the {d['owner']} reconciliation")
        else:
            _note(cell, d["memo"])
    wb[tab].column_dimensions["G"].width = 44

    # ---- links: control-check exception rows
    for cid, acct, cols, exc, sheet_rows, je_col in check_rows_info:
        per_row, ids, owner = check_dec[cid]
        for i, sr in enumerate(sheet_rows):
            d = per_row.get(i, {"kind": "none", "memo": "Document the disposition"})
            cell = chk.cell(row=sr, column=je_col)
            if d["kind"] == "entry" and ids[d["entry"]]:
                _link(cell, je_name, first_row[ids[d["entry"]]], ids[d["entry"]])
            elif d["kind"] == "entry":
                _note(cell, f"Booked in the {owner} reconciliation")
            elif d["kind"] == "covered":
                _link(cell, je_name, 4, "Covered - see Proposed JEs")
            else:
                _note(cell, d["memo"])
            chk.column_dimensions[get_column_letter(je_col)].width = 46

def build_recon_tab(wb, con, model, tab, accounts):
    """Account reconciliation workbook tabs:

      <tab> (face)            roll-forward, control checks (pass / fail), reconciliation (GL vs schedule, reconciling
                              items, unexplained, status), reviewer notes
      <code> AR Aging         (AR) customer subtotals + invoices; days past due and aging buckets are formulas
      <code> Schedule         (others) vendor subtotals + support lines, GL by vendor and difference
      <code> Control Checks   exception detail behind every check on the face
    Returns ({account: summary row}, [(item row, account)]).
    """
    code = tab.split(" ")[0]
    ar = model == "recon_1100_accounts_receivable"
    rows = con.sql(f"select * from recon.{model} order by account, section, key, item_date, reference").df()
    head = open(os.path.join(ROOT, "dbt", "models", "recon", model + ".sql")).read().splitlines()[0].lstrip("- ")
    names = dict(con.sql("select account, account_name from netsuite_reports.chart_of_accounts").fetchall())
    gl_tb = dict(con.sql("select account, gl_balance from recon.recon_status").fetchall())
    accts = sorted(set(rows.account) | set(accounts))
    period = CLOSE_DATE_SQL[:7]
    acct_list = ",".join(f"'{x}'" for x in accts)
    begin = dict(con.sql(f"select account, beginning_balance from netsuite_reports.trial_balance_monthly where period = '{period}' and account in ({acct_list})").fetchall())
    activity = con.sql(f"""select account, source, round(sum(debit - credit), 2) from netsuite_reports.journal_entries
                           where period = '{period}' and account in ({acct_list}) group by 1, 2 order by 1, 2""").fetchall()
    src = rows[rows.section == "SOURCE"]
    glr = rows[rows.section == "GL"]

    face = wb.create_sheet(tab)
    F = q(tab)
    import schedules
    sched_name = (f"{code} AR Aging" if ar else f"{code} AP Aging" if model == "recon_2000_accounts_payable"
                  else f"{code} {schedules.SCHEDULES[model][0]}")
    sched = wb.create_sheet(sched_name)
    SCH = q(sched_name)
    chk_name = f"{code} Control Checks"
    chk = wb.create_sheet(chk_name)
    CHK = q(chk_name)

    # ================= supporting schedule tab - by the nature of the account
    #   AR / AP: aging; every other account: its standard support (bank rec, amortization schedule, accrual calc ...)
    import schedules
    if model in schedules.SCHEDULES:
        ctx = schedules.Ctx(con, date.fromisoformat(CLOSE_DATE_SQL), f"{F}!$H$2", rows,
                            {a: {k: float(x) for k, x in zip(glr[glr.account == a].key, glr[glr.account == a].amount)} for a in accts},
                            {a: float(gl_tb.get(a) or 0) for a in accts}, names)
        totals, diffs = schedules.SCHEDULES[model][1](sched, ctx, accts, SCH)
        sched_tot = {a: f"{SCH}!{c}" for a, c in totals.items()}
        vendor_diff = {k: f"{SCH}!{c}" for k, c in diffs.items()}
        sched.freeze_panes = "A4"
    else:
        #   AR / AP age by due date (days past due); every other account by days since the transaction date.
        by_due = model in ("recon_1100_accounts_receivable", "recon_2000_accounts_payable")
        days_label = "Days Past Due" if by_due else "Days Outstanding"
        title(sched, f"{sched_name} - {CLOSE_DATE_SQL}", 14,
              "Subtotal per customer / vendor (bold) with its lines below. Days, aging buckets, subtotals, totals and "
              "differences are formulas" + (" (age = days past due)." if by_due else " (age = days since the transaction date)."))
        widths = [44, 13, 13, 40, 12, 16, 15, 15, 15, 15, 15, 15, 16, 16]
        bounds = [(None, 0), (0, 30), (30, 60), (60, 90), (90, 120), (120, None)]
        sched_tot, vendor_diff = {}, {}
        r = 3
        for a in accts:
            s_a = src[src.account == a]
            gl_by = {k: float(v) for k, v in zip(glr[glr.account == a].key, glr[glr.account == a].amount)}
            matched = bool(gl_by) and model != "recon_1250_2200_contract_balances"
            keys = sorted(set(s_a.key.dropna()) | (set(gl_by) if matched else set()))
            r += 1
            sched.cell(row=r, column=1, value=f"Account {a} - {names.get(a, '')}").font = Font(bold=True, size=12, color=NAVY)
            r += 1
            labels = (["Customer / Invoice" if ar else "Vendor / Party / Reference", "Date", "Due Date", "Type" if ar else "Description",
                       days_label, "Total"] + [l for _, l in AGING] + (["Per GL", "Difference"] if matched else []))
            header(sched, r, labels, widths)
            ncol = len(labels)
            first = r + 1
            group_rows = []
            for k in keys:
                lines = s_a[s_a.key == k]
                r += 1
                gr = r
                sched.cell(row=gr, column=1, value=k).font = Font(bold=True)
                for c in range(1, ncol + 1):
                    sched.cell(row=gr, column=c).fill = PatternFill("solid", fgColor=LIGHT)
                for _, d in lines.iterrows():
                    r += 1
                    sched.row_dimensions[r].outline_level = 1
                    sched.cell(row=r, column=1, value=_val(d.reference)).alignment = Alignment(indent=2)
                    sched.cell(row=r, column=2, value=_val(d.item_date)).number_format = DATE
                    text = f"{d.description or ''} {d.detail or ''}"
                    m = re.search(r"[Dd]ue (\d{4}-\d{2}-\d{2})", text)
                    if m:
                        sched.cell(row=r, column=3, value=date.fromisoformat(m.group(1))).number_format = DATE
                    desc = (d.description or "").split(" ")[0].replace("_", " ").title() if ar else _val(d.description)
                    sched.cell(row=r, column=4, value=desc)
                    basis = "C" if by_due else "B"
                    sched[f"E{r}"] = f'=IF({basis}{r}="",0,{F}!$H$2-{basis}{r})'
                    sched[f"F{r}"] = _val(d.amount)
                    for col, (lo, hi) in zip("GHIJKL", bounds):
                        cond = (f"E{r}<={hi}" if lo is None else f"E{r}>{lo}" if hi is None else f"AND(E{r}>{lo},E{r}<={hi})")
                        sched[f"{col}{r}"] = f"=IF({cond},F{r},0)"
                for col in "FGHIJKL":
                    c = sched[f"{col}{gr}"]
                    c.value, c.font = (f"=SUM({col}{gr + 1}:{col}{r})" if r > gr else 0), Font(bold=True)
                if matched:
                    sched[f"M{gr}"] = gl_by.get(k, 0.0)
                    sched[f"N{gr}"] = f"=M{gr}-F{gr}"
                    sched[f"N{gr}"].font = Font(bold=True)
                    vendor_diff[(a, k)] = f"{SCH}!N{gr}"
                group_rows.append(gr)
            last = r
            r += 1
            tot = r
            sched.cell(row=tot, column=1, value="Total AR per aging" if ar else "Total per supporting schedule").font = Font(bold=True)
            for col in "FGHIJKL" + ("MN" if matched else ""):
                c = sched[f"{col}{tot}"]
                c.value = ("=" + "+".join(f"{col}{x}" for x in group_rows)) if group_rows else 0
                c.font, c.border = Font(bold=True), Border(top=Side(style="thin"), bottom=Side(style="double"))
            r += 1
            sched.cell(row=r, column=1, value="% of total").font = Font(italic=True)
            for col in "GHIJKL":
                sched[f"{col}{r}"] = f'=IF($F${tot}=0,"",{col}{tot}/$F${tot})'
                sched[f"{col}{r}"].number_format = PCT
            fmt(sched, first, tot, range(6, ncol + 1), MONEY)
            if last >= first:
                box(sched, first, last, ncol)
            sched_tot[a] = f"{SCH}!F{tot}"
            r += 2
        sched.sheet_properties.outlinePr.summaryBelow = False
        sched.freeze_panes = "B4"

    # ================= control check detail tab
    checks = checks_for(con, accts)
    title(chk, f"{chk_name} - exception detail ({CLOSE_DATE_SQL})", 8,
          "Every exception returned by the close control checks for this account. Each needs a disposition.")
    chk_ranges = {}
    check_rows_info = []
    r = 3
    shown = []
    for cid, acct, control, what in checks:
        cols, exc = check_rows(con, cid, (acct or "").strip() == "All", accts)
        if cols == "skip":
            continue                      # ledger-wide check that can't be tied to this account
        # multi-account checks: keep only the exception rows for the accounts on this reconciliation
        cat_accts = set(re.findall(r"\d{4}", acct or "")) | {x for lo, hi in re.findall(r"(\d{4})-(\d{4})", acct or "") for x in BS_ACCOUNTS if lo <= x <= hi}
        if exc and cols and "account" in cols and len({x for x in cat_accts if x < "4000"}) > 1:
            ai = list(cols).index("account")
            exc = [row for row in exc if str(row[ai]) in accts]
        shown.append(cid)
        if (acct or "").strip() == "All":
            what = f"{what} (only entries that post to account {', '.join(accts)})"
        r += 1
        c = chk.cell(row=r, column=1, value=f"{cid}  {control}")
        c.font = Font(bold=True, color="FFFFFF")
        for cc in range(1, 9):
            chk.cell(row=r, column=cc).fill = PatternFill("solid", fgColor=NAVY)
        r += 1
        chk.cell(row=r, column=1, value=what).alignment = Alignment(wrap_text=True)
        chk.merge_cells(start_row=r, start_column=1, end_row=r, end_column=8)
        chk.row_dimensions[r].height = 30
        if cols is None:
            r += 1
            chk.cell(row=r, column=1, value="(check not run in this build)").font = Font(italic=True, color="595959")
            chk_ranges[cid] = None
        elif not exc:
            r += 1
            chk.cell(row=r, column=1, value="No exceptions").font = Font(italic=True, color=GREEN_FONT)
            chk_ranges[cid] = (r + 1, r)          # empty range
        else:
            r += 1
            header(chk, r, ["#"] + [str(x) for x in cols] + ["Disposition", "Proposed JE"])
            e1 = r + 1
            sheet_rows = []
            for n, row in enumerate(exc, start=1):
                r += 1
                chk.cell(row=r, column=1, value=n)
                for ci, v in enumerate(row, start=2):
                    chk.cell(row=r, column=ci, value=v)
                chk.cell(row=r, column=len(cols) + 2).fill = PatternFill("solid", fgColor=INPUT)
                sheet_rows.append(r)
            box(chk, e1, r, len(cols) + 3)
            check_rows_info.append((cid, acct, cols, exc, sheet_rows, len(cols) + 3))
            chk_ranges[cid] = (e1, r)
        r += 2
    chk.column_dimensions["A"].width = 6
    for i in range(2, 13):
        chk.column_dimensions[get_column_letter(i)].width = 22
    chk.freeze_panes = "A4"

    # ================= face
    ws = face
    title(ws, f"{tab} - Account Reconciliation", 8, head)
    for c, w in zip("ABCDEFGH", [44, 30, 16, 50, 14, 18, 30, 16]):
        ws.column_dimensions[c].width = w
    ws["G2"], ws["H2"] = "Close date", date.fromisoformat(CLOSE_DATE_SQL)
    ws["H2"].number_format = DATE
    ws["G3"], ws["H3"] = "Unexplained threshold", 1000
    ws["H3"].number_format, ws["H3"].fill = MONEY, PatternFill("solid", fgColor=INPUT)
    for cell in ("G2", "G3"):
        ws[cell].font = Font(bold=True)
    TH = "$H$3"
    header(ws, 4, ["Account", "Account Name", "GL Balance", "Balance per Schedule", "Difference", "Reconciling Items", "Unexplained", "Status"])
    summary_rows = {a: 5 + i for i, a in enumerate(accts)}
    last_sum = 4 + len(accts)

    def money_row(r, text, value=None, bold=False, top=False, indent=0):
        c = ws.cell(row=r, column=1, value=text)
        c.font, c.alignment = Font(bold=bold), Alignment(indent=indent)
        if value is not None:
            c = ws.cell(row=r, column=6, value=value)
            c.number_format, c.font = MONEY, Font(bold=bold)
            if top:
                c.border = Border(top=Side(style="thin"), bottom=Side(style="double"))

    def section_title(r, text):
        ws.cell(row=r, column=1, value=text).font = Font(bold=True, size=12, color=NAVY)
        for cc in range(1, 9):
            ws.cell(row=r, column=cc).border = Border(bottom=Side(style="medium", color=NAVY))

    from datetime import timedelta
    prior_end = date.fromisoformat(CLOSE_DATE_SQL).replace(day=1) - timedelta(days=1)
    item_refs, face_items = [], []
    r = last_sum + 2
    for a in accts:
        sr = summary_rows[a]
        sub = rows[rows.account == a]
        items, notes = sub[sub.section == "ITEM"], sub[sub.section == "NOTE"]
        ws.merge_cells(start_row=r, start_column=1, end_row=r, end_column=8)
        c = ws.cell(row=r, column=1, value=f"Account {a} - {names.get(a, '')}")
        c.fill, c.font = PatternFill("solid", fgColor=NAVY), Font(bold=True, color="FFFFFF", size=12)
        r += 2

        # ---- 1. roll-forward
        section_title(r, "1. Roll-forward")
        r += 1
        rf_begin = r
        money_row(r, f"Beginning balance {prior_end:%m/%d/%Y}", float(begin.get(a) or 0), bold=True)
        srcs = [(s_, amt) for x, s_, amt in activity if x == a]
        for s_, amt in srcs:
            r += 1
            money_row(r, f"Add / (less): {ROLL_LABELS.get(s_, s_)}", float(amt), indent=2)
        if not srcs:
            r += 1
            money_row(r, "No activity this month", indent=2)
        r += 1
        rf_end = r
        money_row(r, f"Ending balance {date.fromisoformat(CLOSE_DATE_SQL):%m/%d/%Y} per roll-forward", f"=SUM(F{rf_begin}:F{r - 1})", bold=True, top=True)
        r += 1
        gl_row = r
        money_row(r, "Balance per general ledger (trial balance)", float(gl_tb.get(a) or 0))
        ws.cell(row=rf_end, column=7, value=f'=IF(ABS(F{rf_end}-F{gl_row})<0.01,"{PASS} - ties to GL","{FAIL} - does not tie to GL")').font = Font(bold=True)
        r += 2

        # ---- 2. control checks (pass / fail, counts linked to the detail tab)
        section_title(r, "2. Control checks")
        r += 1
        header(ws, r, ["Check", "Control", "Accounts", "What it tests", "Exceptions", "Result", "", ""])
        c1 = r + 1
        for cid, acct, control, what in checks:
            if cid not in shown:
                continue
            if (acct or "").strip() == "All":
                what = f"{what} - entries posting to this account only"
            if not (set(__import__("re").findall(r"\d{4}", acct or "")) & {a} or (acct or "").strip() == "All"
                    or any(lo <= a <= hi for lo, hi in __import__("re").findall(r"(\d{4})-(\d{4})", acct or ""))):
                continue
            r += 1
            ws.cell(row=r, column=1, value=cid).font = Font(bold=True)
            ws.cell(row=r, column=2, value=control)
            ws.cell(row=r, column=3, value=acct)
            ws.cell(row=r, column=4, value=what).alignment = Alignment(wrap_text=True, vertical="top")
            rng = chk_ranges.get(cid)
            if rng is None:
                ws.cell(row=r, column=5, value="not run")
                ws.cell(row=r, column=6, value="Not run")
            else:
                ws[f"E{r}"] = f"=COUNTA({CHK}!A{rng[0]}:A{rng[1]})" if rng[1] >= rng[0] else 0
                ws[f"F{r}"] = f'=IF(E{r}=0,"{PASS}","{FAIL}")'
            ws.cell(row=r, column=6).font = Font(bold=True)
        c2 = r
        if c2 >= c1:
            box(ws, c1, c2, 6)
            ws.conditional_formatting.add(f"F{c1}:F{c2}", FormulaRule(formula=[f'LEFT(F{c1},1)="✅"'], fill=PatternFill("solid", fgColor=GREEN), font=Font(color=GREEN_FONT, bold=True)))
            ws.conditional_formatting.add(f"F{c1}:F{c2}", FormulaRule(formula=[f'LEFT(F{c1},1)="❌"'], fill=PatternFill("solid", fgColor=RED), font=Font(color=RED_FONT, bold=True)))
            r += 1
            ws.cell(row=r, column=1, value="Checks passed").font = Font(italic=True)
            ws[f"F{r}"] = f'=COUNTIF(F{c1}:F{c2},"{PASS}")&" of "&COUNTA(A{c1}:A{c2})'
        else:
            r += 1
            ws.cell(row=r, column=1, value="(no control checks mapped to this account)").font = Font(italic=True, color="595959")
        r += 2

        # ---- 3. reconciliation
        section_title(r, "3. Reconciliation")
        r += 1
        gl_face, sched_row, diff_row = r, r + 1, r + 2
        money_row(gl_face, "Balance per general ledger", f"=F{gl_row}")
        money_row(sched_row, f"Balance per supporting schedule ({sched_name} tab)", f"={sched_tot[a]}")
        money_row(diff_row, "Difference (GL - schedule)", f"=F{gl_face}-F{sched_row}", bold=True, top=True)
        r = diff_row + 2
        ws.cell(row=r, column=1, value="Reconciling items").font = Font(bold=True)
        r += 1
        header(ws, r, ["Item", "Vendor / Party", "Reference", "Description", "", "Amount", "Proposed JE", ""])
        i1 = r + 1
        for _, it in items.iterrows():
            r += 1
            k = _val(it.key)
            linked = it.item_type in BREAKS and (a, k) in vendor_diff
            ws.cell(row=r, column=1, value=_val(it.item_type))
            ws.cell(row=r, column=2, value=k)
            ws.cell(row=r, column=3, value=f"{sched_name} tab" if linked else _val(it.reference))
            ws.cell(row=r, column=4, value="GL by vendor less schedule (difference column)" if linked else _val(it.description))
            ws[f"F{r}"] = f"={vendor_diff[(a, k)]}" if linked else _val(it.amount)
            item_refs.append((r, a))
            face_items.append((r, dict(account=a, item_type=_val(it.item_type), key=_val(it.key), amount=float(it.amount),
                                       reference=_val(it.reference))))
        i2 = r
        if items.empty:
            r += 1
            ws.cell(row=r, column=1, value="(none)").font = Font(italic=True, color="595959")
        else:
            box(ws, i1, i2, 7)
            fmt(ws, i1, i2, [6], MONEY)
        r += 1
        items_row = r
        money_row(items_row, "Total reconciling items", f"=SUM(F{i1}:F{i2})" if i2 >= i1 else 0, bold=True, top=True)
        unexpl_row = r + 1
        money_row(unexpl_row, "Unexplained difference (should be 0)", f"=F{diff_row}-F{items_row}", bold=True)
        ws.cell(row=unexpl_row, column=7, value=status_formula(f"F{diff_row}", f"F{unexpl_row}", TH)).font = Font(bold=True)
        status_colors(ws, f"G{unexpl_row}", f"G{unexpl_row}")
        r = unexpl_row + 2

        if not notes.empty:
            ws.cell(row=r, column=1, value="Reviewer notes (do not change the balance)").font = Font(bold=True)
            r += 1
            header(ws, r, ["Finding", "Vendor / Party", "Reference", "Description", "", "Amount", "", ""])
            n1 = r + 1
            for _, it in notes.iterrows():
                r += 1
                for col, v in zip((1, 2, 3, 4, 6), (it.item_type, it.key, it.reference, it.description, it.amount)):
                    ws.cell(row=r, column=col, value=_val(v))
            box(ws, n1, r, 7)
            fmt(ws, n1, r, [6], MONEY)
            r += 2

        ws[f"A{sr}"], ws[f"B{sr}"] = a, names.get(a, "")
        ws[f"C{sr}"] = f"=F{gl_face}"
        ws[f"D{sr}"] = f"=F{sched_row}"
        ws[f"E{sr}"] = f"=C{sr}-D{sr}"
        ws[f"F{sr}"] = f"=F{items_row}"
        ws[f"G{sr}"] = f"=E{sr}-F{sr}"
        ws[f"H{sr}"] = status_formula(f"E{sr}", f"G{sr}", TH)
        r += 2

    fmt(ws, 5, last_sum, range(3, 8), MONEY)
    box(ws, 5, last_sum, 8)
    status_colors(ws, f"H5:H{last_sum}", "H5")
    ws.freeze_panes = "A5"
    build_proposed_jes(wb, con, code, tab, F, accts, face_items, check_rows_info, chk, names)
    wb.move_sheet(face, offset=-3)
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
    thresh = THRESH
    if SUM not in wb.sheetnames:                     # standalone P&L workbook: threshold lives on this tab
        ws["F2"], ws["G2"] = "Investigate threshold", 1000
        ws["F2"].font = Font(bold=True)
        ws["G2"].number_format, ws["G2"].fill = MONEY, PatternFill("solid", fgColor=INPUT)
        thresh = "$G$2"
    for i, row in enumerate(df.itertuples(index=False), start=4):
        ws.cell(row=i, column=1, value=row.account)
        ws.cell(row=i, column=2, value=row.account_name)
        ws.cell(row=i, column=3, value=row.source)
        ws.cell(row=i, column=5, value=row.source_activity)
        ws[f"D{i}"] = f"=SUMIFS('{TB}'!$I:$I,'{TB}'!$A:$A,A{i})-SUMIFS('{TB}'!$F:$F,'{TB}'!$A:$A,A{i})"
        ws[f"F{i}"] = f"=D{i}-E{i}"
        ws[f"G{i}"] = f'=IF(ABS(F{i})<=1,"Ties",IF(ABS(F{i})<={thresh},"Within threshold","Investigate"))'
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

BS_ACCOUNTS = ["1000", "1010", "1100", "1200", "1250", "1300", "1400", "1450", "1500", "1600", "1700", "1710", "1750", "1800",
               "1850", "1900", "1910", "1950", "2000", "2010", "2100", "2110", "2115", "2120", "2130", "2150", "2200", "2250", "2300", "2350", "2400",
               "2600", "2700", "2900", "3000", "3100"]
CURRENT_ASSETS = {"1000", "1010", "1100", "1200", "1250", "1300", "1400", "1450", "1500", "1600", "1900"}
CURRENT_LIABS = {"2000", "2010", "2100", "2110", "2115", "2120", "2130", "2150", "2200", "2250", "2300", "2350", "2400", "2900"}


def face_path(out, tab):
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


CLOSE_DATE_SQL = "2026-10-31"     # set from --close in main()
PL = "P&L"
BS = "Balance Sheet"
FULL = "All accounts"


# Accounts reconciled together in one workbook (each account keeps its own face, schedule and check tabs)
GROUPS = {
    "2100-2150 Accruals": ["2100 Accrued Legal", "2110 Accrued Wages", "2115 Accrued Benefits",
                           "2120 Accrued Consulting", "2130 Accrued Compute", "2150 Partner Fees"],
}
IN_GROUP = {t: g for g, members in GROUPS.items() for t in members}


def choices() -> list[str]:
    """Workbooks / actions: one per account, except grouped accounts (one per group), then the P&L."""
    out = []
    for _, tab in RECONS:
        name = IN_GROUP.get(tab, tab)
        if name not in out:
            out.append(name)
    return out + [PL]


def build_group_summary(ws, con, group, links, period):
    """First tab of a group workbook: each account's reconciliation, linked to the face of its tab."""
    title(ws, f"{group} - Reconciliation Summary {period}", 9,
          "Each line links to the account's own reconciliation tab (roll-forward, control checks, reconciliation).")
    header(ws, 4, ["Account", "Account Name", "GL Balance", "Balance per Schedule", "Difference", "Reconciling Items",
                   "Unexplained", "Status", "Reconciliation Tab"], [10, 40, 18, 18, 18, 18, 16, 34, 26])
    names = dict(con.sql("select account, account_name from netsuite_reports.chart_of_accounts").fetchall())
    r = 4
    for acct, (tab, row) in sorted(links.items()):
        r += 1
        ws.cell(row=r, column=1, value=acct)
        ws.cell(row=r, column=2, value=names.get(acct, ""))
        for col in "CDEFGH":
            ws[f"{col}{r}"] = f"={q(tab)}!{col}{row}"
        ws.cell(row=r, column=9, value=tab)
    last = r
    r += 1
    ws.cell(row=r, column=1, value="Total").font = Font(bold=True)
    for col in "CDEFG":
        c = ws[f"{col}{r}"]
        c.value, c.font = f"=SUM({col}5:{col}{last})", Font(bold=True)
        c.border = Border(top=Side(style="thin"), bottom=Side(style="double"))
    fmt(ws, 5, r, range(3, 8), MONEY)
    box(ws, 5, last, 9)
    status_colors(ws, f"H5:H{last}", "H5")
    ws.freeze_panes = "C5"


def last_month_end() -> str:
    first = date.today().replace(day=1)
    from datetime import timedelta
    return (first - timedelta(days=1)).isoformat()


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--close", default=os.environ.get("CLOSE_DATE") or None, help="month-end YYYY-MM-DD (default: last month-end)")
    ap.add_argument("--db", default=os.path.join(ROOT, "warehouse", "curiosity.duckdb"))
    ap.add_argument("--out", default=os.path.join(ROOT, "ci", "out"))
    ap.add_argument("--only", default=FULL, help="an account or group (e.g. '1100 AR', '2100-2150 Accruals'), 'Balance Sheet', 'P&L', or 'All accounts'")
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
    global CLOSE_DATE_SQL
    CLOSE_DATE_SQL = a.close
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
    elif a.only in GROUPS:
        # several accounts in one workbook: summary tab + each account's face, schedule and control-check tabs
        wb = Workbook()
        summary = wb.active
        summary.title = "Accruals Summary" if "Accrual" in a.only else "Summary"
        links = {}
        for model, tab in RECONS:
            if tab in GROUPS[a.only]:
                for acct, row in build_recon_tab(wb, con, model, tab, [])[0].items():
                    links[acct] = (tab, row)
        build_group_summary(summary, con, a.only, links, period)
        # tab order: summary, then per account: face, supporting schedule, control checks
        order = [summary.title]
        for tab in GROUPS[a.only]:
            code = tab.split(" ")[0]
            order += [tab] + [n for n in wb.sheetnames if n.startswith(code + " ") and n != tab and not n.endswith("Control Checks")] + [f"{code} Control Checks"]
        wb._sheets = [wb[n] for n in order]
        name = f"{a.only} - Reconciliation {period}"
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
    for model, tab in RECONS:                                       # handed to the Balance Sheet consolidation
        if tab == a.only or tab in GROUPS.get(a.only, []):
            write_face(con, a.out, tab, model, a.close, link)


if __name__ == "__main__":
    main()
