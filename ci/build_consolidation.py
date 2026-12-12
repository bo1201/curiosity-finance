#!/usr/bin/env python3
"""Consolidation workbook: US parent + international subsidiaries (Canada, India, Europe), intercompany eliminations.

Formula-driven. The typed-in values are source data (each entity's trial balance, FX rates, the US GL by counterparty,
control-check exceptions); translation, the CTA, the intercompany reconciliation, eliminations, the consolidated
statements and every check are formulas.

Tabs
  Consolidation        consolidated balance sheet and income statement: US00 | each subsidiary | combined | eliminations |
                       consolidated, with control checks (Pass / Fail)
  IC Reconciliation    intercompany balances by entity pair, reconciling items, unexplained, status, after proposed JEs
  Eliminations         consolidation entries driven by the IC Reconciliation (differences to intercompany suspense)
  US00 TB              US parent trial balance at the close (NetSuite export)
  US00 IC Detail       US intercompany detail by trading partner (NetSuite export)
  <entity> TB          provider's local trial balance translated to USD: BS closing rate, P&L monthly average, equity
                       historical (CA01 Canada CAD, IN01 India INR, EU01 Europe EUR)
  <entity> IC Schedule provider's intercompany schedule by trading partner, tied to its TB
  IC Fixed Assets      systems bought from the parent: transfer price vs US cost -> unrealized profit and depreciation
  FX Rates             monthly average and closing rates
  Control Checks       IC-01 ... IC-05 with exception detail
  Proposed JEs         entries that clear the intercompany differences (subsidiary and parent books)

  python ci/build_consolidation.py --close 2026-10-31 [--upload]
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
from openpyxl.worksheet.hyperlink import Hyperlink

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import build_close_workbook as B  # noqa: E402
from build_close_workbook import (BOX, DATE, GREEN, GREEN_FONT, INPUT, MONEY, NAVY, RED, RED_FONT, box, fmt, header,  # noqa: E402
                                  section, title)

ROOT = os.path.dirname(HERE)
RATE = "0.000000"
FACE, ICR, ELIM, USTB, FXT, CC, PJE = ("Consolidation", "IC Reconciliation", "Eliminations", "US00 TB", "FX Rates",
                                       "Control Checks", "Proposed JEs")
ENT_TAB, SCH_TAB = {}, {}            # filled from entities.entities: "CA01 Canada TB", "CA01 IC Schedule" ...
FAT = "IC Fixed Assets"
USIC = "US00 IC Detail"
IC_ACCOUNTS = ["1900", "1910", "1950", "2900", "2910", "4110", "4500", "5900", "6250", "7110"]
IC_CHECKS = ["IC-01", "IC-02", "IC-03", "IC-04", "IC-05", "IC-06", "IC-07"]


def qs(name):
    return "'" + name.replace("'", "''") + "'"


def link(cell, sheet, ref, text=None):
    cell.hyperlink = Hyperlink(ref=cell.coordinate, location=f"{qs(sheet)}!{ref}")
    if text is not None:
        cell.value = text
    cell.font = Font(color="0563C1", underline="single")


def pass_fail(ws, rng, first):
    ws.conditional_formatting.add(rng, FormulaRule(formula=[f'LEFT({first},1)="✅"'], fill=PatternFill("solid", fgColor=GREEN), font=Font(color=GREEN_FONT, bold=True)))
    ws.conditional_formatting.add(rng, FormulaRule(formula=[f'LEFT({first},1)="❌"'], fill=PatternFill("solid", fgColor=RED), font=Font(color=RED_FONT, bold=True)))


# ------------------------------------------------------------------ FX rates

def build_fx(wb, con, period, subs):
    ws = wb.create_sheet(FXT)
    ccys = list(dict.fromkeys(c for _, _, c in subs))
    ncols = 1 + 2 * len(ccys)
    title(ws, f"FX Rates - USD per 1 unit of currency, {period[:4]} through {period}", ncols,
          "Monthly average rate (P&L translation) and month-end closing rate (balance sheet translation and remeasurement).")
    header(ws, 3, ["Period"] + [f"{c} {k}" for c in ccys for k in ("Average", "Closing")], [12] + [15] * (ncols - 1))
    sel = ", ".join(f"max(case when currency = '{c}' then average_rate end), max(case when currency = '{c}' then closing_rate end)" for c in ccys)
    rows = con.sql(f"""select period, {sel} from entities.fx_rates where period between '{period[:4]}-01' and '{period}'
                       group by 1 order by 1""").fetchall()
    at = {}
    for r, row in enumerate(rows, start=4):
        ws.cell(row=r, column=1, value=row[0])
        for c, x in enumerate(row[1:], start=2):
            ws.cell(row=r, column=c, value=float(x)).number_format = RATE
        at[row[0]] = r
    box(ws, 4, 3 + len(rows), ncols)
    ws.freeze_panes = "B4"
    col = {c: (chr(66 + 2 * i), chr(67 + 2 * i)) for i, c in enumerate(ccys)}
    return at, col


# ------------------------------------------------------------------ US parent trial balance

def build_us_tb(wb, con):
    ws = wb.create_sheet(USTB)
    title(ws, "Curiosity AI, Inc. (US00) - Trial Balance at the close (USD)", 4,
          "NetSuite trial balance: balance sheet cumulative, P&L year to date; debit +, credit -. Includes the intercompany accounts.")
    header(ws, 3, ["Account", "Account Name", "Statement", "Balance (USD)"], [10, 48, 11, 20])
    rows = con.sql("select account, account_name, statement, ending_balance from marts.trial_balance_close where abs(ending_balance) > 0.005 order by account").fetchall()
    for r, (a, n, s, b) in enumerate(rows, start=4):
        ws.cell(row=r, column=1, value=a); ws.cell(row=r, column=2, value=n); ws.cell(row=r, column=3, value=s)
        ws.cell(row=r, column=4, value=float(b)).number_format = MONEY
    last = 3 + len(rows)
    box(ws, 4, last, 4)
    t = last + 1
    ws.cell(row=t, column=2, value="Total (must be 0)").font = Font(bold=True)
    c = ws.cell(row=t, column=4, value=f"=ROUND(SUM(D4:D{last}),2)")
    c.number_format, c.font = MONEY, Font(bold=True)
    ws.freeze_panes = "C4"
    return {"acct": f"{qs(USTB)}!$A$4:$A${last}", "bal": f"{qs(USTB)}!$D$4:$D${last}", "total": f"{qs(USTB)}!$D${t}"}


# ------------------------------------------------------------------ subsidiary trial balance + translation

def build_entity(wb, con, ent, period, fx_at, fx_col):
    name, ccy, provider, due = con.sql(f"select entity_name, functional_currency, books_kept_by, tb_due from entities.entities where entity_id = '{ent}'").fetchall()[0]
    tab = ENT_TAB[ent]
    ws = wb.create_sheet(tab)
    months = [p for p in fx_at]                                   # FY periods through the close
    mcols = [chr(ord("I") + i) for i in range(len(months))]
    ncols = 8 + len(months)
    title(ws, f"{name} ({ent}) - Trial Balance {period} and Translation to USD", ncols,
          f"Local books ({ccy}) kept by: {provider}; trial balance due {due}. ASC 830 current-rate method: balance sheet at the "
          "closing rate, P&L at each month's average rate, share capital and retained earnings at historical rates; the "
          "difference is the cumulative translation adjustment (CTA).")
    avg_c, close_c = fx_col[ccy]
    close_ref = f"{qs(FXT)}!${close_c}${fx_at[period]}"
    ws["A3"], ws["A4"] = "Functional currency", "Closing rate (USD per 1 " + ccy + ")"
    ws["C3"] = ccy
    ws["C4"] = f"={close_ref}"
    ws["C4"].number_format = RATE
    for c in ("A3", "A4"):
        ws[c].font = Font(bold=True)
    hdr = 7
    ws.cell(row=hdr - 1, column=8, value="Average rate:").font = Font(bold=True, italic=True)
    for col, p in zip(mcols, months):
        ws[f"{col}{hdr - 1}"] = f"={qs(FXT)}!${avg_c}${fx_at[p]}"
        ws[f"{col}{hdr - 1}"].number_format = RATE
    header(ws, hdr, ["Local Account", "Account Name", "Global Account", "Statement", "Rate Type", f"Balance ({ccy})", "Rate",
                     "Balance (USD)"] + [f"{p} activity ({ccy})" for p in months],
           [11, 46, 10, 10, 12, 18, 11, 18] + [15] * len(months))
    tb = con.sql(f"""select t.local_account, t.local_account_name, c.global_account, c.statement, c.translation_rate, t.ending_balance
                     from entities.trial_balance_monthly t join entities.chart_of_accounts_local c using (entity_id, local_account)
                     where t.entity_id = '{ent}' and t.period = '{period}' order by t.local_account""").fetchall()
    act = {(a, p): float(v) for a, p, v in con.sql(f"""select local_account, period, debits - credits from entities.trial_balance_monthly
                                                       where entity_id = '{ent}' and period between '{period[:4]}-01' and '{period}'""").fetchall()}
    hist = {r[0]: float(r[1]) for r in con.sql(f"""select local_account, usd_balance from consolidation.consol_entity_tb
                                                   where entity_id = '{ent}' and translation_rate = 'Historical'""").fetchall()}
    r = hdr
    for a, n, g, s, rt, bal in tb:
        r += 1
        for col, v in zip("ABCDE", (a, n, g, s, rt)):
            ws[f"{col}{r}"] = v
        ws[f"F{r}"] = float(bal)
        if rt == "Closing":
            ws[f"G{r}"] = "=$C$4"
            ws[f"H{r}"] = f"=ROUND(F{r}*G{r},2)"
        elif rt == "Average":
            for col, p in zip(mcols, months):
                ws[f"{col}{r}"] = act.get((a, p), 0.0)
            ws[f"H{r}"] = f"=ROUND(SUMPRODUCT({mcols[0]}{r}:{mcols[-1]}{r},${mcols[0]}${hdr - 1}:${mcols[-1]}${hdr - 1}),2)"
            ws[f"G{r}"] = f'=IF(F{r}=0,"",H{r}/F{r})'
        else:                                                         # historical: USD contributed / prior-year P&L translated
            ws[f"H{r}"] = hist.get(a, 0.0)
            ws[f"H{r}"].fill = PatternFill("solid", fgColor=INPUT)
            ws[f"G{r}"] = f'=IF(F{r}=0,"",H{r}/F{r})'
    last = r
    r += 1
    ws[f"A{r}"], ws[f"B{r}"], ws[f"C{r}"], ws[f"D{r}"], ws[f"E{r}"] = "CTA", "Cumulative translation adjustment (OCI)", "3200", "BS", "Plug"
    ws[f"H{r}"] = f"=-SUM(H{hdr + 1}:H{last})"
    cta = r
    box(ws, hdr + 1, cta, ncols)
    fmt(ws, hdr + 1, cta, [6, 8] + list(range(9, ncols + 1)), MONEY)
    fmt(ws, hdr + 1, cta, [7], RATE)
    r += 1
    ws[f"B{r}"] = "Total (local must be 0; USD is 0 after the CTA)"
    ws[f"F{r}"], ws[f"H{r}"] = f"=ROUND(SUM(F{hdr + 1}:F{last}),2)", f"=ROUND(SUM(H{hdr + 1}:H{cta}),2)"
    for col in "BFH":
        ws[f"{col}{r}"].font = Font(bold=True)
    fmt(ws, r, r, [6, 8], MONEY)
    tot = r
    # translation summary
    r += 2
    section(ws, r, "Translation summary (USD)", 8)
    rng_h, rng_d, rng_e = f"H{hdr + 1}:H{last}", f"D{hdr + 1}:D{last}", f"E{hdr + 1}:E{last}"
    lines = [("Net assets at the closing rate", f'=SUMIFS({rng_h},{rng_d},"BS",{rng_e},"Closing")'),
             ("Less: share capital and retained earnings at historical rates", f'=-SUMIFS({rng_h},{rng_e},"Historical")'),
             ("Less: net income (loss) year to date at average rates", f'=-SUMIFS({rng_h},{rng_d},"PL")'),
             ("Less: cumulative translation adjustment (credit = positive)", f"=-H{cta}")]
    for lab, f in lines:
        r += 1
        ws[f"B{r}"], ws[f"H{r}"] = lab, f
        ws[f"H{r}"].number_format = MONEY
    r += 1
    ws[f"B{r}"] = "Check: net assets less historical equity, NI and CTA (must be 0)"
    ws[f"H{r}"] = f"=ROUND(H{r - 4}-H{r - 3}-H{r - 2}-H{r - 1},2)"
    ws[f"H{r}"].number_format, ws[f"H{r}"].font = MONEY, Font(bold=True)
    ws.freeze_panes = f"C{hdr + 1}"
    return {"tab": tab, "global": f"{qs(tab)}!$C${hdr + 1}:$C${cta}", "usd": f"{qs(tab)}!$H${hdr + 1}:$H${cta}",
            "lacct": f"{qs(tab)}!$A${hdr + 1}:$A${last}", "local": f"{qs(tab)}!$F${hdr + 1}:$F${last}",
            "local_total": f"{qs(tab)}!$F${tot}", "usd_total": f"{qs(tab)}!$H${tot}", "cta": f"{qs(tab)}!$H${cta}",
            "name": name, "ccy": ccy, "close": f"{qs(tab)}!$C$4"}


# ------------------------------------------------------------------ deliverables: US IC detail, counterparty IC schedules

def build_us_detail(wb, con):
    ws = wb.create_sheet(USIC)
    title(ws, "Curiosity AI, Inc. (US00) - Intercompany Detail by Trading Partner (NetSuite export)", 9,
          "GL lines on the intercompany accounts by affiliate: balance sheet cumulative to the close, P&L year to date. Debit +, credit -.")
    rows = con.sql("""select trading_partner, trading_partner_name, account, account_name, je_date, je_id, reference, description, amount
                      from consolidation.us_ic_detail_by_partner order by trading_partner, account, je_date, je_id""").fetchall()
    combos = sorted({(r[0], r[2], r[3]) for r in rows})
    header(ws, 3, ["Trading Partner", "Account", "Account Name", "Balance (USD)"], [14, 10, 40, 18, 14, 22, 22, 60, 16])
    first = 5 + len(combos) + 2
    last = first + len(rows)
    for i, (tp, a, n) in enumerate(combos, start=4):
        ws[f"A{i}"], ws[f"B{i}"], ws[f"C{i}"] = tp, a, n
        ws[f"D{i}"] = f'=SUMIFS($I${first + 1}:$I${last},$A${first + 1}:$A${last},A{i},$C${first + 1}:$C${last},B{i})'
        ws[f"D{i}"].number_format = MONEY
    box(ws, 4, 3 + len(combos), 4)
    header(ws, first, ["Trading Partner", "Partner Name", "Account", "Account Name", "Date", "JE", "Reference", "Description", "Amount (USD)"])
    for r, row in enumerate(rows, start=first + 1):
        for c, v in enumerate(row, start=1):
            cell = ws.cell(row=r, column=c, value=float(v) if c == 9 else v)
            if c == 9:
                cell.number_format = MONEY
            if c == 5:
                cell.number_format = DATE
    box(ws, first + 1, last, 9)
    ws.freeze_panes = "A4"


def build_schedule(wb, con, ent, period, e):
    tab = SCH_TAB[ent]
    ws = wb.create_sheet(tab)
    title(ws, f"{e['name']} ({ent}) - Intercompany Schedule by Trading Partner (provider deliverable)", 11,
          f"Sent by the outside provider with the local trial balance: entries with the trading partner, document amount in USD and "
          f"amount booked in {e['ccy']}. Balance sheet lines cumulative to the close, P&L lines year to date. Debit +, credit -.")
    rows = con.sql(f"""select s.period, s.trading_partner, s.local_account, s.local_account_name, s.global_account, s.document_date,
                              s.reference, s.line_type, s.description, s.usd_amount, s.local_amount
                       from entities.ic_schedule s join entities.chart_of_accounts_local c using (entity_id, local_account)
                       where s.entity_id = '{ent}' and s.period <= '{period}' and (c.statement = 'BS' or s.period >= '{period[:4]}-01')
                       order by s.local_account, s.document_date, s.reference""").fetchall()
    accts = sorted({(r[2], r[3]) for r in rows})
    glob = {r[2]: r[4] for r in rows}
    header(ws, 3, ["Local Account", "Account Name", f"Per Schedule ({e['ccy']})", f"Per Trial Balance ({e['ccy']})", "Difference", "Per Schedule (USD)"],
           [12, 44, 18, 18, 14, 18, 22, 12, 60, 16, 16])
    first = 5 + len(accts) + 2
    last = first + len(rows)
    for i, (a, n) in enumerate(accts, start=4):
        ws[f"A{i}"], ws[f"B{i}"] = a, n
        ws[f"C{i}"] = f"=SUMIFS($K${first + 1}:$K${last},$C${first + 1}:$C${last},A{i})"
        ws[f"D{i}"] = f'=SUMIFS({e["local"]},{e["lacct"]},A{i})'
        if glob[a] in ("1900", "1910", "2900", "2910", "3000", "4500", "5900", "7110"):
            ws[f"E{i}"] = f"=ROUND(C{i}-D{i},2)"
        else:                                   # shared account (e.g. trade creditors): TB holds third-party activity too
            ws[f"E{i}"] = "Not an IC account - see IC-02"
        ws[f"F{i}"] = f"=SUMIFS($J${first + 1}:$J${last},$C${first + 1}:$C${last},A{i})"
        for col in "CDEF":
            ws[f"{col}{i}"].number_format = MONEY
    box(ws, 4, 3 + len(accts), 6)
    ws.conditional_formatting.add(f"E4:E{3 + len(accts)}", FormulaRule(formula=["AND(ISNUMBER(E4),ABS(E4)>=0.01)"], fill=PatternFill("solid", fgColor=RED), font=Font(color=RED_FONT, bold=True)))
    ws[f"A{4 + len(accts)}"] = "Schedule must agree to the TB on every intercompany account (control IC-06); lines coded to other accounts are reclassed (IC-02)."
    ws[f"A{4 + len(accts)}"].font = Font(italic=True, color="595959")
    header(ws, first, ["Period", "Trading Partner", "Local Account", "Account Name", "Global Account", "Document Date", "Reference",
                       "Line Type", "Description", "USD Amount", f"Local Amount ({e['ccy']})"])
    for r, row in enumerate(rows, start=first + 1):
        for c, v in enumerate(row, start=1):
            cell = ws.cell(row=r, column=c, value=float(v) if c in (10, 11) else v)
            if c in (10, 11):
                cell.number_format = MONEY
            if c == 6:
                cell.number_format = DATE
    box(ws, first + 1, last, 11)
    ws.freeze_panes = "A4"


# ------------------------------------------------------------------ IC reconciliation

def build_icr(wb, con, ents):
    ws = wb.create_sheet(ICR)
    title(ws, "Intercompany Reconciliation by Entity Pair (USD)", 12,
          "US books vs counterparty books (translated); both sides in TB sign, so they should net to zero. Reconciling items explain "
          "the difference; 'after proposed JEs' adds the Proposed JEs and the cash-in-transit consolidation adjustment.")
    ws["A3"], ws["C3"] = "Unexplained difference threshold", 1.0
    ws["A3"].font = Font(bold=True)
    ws["C3"].number_format, ws["C3"].fill = MONEY, PatternFill("solid", fgColor=INPUT)
    hdr = 5
    header(ws, hdr, ["Pair", "Description", "US Account", "US Books (USD)", "Counterparty", "Counterparty Account",
                     "Counterparty Books (USD)", "Difference", "Reconciling Items", "Unexplained", "Status", "After Proposed JEs"],
           [12, 52, 10, 18, 32, 13, 18, 16, 16, 14, 30, 18])
    bal = con.sql("""select pair_id, description, us_account, us_usd, entity_id, sub_account, statement from consolidation.consol_ic_reconciliation
                     where section = 'BALANCE' order by sort""").fetchall()
    items = con.sql("""select pair_id, item_type, reference, item_description, amount from consolidation.consol_ic_reconciliation
                       where section = 'ITEM' order by sort, item_type""").fetchall()
    first = hdr + 1
    last = hdr + len(bal)
    it_hdr = last + 4
    it_first, it_last = it_hdr + 1, it_hdr + max(len(items), 1)
    at = {}
    for r, (pid, desc, ua, us, ent, sa, stmt) in enumerate(bal, start=first):
        e = ents[ent]
        ws[f"A{r}"], ws[f"B{r}"], ws[f"C{r}"], ws[f"D{r}"] = pid, desc, ua, float(us)
        ws[f"E{r}"], ws[f"F{r}"] = e["name"], sa
        ws[f"G{r}"] = f'=SUMIFS({e["usd"]},{e["global"]},"{sa}")'
        ws[f"H{r}"] = f"=ROUND(D{r}+G{r},2)"
        ws[f"I{r}"] = f"=SUMIFS($E${it_first}:$E${it_last},$A${it_first}:$A${it_last},A{r})"
        ws[f"J{r}"] = f"=ROUND(H{r}-I{r},2)"
        ws[f"K{r}"] = B.status_formula(f"H{r}", f"J{r}", "$C$3")
        at[pid] = r
    box(ws, first, last, 12)
    fmt(ws, first, last + 1, [4, 7, 8, 9, 10, 12], MONEY)
    B.status_colors(ws, f"K{first}:K{last}", f"K{first}")
    t = last + 1
    ws[f"B{t}"] = "Total - intercompany out of balance before eliminations"
    for col in "HIJL":
        ws[f"{col}{t}"] = f"=SUM({col}{first}:{col}{last})"
        ws[f"{col}{t}"].font = Font(bold=True)
    ws[f"B{t}"].font = Font(bold=True)
    section(ws, it_hdr - 1, "Reconciling items", 7)
    header(ws, it_hdr, ["Pair", "Item Type", "Reference", "Description", "Amount (effect on difference)", "Resolution", "Proposed JE"])
    item_rows = []
    for r, (pid, typ, ref, desc, amt) in enumerate(items, start=it_first):
        ws[f"A{r}"], ws[f"B{r}"], ws[f"C{r}"], ws[f"D{r}"], ws[f"E{r}"] = pid, typ, ref, desc, float(amt)
        ws[f"E{r}"].number_format = MONEY
        item_rows.append((r, pid, typ, ref))
    box(ws, it_first, it_last, 7)
    ws.column_dimensions["F"].width = 13
    for r in range(it_first, it_last + 1):
        ws[f"D{r}"].alignment = Alignment(wrap_text=True, vertical="top")
    ws.freeze_panes = f"C{first}"
    return ws, at, item_rows, (first, last, t)


# ------------------------------------------------------------------ eliminations

def build_elims(wb, con, icr_at, item_rows, fa_at=None):
    ws = wb.create_sheet(ELIM)
    title(ws, "Consolidation Entries - Intercompany Eliminations (USD)", 7,
          "Each pair: reverse the US side and the counterparty side; the part that does not offset goes to 1999 Intercompany "
          "Out-of-Balance until the entities correct it. Cash in transit is reclassed to cash. Debit +, credit -.")
    header(ws, 3, ["Entry", "Pair", "Description", "Entity", "Global Account", "Amount (USD)", "Source"], [26, 12, 58, 10, 13, 18, 22])
    pairs = con.sql("select pair_id, description, entity_id, us_account, sub_account from consolidation.consol_ic_reconciliation where section = 'BALANCE' order by sort").fetchall()
    r = 3
    for pid, desc, ent, ua, sa in pairs:
        ri = icr_at[pid]
        for text, entity, acct, f in ((f"Eliminate {desc.lower()} - US side", "US00", ua, f"=-{qs(ICR)}!D{ri}"),
                                      (f"Eliminate {desc.lower()} - counterparty side", ent, sa, f"=-{qs(ICR)}!G{ri}"),
                                      ("Difference to intercompany suspense", "CONSOL", "1999", f"={qs(ICR)}!H{ri}")):
            r += 1
            ws[f"A{r}"], ws[f"B{r}"], ws[f"C{r}"], ws[f"D{r}"], ws[f"E{r}"], ws[f"F{r}"] = f"ELIM-{pid}", pid, text, entity, acct, f
            link(ws[f"G{r}"], ICR, f"A{ri}", f"IC Reconciliation row {ri}")
    for ri, pid, typ, ref in item_rows:
        if "cash in transit" in typ:
            for text, acct, sign in ((f"Cash in transit {ref} - received by the subsidiary after the close", "1000", ""),
                                     (f"Cash in transit {ref} - out of intercompany suspense", "1999", "-")):
                r += 1
                ws[f"A{r}"], ws[f"B{r}"], ws[f"C{r}"], ws[f"D{r}"], ws[f"E{r}"] = f"ADJ-{ref}", pid, text, "CONSOL", acct
                ws[f"F{r}"] = f"={sign}{qs(ICR)}!E{ri}"
                link(ws[f"G{r}"], ICR, f"A{ri}", f"IC Reconciliation item row {ri}")
    for aid, ar in (fa_at or {}).items():
        f = lambda c: f"{qs(FAT)}!{c}{ar}"  # noqa: E731
        for text, entity, acct, formula in (
                ("eliminate intercompany revenue (sold this year)", "US00", "4510", f'=IF({f("K")}="Yes",{f("H")},0)'),
                ("eliminate intercompany cost of systems (sold this year)", "US00", "5056", f'=IF({f("K")}="Yes",-{f("I")},0)'),
                ("prior-year margin in opening retained earnings", "CONSOL", "3100", f'=IF({f("K")}="Yes",0,{f("J")})'),
                ("markup out of fixed assets", "EU01", "1700", f"=-{f('J')}"),
                ("reverse depreciation on the markup - accumulated depreciation", "EU01", "1750", f"={f('N')}+{f('O')}"),
                ("reverse depreciation on the markup - this year", "EU01", "6600", f"=-{f('O')}"),
                ("reverse depreciation on the markup - prior years", "CONSOL", "3100", f"=-{f('N')}")):
            r += 1
            ws[f"A{r}"], ws[f"B{r}"], ws[f"C{r}"], ws[f"D{r}"], ws[f"E{r}"] = f"UPE-{aid}", "EU-SYSTEMS", f"Unrealized profit {aid} - {text}", entity, acct
            ws[f"F{r}"] = formula
            link(ws[f"G{r}"], FAT, f"A{ar}", f"IC Fixed Assets row {ar}")
    last = r
    box(ws, 4, last, 7)
    fmt(ws, 4, last + 1, [6], MONEY)
    r += 1
    ws[f"C{r}"], ws[f"F{r}"] = "Total (must be 0)", f"=ROUND(SUM(F4:F{last}),2)"
    ws[f"C{r}"].font = ws[f"F{r}"].font = Font(bold=True)
    ws.freeze_panes = "C4"
    return {"acct": f"{qs(ELIM)}!$E$4:$E${last}", "amt": f"{qs(ELIM)}!$F$4:$F${last}", "total": f"{qs(ELIM)}!$F${r}"}


# ------------------------------------------------------------------ control checks

def build_checks(wb, con):
    ws = wb.create_sheet(CC)
    title(ws, "Intercompany and Consolidation Control Checks", 8,
          "dbt control checks (sql/10_added_controls.sql) run on the subsidiaries' books and the US GL; exceptions listed below each check.")
    header(ws, 3, ["Check", "Control", "What it tests", "Exceptions", "Result"], [10, 40, 80, 12, 14, 18, 18, 18])
    cat = {cid: (ctl, what) for cid, ctl, what in con.sql(
        "select check_id, control, what_it_tests from close_support.control_checks_catalog where check_id like 'IC-%' order by check_id").fetchall()}
    have = {t for (t,) in con.sql("select table_name from information_schema.tables where table_schema = 'control_check_results'").fetchall()}
    summary, r = {}, 3
    details = []
    for cid in IC_CHECKS:
        r += 1
        ctl, what = cat.get(cid, ("", ""))
        ws[f"A{r}"], ws[f"B{r}"], ws[f"C{r}"] = cid, ctl, what
        ws[f"C{r}"].alignment = Alignment(wrap_text=True, vertical="top")
        t = "cc_" + cid.lower().replace("-", "_")
        df = con.sql(f"select * from control_check_results.{t}").df() if t in have else None
        details.append((cid, ctl, df, r))
        summary[cid] = r
    box(ws, 4, r, 5)
    r += 2
    for cid, ctl, df, srow in details:
        section(ws, r, f"{cid}  {ctl}", 8)
        r += 1
        if df is None:
            ws[f"A{r}"] = "Not run"
            ws[f"D{srow}"] = None
            ws[f"E{srow}"] = "Not run"
            r += 2
            continue
        if df.empty:
            ws[f"A{r}"] = "No exceptions"
            ws[f"A{r}"].font = Font(italic=True, color=GREEN_FONT)
            ws[f"D{srow}"] = 0
        else:
            header(ws, r, list(df.columns))
            h = r
            for row in df.itertuples(index=False):
                r += 1
                for c, v in enumerate(row, start=1):
                    v = v.item() if hasattr(v, "item") else v
                    v = None if (isinstance(v, float) and v != v) else v
                    if hasattr(v, "isoformat") and not isinstance(v, (str, date)):
                        v = v.date() if hasattr(v, "date") else v
                    cell = ws.cell(row=r, column=c, value=v)
                    if isinstance(v, float):
                        cell.number_format = MONEY
                    elif isinstance(v, date):
                        cell.number_format = DATE
            box(ws, h + 1, r, len(df.columns))
            ws[f"D{srow}"] = f"=ROWS(A{h + 1}:A{r})"
            link(ws[f"A{srow}"], CC, f"A{h}", cid)
        ws[f"E{srow}"] = f'=IF(D{srow}=0,"✅ Pass","❌ Fail")'
        r += 2
    pass_fail(ws, f"E4:E{3 + len(IC_CHECKS)}", "E4")
    return summary


# ------------------------------------------------------------------ proposed JEs

def build_pje(wb, con, ents, icr_ws, icr_at, item_rows, period):
    ws = wb.create_sheet(PJE)
    title(ws, f"Proposed Journal Entries - Intercompany {period}", 12,
          "Entries in the books where the error sits (US parent or subsidiary). USD effect at the closing rate drives 'After proposed "
          "JEs' on the IC Reconciliation. Debit +, credit -.")
    header(ws, 3, ["JE", "Entity", "Local Account", "Account Name", "Debit (local)", "Credit (local)", "Currency", "Rate",
                   "USD Effect", "Global Account", "Pair Affected", "Reason / Source"],
           [12, 8, 11, 44, 16, 16, 9, 11, 16, 11, 12, 60])
    coa = {}
    for ent, la, ln, ga in con.sql("select entity_id, local_account, local_account_name, global_account from entities.chart_of_accounts_local order by local_account").fetchall():
        coa.setdefault((ent, ga), (la, ln))
    have03 = con.sql("select count(*) from information_schema.tables where table_schema = 'control_check_results' and table_name = 'cc_ic_03'").fetchall()[0][0]
    r, entries, je_links, n = 3, [], {}, 0

    def line(je, ent, acct, name, amt, ccy, rate, glob, pair, reason):
        nonlocal r
        r += 1
        ws[f"A{r}"], ws[f"B{r}"], ws[f"C{r}"], ws[f"D{r}"] = je, ent, acct, name
        ws[f"E{r}"] = f"=MAX({amt},0)"
        ws[f"F{r}"] = f"=MAX(-({amt}),0)"
        ws[f"G{r}"], ws[f"H{r}"] = ccy, rate
        ws[f"I{r}"] = f"=ROUND((E{r}-F{r})*H{r},2)"
        ws[f"J{r}"], ws[f"K{r}"], ws[f"L{r}"] = glob, pair, reason
        return r

    def new_id():
        nonlocal n
        n += 1
        return f"PJE-{n:02d}"

    # 1. US parent accrues subsidiary invoices it has not booked (cutoff)
    for ri, pid, typ, ref in item_rows:
        if typ.startswith("Recorded by the subsidiary") and pid.endswith("-TRADE"):
            ent = pid.split("-")[0]
            je, first = new_id(), r + 1
            line(je, "US00", "6250", "Intercompany R&D and Shared Services Fees", f"{qs(ICR)}!E{ri}", "USD", 1, "6250", f"{ent}-PL",
                 f"{ref}: {ents[ent + '01']['name']} booked its month-end services invoice; the US has not - accrue it (cutoff)")
            line(je, "US00", "2900", "Due to Affiliates", f"-{qs(ICR)}!E{ri}", "USD", 1, "2900", pid, f"{ref}: intercompany payable")
            entries.append((je, first, r))
            for rj, pj, tj, rf in item_rows:
                if rf == ref and tj.startswith("Recorded by the subsidiary"):
                    je_links[rj] = first
    # 2./3. per subsidiary: reclass entries coded outside the IC account, then remeasure USD balances at the closing rate
    for ent, e in ents.items():
        pay_acct, pay_name = coa.get((ent, "2900"), (None, None))
        fx_acct, fx_name = coa.get((ent, "7200"), (None, None))
        mis = con.sql(f"""select local_account, local_account_name, -local_amount, -usd_amount, reference, period from entities.ic_schedule
                          where entity_id = '{ent}' and period <= '{period}' and line_type <> 'Asset purchase'
                            and global_account not in ('1900','1910','2900','2910','3000','4500','5900','7110')""").fetchall()
        reclass = None
        if mis and pay_acct:
            acct, nm, local_amt, usd, ref, per = mis[0]
            je, first = new_id(), r + 1
            line(je, ent, acct, nm, float(local_amt), e["ccy"], f"={e['close']}", coa_global(con, ent, acct), "",
                 f"{ref} (IC schedule {per}): intercompany entry credited to {nm.lower()} - reclass to the intercompany payable")
            line(je, ent, pay_acct, pay_name, f"-E{first}+F{first}", e["ccy"], f"={e['close']}", "2900", f"{ent[:2]}-TRADE",
                 f"{ref}: intercompany payable (USD {usd:,.2f})")
            entries.append((je, first, r))
            reclass = (first, r, float(usd))
            for rj, pj, tj, rf in item_rows:
                if rf == ref and tj.startswith("Subsidiary coded"):
                    je_links[rj] = first
        ic03 = con.sql(f"select local_account, local_balance, usd_balance from control_check_results.cc_ic_03 where entity_id = '{ent}'").fetchall() if have03 else []
        if ic03 and fx_acct:
            je, first = new_id(), r + 1
            lines = []
            for acct, local_bal, usd_bal in sorted(ic03):
                usd_total, local_adj = float(usd_bal), ""
                if acct == pay_acct and reclass:
                    usd_total -= reclass[2]
                    local_adj = f"+(E{reclass[1]}-F{reclass[1]})"
                lines.append((acct, f"(ROUND({usd_total}/{e['close']},2)-({float(local_bal)}{local_adj}))"))
            line(je, ent, fx_acct, fx_name, "-(" + "+".join(a for _, a in lines) + ")", e["ccy"], f"={e['close']}", "7200", "",
                 "Remeasure USD-denominated intercompany balances at the closing rate (ASC 830); not booked by the provider")
            for acct, amt in lines:
                g = coa_global(con, ent, acct)
                line(je, ent, acct, local_name(con, ent, acct), amt, e["ccy"], f"={e['close']}", g,
                     f"{ent[:2]}-TRADE" if g == "2900" else f"{ent[:2]}-LOAN", f"Remeasure {acct} to USD balance / closing rate")
            entries.append((je, first, r))
            for rj, pj, tj, rf in item_rows:
                if pj.startswith(ent[:2]) and tj.startswith("USD balance not remeasured"):
                    je_links[rj] = first
    last = max(r, 4)
    box(ws, 4, last, 12)
    fmt(ws, 4, last, [5, 6, 9], MONEY)
    fmt(ws, 4, last, [8], RATE)
    for je, a, b in entries:
        r += 1
        ws[f"D{r}"] = f"{je} total (debits = credits)"
        ws[f"E{r}"], ws[f"F{r}"] = f"=SUM(E{a}:E{b})", f"=SUM(F{a}:F{b})"
        ws[f"I{r}"] = f'=IF(ROUND(E{r}-F{r},2)=0,"Balanced","Out of balance")'
        for c in "DEFI":
            ws[f"{c}{r}"].font = Font(bold=True)
        fmt(ws, r, r, [5, 6], MONEY)
    r += 2
    section(ws, r, "Items reviewed - no entry proposed here", 12)
    for ri, pid, typ, ref in item_rows:
        if "cash in transit" in typ:
            r += 1
            ws[f"A{r}"], ws[f"B{r}"] = "-", "CONSOL"
            ws[f"D{r}"] = f"{ref}: wired by the US before the close, received by the subsidiary after it"
            ws[f"L{r}"] = "Cash in transit - consolidation adjustment (Eliminations tab); no entry in either entity's books"
            link(ws[f"A{r}"], ELIM, "A4", "See Eliminations")
    r += 1
    ws[f"A{r}"], ws[f"B{r}"] = "-", "CONSOL"
    ws[f"D{r}"] = "Unrealized profit on systems sold to Europe (and the depreciation on it)"
    ws[f"L{r}"] = "Recurring consolidation entry (Eliminations tab, from IC Fixed Assets); no entry in either entity's books"
    link(ws[f"A{r}"], FAT, "A1", "See IC Fixed Assets")
    for ri, pid, typ, ref in item_rows:
        cell = icr_ws[f"G{ri}"]
        if ri in je_links:
            link(cell, PJE, f"A{je_links[ri]}", ws[f"A{je_links[ri]}"].value)
            icr_ws[f"F{ri}"] = "Proposed JE"
        elif "cash in transit" in typ:
            link(cell, ELIM, "A4", "Eliminations (ADJ)")
            icr_ws[f"F{ri}"] = "Consolidation adjustment"
    return {"pair": f"{qs(PJE)}!$K$4:$K${last}", "usd": f"{qs(PJE)}!$I$4:$I${last}"}


def coa_global(con, ent, acct):
    return con.sql(f"select global_account from entities.chart_of_accounts_local where entity_id = '{ent}' and local_account = '{acct}'").fetchall()[0][0]


def local_name(con, ent, acct):
    return con.sql(f"select local_account_name from entities.chart_of_accounts_local where entity_id = '{ent}' and local_account = '{acct}'").fetchall()[0][0]


# ------------------------------------------------------------------ assets bought from an affiliate (unrealized profit)

def build_fixed_assets(wb, con, close):
    ws = wb.create_sheet(FAT)
    title(ws, "Systems Bought from the Parent - Unrealized Profit (USD)", 14,
          "Buyer's fixed-asset register (provider deliverable) and the seller's cost (NetSuite 5056 by invoice). The markup is not "
          "realized by the group until the systems are depreciated: eliminate it from fixed assets and reverse depreciation on it.")
    ws["A3"], ws["C3"] = "Close date", date.fromisoformat(close)
    ws["C3"].number_format = DATE
    ws["A3"].font = Font(bold=True)
    header(ws, 5, ["Asset", "Description", "Buyer", "Invoice", "Acquired", "Depreciation Starts", "Life (months)",
                   "Transfer Price (register)", "US Cost (NetSuite)", "Markup", "Sold This Year?", "Months Before This Year",
                   "Months This Year", "Markup Depreciation - Prior Years", "Markup Depreciation - This Year"],
           [12, 38, 8, 15, 12, 12, 9, 17, 17, 15, 10, 11, 11, 17, 17])
    rows = con.sql("""select asset_id, description, entity_id, invoice_reference, acquisition_date, depreciation_start_period,
                             useful_life_months, transfer_price_usd, us_cost, months_prior, months_this_year
                      from consolidation.consol_unrealized_profit order by asset_id""").fetchall()
    at = {}
    for r, (aid, desc, ent, inv, acq, dsp, life, tp, cost, mp, mt) in enumerate(rows, start=6):
        for col, v in zip("ABCDEFG", (aid, desc, ent, inv, acq, dsp, int(life))):
            ws[f"{col}{r}"] = v
        ws[f"E{r}"].number_format = DATE
        ws[f"H{r}"], ws[f"I{r}"] = float(tp), float(cost)
        ws[f"J{r}"] = f"=H{r}-I{r}"
        ws[f"K{r}"] = f'=IF(YEAR(E{r})=YEAR($C$3),"Yes","No")'
        ws[f"L{r}"], ws[f"M{r}"] = int(mp), int(mt)
        ws[f"N{r}"] = f"=ROUND(J{r}/G{r}*L{r},2)"
        ws[f"O{r}"] = f"=ROUND(J{r}/G{r}*M{r},2)"
        at[aid] = r
    last = 5 + len(rows)
    box(ws, 6, last, 15)
    fmt(ws, 6, last + 1, [8, 9, 10, 14, 15], MONEY)
    t = last + 1
    ws[f"B{t}"] = "Total"
    for col in "HIJNO":
        ws[f"{col}{t}"] = f"=SUM({col}6:{col}{last})"
        ws[f"{col}{t}"].font = Font(bold=True)
    ws[f"B{t + 2}"] = "Unrealized profit remaining in group fixed assets (markup less markup depreciation)"
    ws[f"J{t + 2}"] = f"=J{t}-N{t}-O{t}"
    ws[f"J{t + 2}"].number_format, ws[f"J{t + 2}"].font = MONEY, Font(bold=True)
    ws.freeze_panes = "C6"
    return at


# ------------------------------------------------------------------ consolidation face

def build_face(ws, con, close, ents, us, elim, checks, icr_tot, period):
    checks_desc = dict(con.sql("select check_id, control from close_support.control_checks_catalog where check_id like 'IC-%'").fetchall())
    subs = list(ents)
    ecol = {e: chr(ord("D") + i) for i, e in enumerate(subs)}          # US00 in C, one column per subsidiary
    cmb = chr(ord("D") + len(subs))
    elc, cons, note = chr(ord(cmb) + 1), chr(ord(cmb) + 2), chr(ord(cmb) + 3)
    vcols = ["C"] + [ecol[e] for e in subs] + [cmb, elc, cons]
    ncols = ord(note) - 64
    title(ws, f"Curiosity AI - Consolidated Financial Statements {period} (USD)", ncols,
          "US parent and subsidiaries translated to USD (ASC 830), intercompany and unrealized profit eliminated (ASC 810). "
          "Balance sheet at the close; income statement year to date. Liabilities, equity and income shown positive.")
    ws["A3"], ws["C3"] = "Balance sheet date", date.fromisoformat(close)
    ws["C3"].number_format = DATE
    ws["A3"].font = Font(bold=True)
    for r, lab in enumerate(["Prepared by", "Date prepared", "Reviewed by", "Date reviewed"], start=3):
        ws.cell(row=r, column=ncols - 2, value=lab).font = Font(bold=True)
        ws.cell(row=r, column=ncols - 1).fill = PatternFill("solid", fgColor=INPUT)
        ws.cell(row=r, column=ncols - 1).border = BOX
    hdr = 8
    header(ws, hdr, ["Account", "Description", "US00 Curiosity AI, Inc."] + [f"{e} {ents[e]['short']} (USD)" for e in subs]
           + ["Combined", "Eliminations", "Consolidated", "Notes"], [10, 50, 19] + [18] * len(subs) + [19, 17, 19, 36])
    accts = con.sql("""select account, account_name, account_type from consolidation.consol_tb
                       union select account, account_name, account_type from consolidation.consol_global_accounts
                       where account in ('1900','1910','1950','1999','2900','2910','3200')
                       order by account""").fetchall()
    name = {a: n for a, n, _ in accts}
    typ = {a: t for a, _, t in accts}
    cur_a = lambda a: a < "1700" or a in ("1900", "1999")                         # noqa: E731
    cur_l = lambda a: a in B.CURRENT_LIABS or a == "2900"                         # noqa: E731
    by = lambda *t: [a for a in name if typ[a] in t]                              # noqa: E731
    r, at = hdr, {}

    def label(r, text, indent=0, bold=False):
        c = ws.cell(row=r, column=2, value=text)
        c.font, c.alignment = Font(bold=bold), Alignment(indent=indent)

    def borders(r, style=None):
        for c in range(1, ncols + 1):
            ws.cell(row=r, column=c).border = style or BOX

    def acct_row(a, sign):
        nonlocal r
        r += 1
        ws[f"A{r}"] = a
        label(r, name[a], indent=2)
        sg = "-" if sign < 0 else ""
        ws[f"C{r}"] = f'={sg}SUMIFS({us["bal"]},{us["acct"]},"{a}")'
        for e in subs:
            ws[f"{ecol[e]}{r}"] = f'={sg}SUMIFS({ents[e]["usd"]},{ents[e]["global"]},"{a}")'
        ws[f"{cmb}{r}"] = "=" + "+".join(f"{c}{r}" for c in ["C"] + [ecol[e] for e in subs])
        ws[f"{elc}{r}"] = f'={sg}SUMIFS({elim["amt"]},{elim["acct"]},"{a}")'
        ws[f"{cons}{r}"] = f"={cmb}{r}+{elc}{r}"
        for col in vcols:
            ws[f"{col}{r}"].number_format = MONEY
        borders(r)
        at[a] = r
        return r

    def total(text, rows, level=1, key=None):
        nonlocal r
        r += 1
        label(r, text, indent=1 if level == 1 else 0, bold=True)
        for col in vcols:
            c = ws[f"{col}{r}"]
            c.value = ("=" + "+".join(f"{col}{x}" for x in rows)) if rows else 0
            c.number_format, c.font = MONEY, Font(bold=True)
            c.border = Border(top=Side(style="thin"), bottom=Side(style="double" if level == 0 else "thin"))
        if key:
            at[key] = r
        return r

    def formula_row(text, f, bold=True, indent=1):
        nonlocal r
        r += 1
        label(r, text, indent=indent, bold=bold)
        for col in vcols:
            ws[f"{col}{r}"] = f(col)
            ws[f"{col}{r}"].number_format, ws[f"{col}{r}"].font = MONEY, Font(bold=bold)
        return r

    def heading(text):
        nonlocal r
        r += 1
        label(r, text, bold=True)
        borders(r, Border(bottom=Side(style="medium", color=NAVY)))

    def group(text, accts, sign):
        nonlocal r
        r += 1
        label(r, text, indent=1, bold=True)
        rows = [acct_row(a, sign) for a in accts]
        return total(f"Total {text.lower()}", rows)

    A = by("Asset", "Contra-Asset")
    L = by("Liability")
    heading("ASSETS")
    ca = group("Current assets", [a for a in A if cur_a(a)], 1)
    nca = group("Non-current assets", [a for a in A if not cur_a(a)], 1)
    ta = total("TOTAL ASSETS", [ca, nca], level=0)
    heading("LIABILITIES")
    cl = group("Current liabilities", [a for a in L if cur_l(a)], -1)
    ncl = group("Non-current liabilities", [a for a in L if not cur_l(a)], -1)
    tl = total("TOTAL LIABILITIES", [cl, ncl], level=0)
    heading("EQUITY")
    r += 1
    label(r, "Shareholders' equity", indent=1, bold=True)
    eq_rows = [acct_row(a, -1) for a in by("Equity")]
    r += 1
    label(r, "Net income (loss) - current year", indent=2)
    ni_row = r
    borders(r)
    te = total("TOTAL EQUITY", eq_rows + [ni_row], level=0)
    tle = total("TOTAL LIABILITIES AND EQUITY", [tl, te], level=0)
    bs_chk = formula_row("Check: total assets - total liabilities and equity (must be 0)", lambda c: f"=ROUND({c}{ta}-{c}{tle},2)", indent=0)
    r += 1
    heading("INCOME STATEMENT - YEAR TO DATE")
    rev = group("Revenue", by("Revenue"), -1)
    cogs = group("Cost of revenue", by("Cost of Revenue"), 1)
    gp = formula_row("Gross profit", lambda c: f"={c}{rev}-{c}{cogs}")
    opx = group("Operating expenses", by("Operating Expense"), 1)
    oi = formula_row("Operating income (loss)", lambda c: f"={c}{gp}-{c}{opx}")
    oth_i = group("Other income", by("Other Income"), -1)
    oth_e = group("Other expense (incl. FX)", by("Other Expense"), 1)
    tax = group("Income tax", by("Income Tax"), 1)
    ni = formula_row("NET INCOME (LOSS)", lambda c: f"={c}{oi}+{c}{oth_i}-{c}{oth_e}-{c}{tax}", indent=0)
    for col in vcols:
        ws[f"{col}{ni}"].border = Border(top=Side(style="thin"), bottom=Side(style="double"))
        ws[f"{col}{ni_row}"] = f"={col}{ni}"
        ws[f"{col}{ni_row}"].number_format = MONEY
    # ---- checks
    r += 2
    heading("CONTROL CHECKS")
    res, src = cons, note
    header(ws, r + 1, ["Check", "Description", "Value"] + [""] * (ord(res) - ord("D")) + ["Result", "Source"])
    r += 1
    ic_rows = ",".join(f"ABS({cons}{at[a]})" for a in IC_ACCOUNTS if a in at)
    rows = [
        ("C-1", "Each subsidiary trial balance is in balance (local currency)", "=" + "+".join(f"ABS({ents[e]['local_total']})" for e in subs), FACE),
        ("C-2", "US parent trial balance is in balance", f"=ABS({us['total']})", USTB),
        ("C-3", "Consolidated balance sheet balances (all columns)", f"=SUMPRODUCT(ABS(C{bs_chk}:{cons}{bs_chk}))", FACE),
        ("C-4", "Eliminations net to zero", f"=ABS({elim['total']})", ELIM),
        ("C-5", "Intercompany accounts fully eliminated (consolidated balance = 0)", f"=MAX({ic_rows})" if ic_rows else "=0", ELIM),
        ("C-6", "Intercompany out-of-balance (1999 suspense) = 0", f"=ABS({cons}{at['1999']})" if "1999" in at else "=0", ICR),
        ("C-7", "Intercompany differences after proposed JEs = 0", f"=ABS({qs(ICR)}!L{icr_tot})", PJE),
    ]
    first = r + 1
    for cid, desc, f, sheet in rows:
        r += 1
        ws[f"A{r}"], ws[f"B{r}"], ws[f"C{r}"] = cid, desc, f
        ws[f"C{r}"].number_format = MONEY
        ws[f"{res}{r}"] = f'=IF(ROUND(C{r},2)<=0.05,"✅ Pass","❌ Fail")'
        link(ws[f"{src}{r}"], sheet, "A1", sheet)
    for cid in IC_CHECKS:
        r += 1
        sr = checks[cid]
        ws[f"A{r}"], ws[f"B{r}"] = cid, checks_desc.get(cid, cid)
        ws[f"C{r}"] = f"={qs(CC)}!D{sr}"
        ws[f"C{r}"].number_format = "0"
        ws[f"{res}{r}"] = f"={qs(CC)}!E{sr}"
        link(ws[f"{src}{r}"], CC, f"A{sr}", f"{CC} - {cid}")
    for rr in range(first, r + 1):
        borders(rr)
    pass_fail(ws, f"{res}{first}:{res}{r}", f"{res}{first}")
    ws.freeze_panes = f"C{hdr + 1}"


# ------------------------------------------------------------------ main

def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--close", default=os.environ.get("CLOSE_DATE") or B.last_month_end())
    ap.add_argument("--db", default=os.path.join(ROOT, "warehouse", "curiosity.duckdb"))
    ap.add_argument("--out", default=os.path.join(ROOT, "ci", "out"))
    ap.add_argument("--upload", action="store_true")
    a = ap.parse_args()
    period = a.close[:7]
    con = duckdb.connect(a.db, read_only=True)
    wb = Workbook()
    face = wb.active
    face.title = FACE
    icr_ws_placeholder = wb.create_sheet(ICR)                 # tab order: face, IC rec, eliminations, then the sources
    wb.remove(icr_ws_placeholder)
    subs = [(e, n.replace("Curiosity AI ", "").split(" ")[0], c) for e, n, c in con.sql(
        "select entity_id, entity_name, functional_currency from entities.entities where coalesce(parent_entity_id, '') <> '' order by incorporated").fetchall()]
    for e, short, _ in subs:
        ENT_TAB[e], SCH_TAB[e] = f"{e} {short} TB", f"{e} IC Schedule"
    fx_at, fx_col = build_fx(wb, con, period, subs)
    us = build_us_tb(wb, con)
    ents = {}
    for e, short, _ in subs:
        ents[e] = build_entity(wb, con, e, period, fx_at, fx_col)
        ents[e]["short"] = short
    build_us_detail(wb, con)
    for e, _, _ in subs:
        build_schedule(wb, con, e, period, ents[e])
    fa_at = build_fixed_assets(wb, con, a.close)
    icr_ws, icr_at, item_rows, (f1, l1, icr_tot) = build_icr(wb, con, ents)
    elim = build_elims(wb, con, icr_at, item_rows, fa_at)
    checks = build_checks(wb, con)
    pje = build_pje(wb, con, ents, icr_ws, icr_at, item_rows, period)
    transit = {pid: ri for ri, pid, typ, _ in item_rows if "cash in transit" in typ}
    for pid, r in icr_at.items():
        adj = f"-E{transit[pid]}" if pid in transit else ""
        icr_ws[f"L{r}"] = f'=ROUND(H{r}{adj}+SUMIFS({pje["usd"]},{pje["pair"]},A{r}),2)'
    build_face(face, con, a.close, ents, us, elim, checks, icr_tot, period)
    order = [FACE, ICR, ELIM, FAT, USTB, USIC] + [t for e, _, _ in subs for t in (ENT_TAB[e], SCH_TAB[e])] + [FXT, CC, PJE]
    wb._sheets = [wb[n] for n in order]
    name = f"Consolidation - Entities & Intercompany {period}"
    os.makedirs(a.out, exist_ok=True)
    path = os.path.join(a.out, name + ".xlsx")
    wb.save(path)
    print(f"Workbook: {path}")
    if a.upload:
        from drive import RECON, arrange, upload
        url = upload(path, RECON + [period], name)
        print(f"Google Drive: {url}")
        arrange(RECON + [period])
        if os.environ.get("GITHUB_STEP_SUMMARY"):
            with open(os.environ["GITHUB_STEP_SUMMARY"], "a") as f:
                f.write(f"\n### {name}\n\n[Open in Google Sheets]({url})\n")


if __name__ == "__main__":
    main()
