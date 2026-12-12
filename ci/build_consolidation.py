#!/usr/bin/env python3
"""Consolidation workbook: US parent + international subsidiaries (Taiwan, Europe), intercompany eliminations.

Formula-driven. The typed-in values are source data (each entity's trial balance, FX rates, the US GL by counterparty,
control-check exceptions); translation, the CTA, the intercompany reconciliation, eliminations, the consolidated
statements and every check are formulas.

Tabs
  Consolidation        consolidated balance sheet and income statement: US00 | TW01 | EU01 | combined | eliminations |
                       consolidated, with control checks (Pass / Fail)
  IC Reconciliation    intercompany balances by entity pair, reconciling items, unexplained, status, after proposed JEs
  Eliminations         consolidation entries driven by the IC Reconciliation (differences to intercompany suspense)
  US00 TB              US parent trial balance at the close (NetSuite export)
  US00 IC Detail       US intercompany detail by trading partner (NetSuite export)
  TW01 Taiwan TB       provider's local trial balance (TWD) translated to USD: BS closing rate, P&L monthly average,
                       equity historical
  TW01 IC Schedule     provider's intercompany schedule by trading partner, tied to its TB
  EU01 Europe TB / EU01 IC Schedule   same for EUR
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
ENT_TAB = {"TW01": "TW01 Taiwan TB", "EU01": "EU01 Europe TB"}
SCH_TAB = {"TW01": "TW01 IC Schedule", "EU01": "EU01 IC Schedule"}
USIC = "US00 IC Detail"
IC_ACCOUNTS = ["1900", "1910", "1950", "2900", "2910", "4110", "4500", "5900", "6250", "7110"]
IC_CHECKS = ["IC-01", "IC-02", "IC-03", "IC-04", "IC-05", "IC-06"]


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

def build_fx(wb, con, period):
    ws = wb.create_sheet(FXT)
    title(ws, f"FX Rates - USD per 1 unit of currency, {period[:4]} through {period}", 5,
          "Monthly average rate (P&L translation) and month-end closing rate (balance sheet translation and remeasurement).")
    header(ws, 3, ["Period", "TWD Average", "TWD Closing", "EUR Average", "EUR Closing"], [12, 16, 16, 16, 16])
    rows = con.sql(f"""select period, max(case when currency = 'TWD' then average_rate end), max(case when currency = 'TWD' then closing_rate end),
                              max(case when currency = 'EUR' then average_rate end), max(case when currency = 'EUR' then closing_rate end)
                       from entities.fx_rates where period between '{period[:4]}-01' and '{period}' group by 1 order by 1""").fetchall()
    at = {}
    for r, row in enumerate(rows, start=4):
        ws.cell(row=r, column=1, value=row[0])
        for c, x in enumerate(row[1:], start=2):
            ws.cell(row=r, column=c, value=float(x)).number_format = RATE
        at[row[0]] = r
    box(ws, 4, 3 + len(rows), 5)
    ws.freeze_panes = "B4"
    col = {"TWD": ("B", "C"), "EUR": ("D", "E")}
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

def build_elims(wb, con, icr_at, item_rows):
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
    eu = ents["EU01"]
    ic03 = {a: (float(l), float(u)) for a, l, u in con.sql(
        "select local_account, local_balance, usd_balance from control_check_results.cc_ic_03 where entity_id = 'EU01'").fetchall()} \
        if con.sql("select count(*) from information_schema.tables where table_schema = 'control_check_results' and table_name = 'cc_ic_03'").fetchall()[0][0] else {}
    mis = con.sql(f"""select local_account, local_account_name, -local_amount as local_amt, -usd_amount as usd, reference, period
                      from entities.ic_schedule where entity_id = 'EU01' and period <= '{period}'
                        and global_account not in ('1900','1910','2900','2910','3000','4500','5900','7110')""").fetchall()
    item_at = {(pid, typ.split(" ")[0]): (r, ref) for r, pid, typ, ref in item_rows}
    r, entries, je_links = 3, [], {}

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

    # PJE-01: US parent accrues the Taiwan invoice it has not booked
    t = item_at.get(("TW-TRADE", "Recorded"))
    if t:
        ri, ref = t
        first = r + 1
        line("PJE-01", "US00", "6250", "Intercompany R&D Service Fees", f"{qs(ICR)}!E{ri}", "USD", 1, "6250", "TW-PL",
             f"{ref}: Taiwan booked the October R&D services invoice on 10/31; the US has not - accrue it (cutoff)")
        line("PJE-01", "US00", "2900", "Due to Affiliates", f"-{qs(ICR)}!E{ri}", "USD", 1, "2900", "TW-TRADE", f"{ref}: intercompany payable")
        entries.append(("PJE-01", first, r))
        je_links[ri] = first
        pl = item_at.get(("TW-PL", "Recorded"))
        if pl:
            je_links[pl[0]] = first
    # PJE-02: Europe reclasses interest booked to trade creditors
    if mis:
        acct, nm, local_amt, usd, ref, je = mis[0]
        tr = item_at.get(("EU-TRADE", "Subsidiary"), (None, None))[0]
        first = r + 1
        line("PJE-02", "EU01", acct, nm, float(local_amt), "EUR", f"={eu['close']}", "2000", "",
             f"{ref} (IC schedule {je}): loan interest credited to trade creditors - reclass to the intercompany payable")
        line("PJE-02", "EU01", "2400", "Intercompany payable - Curiosity AI, Inc. (USD)", f"-E{first}+F{first}", "EUR", f"={eu['close']}", "2900", "EU-TRADE",
             f"{ref}: intercompany payable (USD {usd:,.2f})")
        entries.append(("PJE-02", first, r))
        pje02 = (first, r, float(usd))
        if tr:
            je_links[tr] = first
    else:
        pje02 = None
    # PJE-03: Europe remeasures USD balances at the October closing rate (after PJE-02)
    if ic03:
        first = r + 1
        lines = []
        for acct, (local_bal, usd_bal) in sorted(ic03.items()):
            usd_total, local_adj = usd_bal, ""
            if acct == "2400" and pje02:
                usd_total = usd_bal - pje02[2]
                local_adj = f"+(E{pje02[1]}-F{pje02[1]})"
            target = f"ROUND({usd_total}/{eu['close']},2)"
            lines.append((acct, f"({target}-({local_bal}{local_adj}))"))
        fx_amt = "-(" + "+".join(a for _, a in lines) + ")"
        line("PJE-03", "EU01", "7100", "Foreign exchange (gain) loss", fx_amt, "EUR", f"={eu['close']}", "7200", "",
             "Remeasure USD-denominated intercompany balances at the October closing rate (ASC 830); not booked by the provider")
        for acct, amt in lines:
            nm = "Intercompany payable - Curiosity AI, Inc. (USD)" if acct == "2400" else "Intercompany loan payable - Curiosity AI, Inc. (USD)"
            line("PJE-03", "EU01", acct, nm, amt, "EUR", f"={eu['close']}", "2900" if acct == "2400" else "2910",
                 "EU-TRADE" if acct == "2400" else "EU-LOAN", f"Remeasure {acct} to USD balance / closing rate")
        entries.append(("PJE-03", first, r))
        for pid in ("EU-TRADE", "EU-LOAN"):
            x = item_at.get((pid, "USD"))
            if x:
                je_links[x[0]] = first
    last = r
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
    # hyperlinks from the IC Reconciliation items to the entries
    for ri, pid, typ, ref in item_rows:
        cell = icr_ws[f"G{ri}"]
        if ri in je_links:
            link(cell, PJE, f"A{je_links[ri]}", ws[f"A{je_links[ri]}"].value)
            icr_ws[f"F{ri}"] = "Proposed JE"
        elif "cash in transit" in typ:
            link(cell, ELIM, "A4", "Eliminations (ADJ)")
            icr_ws[f"F{ri}"] = "Consolidation adjustment"
    return {"pair": f"{qs(PJE)}!$K$4:$K${last}", "usd": f"{qs(PJE)}!$I$4:$I${last}"}


# ------------------------------------------------------------------ consolidation face

def build_face(ws, con, close, ents, us, elim, checks, icr_tot, period):
    checks_desc = dict(con.sql("select check_id, control from close_support.control_checks_catalog where check_id like 'IC-%'").fetchall())
    title(ws, f"Curiosity AI - Consolidated Financial Statements {period} (USD)", 9,
          "US parent and subsidiaries translated to USD (ASC 830), intercompany eliminated (ASC 810). Balance sheet at the close; "
          "income statement year to date. Liabilities, equity and income shown positive.")
    ws["A3"], ws["C3"] = "Balance sheet date", date.fromisoformat(close)
    ws["C3"].number_format = DATE
    ws["A3"].font = Font(bold=True)
    for r, lab in enumerate(["Prepared by", "Date prepared", "Reviewed by", "Date reviewed"], start=3):
        ws.cell(row=r, column=6, value=lab).font = Font(bold=True)
        ws.cell(row=r, column=7).fill = PatternFill("solid", fgColor=INPUT)
        ws.cell(row=r, column=7).border = BOX
    hdr = 8
    header(ws, hdr, ["Account", "Description", "US00 Curiosity AI, Inc.", "TW01 Taiwan (USD)", "EU01 Europe (USD)", "Combined",
                     "Eliminations", "Consolidated", "Notes"], [10, 50, 19, 18, 18, 19, 17, 19, 40])
    accts = con.sql("""select account, account_name, account_type from consolidation.consol_tb
                       union select account, account_name, account_type from consolidation.consol_global_accounts
                       where account in ('1900','1910','1950','1999','2900','2910','3200')
                       order by account""").fetchall()
    name = {a: n for a, n, _ in accts}
    typ = {a: t for a, _, t in accts}
    cur_a = lambda a: a < "1700" or a in ("1900", "1999")                         # noqa: E731
    cur_l = lambda a: a in B.CURRENT_LIABS or a == "2900"                         # noqa: E731
    A = [a for a in name if typ[a] in ("Asset", "Contra-Asset")]
    L = [a for a in name if typ[a] == "Liability"]
    E = [a for a in name if typ[a] == "Equity"]
    by = lambda *t: [a for a in name if typ[a] in t]                              # noqa: E731
    r = hdr
    at = {}

    def label(r, text, indent=0, bold=False):
        c = ws.cell(row=r, column=2, value=text)
        c.font, c.alignment = Font(bold=bold), Alignment(indent=indent)

    def acct_row(a, sign):
        nonlocal r
        r += 1
        ws[f"A{r}"] = a
        label(r, name[a], indent=2)
        s = "-" if sign < 0 else ""
        ws[f"C{r}"] = f'={s}SUMIFS({us["bal"]},{us["acct"]},"{a}")'
        for col, ent in (("D", "TW01"), ("E", "EU01")):
            ws[f"{col}{r}"] = f'={s}SUMIFS({ents[ent]["usd"]},{ents[ent]["global"]},"{a}")'
        ws[f"F{r}"] = f"=C{r}+D{r}+E{r}"
        ws[f"G{r}"] = f'={s}SUMIFS({elim["amt"]},{elim["acct"]},"{a}")'
        ws[f"H{r}"] = f"=F{r}+G{r}"
        for col in "CDEFGH":
            ws[f"{col}{r}"].number_format = MONEY
        for c in range(1, 10):
            ws.cell(row=r, column=c).border = BOX
        at[a] = r
        return r

    def total(text, rows, level=1, key=None):
        nonlocal r
        r += 1
        label(r, text, indent=1 if level == 1 else 0, bold=True)
        for col in "CDEFGH":
            c = ws[f"{col}{r}"]
            c.value = ("=" + "+".join(f"{col}{x}" for x in rows)) if rows else 0
            c.number_format, c.font = MONEY, Font(bold=True)
            c.border = Border(top=Side(style="thin"), bottom=Side(style="double" if level == 0 else "thin"))
        if key:
            at[key] = r
        return r

    def heading(text):
        nonlocal r
        r += 1
        label(r, text, bold=True)
        for c in range(1, 10):
            ws.cell(row=r, column=c).border = Border(bottom=Side(style="medium", color=NAVY))

    def group(text, accts, sign, key=None):
        nonlocal r
        r += 1
        label(r, text, indent=1, bold=True)
        rows = [acct_row(a, sign) for a in accts]
        return total(f"Total {text.lower()}", rows, key=key)

    # ---- balance sheet
    heading("ASSETS")
    ca = group("Current assets", [a for a in A if cur_a(a)], 1)
    nca = group("Non-current assets", [a for a in A if not cur_a(a)], 1)
    ta = total("TOTAL ASSETS", [ca, nca], level=0, key="TA")
    heading("LIABILITIES")
    cl = group("Current liabilities", [a for a in L if cur_l(a)], -1)
    ncl = group("Non-current liabilities", [a for a in L if not cur_l(a)], -1)
    tl = total("TOTAL LIABILITIES", [cl, ncl], level=0)
    heading("EQUITY")
    r += 1
    label(r, "Shareholders' equity", indent=1, bold=True)
    eq_rows = [acct_row(a, -1) for a in E]
    r += 1
    label(r, "Net income (loss) - current year", indent=2)
    ni_row = r                                                                    # filled once the income statement is laid out
    for c in range(1, 10):
        ws.cell(row=r, column=c).border = BOX
    te = total("TOTAL EQUITY", eq_rows + [ni_row], level=0)
    tle = total("TOTAL LIABILITIES AND EQUITY", [tl, te], level=0)
    r += 1
    label(r, "Check: total assets - total liabilities and equity (must be 0)", bold=False)
    for col in "CDEFGH":
        ws[f"{col}{r}"] = f"=ROUND({col}{ta}-{col}{tle},2)"
        ws[f"{col}{r}"].number_format, ws[f"{col}{r}"].font = MONEY, Font(italic=True, bold=True)
    bs_chk = r
    # ---- income statement
    r += 2
    heading("INCOME STATEMENT - YEAR TO DATE")
    rev = group("Revenue", by("Revenue"), -1)
    cogs = group("Cost of revenue", by("Cost of Revenue"), 1)
    r += 1
    label(r, "Gross profit", indent=1, bold=True)
    for col in "CDEFGH":
        ws[f"{col}{r}"] = f"={col}{rev}-{col}{cogs}"
        ws[f"{col}{r}"].number_format, ws[f"{col}{r}"].font = MONEY, Font(bold=True)
    gp = r
    opx = group("Operating expenses", by("Operating Expense"), 1)
    r += 1
    label(r, "Operating income (loss)", indent=1, bold=True)
    for col in "CDEFGH":
        ws[f"{col}{r}"] = f"={col}{gp}-{col}{opx}"
        ws[f"{col}{r}"].number_format, ws[f"{col}{r}"].font = MONEY, Font(bold=True)
    oi = r
    oth_i = group("Other income", by("Other Income"), -1)
    oth_e = group("Other expense (incl. FX)", by("Other Expense"), 1)
    tax = group("Income tax", by("Income Tax"), 1)
    r += 1
    label(r, "NET INCOME (LOSS)", bold=True)
    for col in "CDEFGH":
        c = ws[f"{col}{r}"]
        c.value = f"={col}{oi}+{col}{oth_i}-{col}{oth_e}-{col}{tax}"
        c.number_format, c.font = MONEY, Font(bold=True)
        c.border = Border(top=Side(style="thin"), bottom=Side(style="double"))
    ni = r
    for col in "CDEFGH":
        ws[f"{col}{ni_row}"] = f"={col}{ni}"
        ws[f"{col}{ni_row}"].number_format = MONEY
    # ---- checks
    r += 2
    heading("CONTROL CHECKS")
    header(ws, r + 1, ["Check", "Description", "Value", "", "", "", "", "Result", "Source"])
    r += 1
    ic_rows = ",".join(f"ABS(H{at[a]})" for a in IC_ACCOUNTS if a in at)
    rows = [
        ("C-1", "Each subsidiary trial balance is in balance (local currency)",
         f"=ABS({ents['TW01']['local_total']})+ABS({ents['EU01']['local_total']})", "Entity TB tabs"),
        ("C-2", "US parent trial balance is in balance", f"=ABS({us['total']})", USTB),
        ("C-3", "Consolidated balance sheet balances (all columns)", f"=SUMPRODUCT(ABS(C{bs_chk}:H{bs_chk}))", "Check row above"),
        ("C-4", "Eliminations net to zero", f"=ABS({elim['total']})", ELIM),
        ("C-5", "Intercompany accounts fully eliminated (consolidated balance = 0)", f"=MAX({ic_rows})" if ic_rows else "=0", ELIM),
        ("C-6", "Intercompany out-of-balance (1999 suspense) = 0", f"=ABS(H{at['1999']})" if "1999" in at else "=0", ICR),
        ("C-7", "Intercompany differences after proposed JEs = 0", f"=ABS({qs(ICR)}!L{icr_tot})", PJE),
    ]
    first = r + 1
    for cid, desc, f, src in rows:
        r += 1
        ws[f"A{r}"], ws[f"B{r}"], ws[f"C{r}"] = cid, desc, f
        ws[f"C{r}"].number_format = MONEY
        ws[f"H{r}"] = f'=IF(ROUND(C{r},2)<=0.05,"✅ Pass","❌ Fail")'
        link(ws[f"I{r}"], src if src in (USTB, ELIM, ICR, PJE) else FACE, "A1", src)
    for cid in IC_CHECKS:
        r += 1
        sr = checks[cid]
        ws[f"A{r}"], ws[f"B{r}"] = cid, checks_desc.get(cid, cid)
        ws[f"C{r}"] = f"={qs(CC)}!D{sr}"
        ws[f"C{r}"].number_format = "0"
        ws[f"H{r}"] = f"={qs(CC)}!E{sr}"
        link(ws[f"I{r}"], CC, f"A{sr}", f"{CC} - {cid}")
    for rr in range(first, r + 1):
        for c in range(1, 10):
            ws.cell(row=rr, column=c).border = BOX
    pass_fail(ws, f"H{first}:H{r}", f"H{first}")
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
    fx_at, fx_col = build_fx(wb, con, period)
    us = build_us_tb(wb, con)
    ents = {e: build_entity(wb, con, e, period, fx_at, fx_col) for e in ("TW01", "EU01")}
    build_us_detail(wb, con)
    for e in ("TW01", "EU01"):
        build_schedule(wb, con, e, period, ents[e])
    icr_ws, icr_at, item_rows, (f1, l1, icr_tot) = build_icr(wb, con, ents)
    elim = build_elims(wb, con, icr_at, item_rows)
    checks = build_checks(wb, con)
    pje = build_pje(wb, con, ents, icr_ws, icr_at, item_rows, period)
    # after proposed JEs: difference less the cash-in-transit adjustment plus the USD effect of the proposed entries
    transit = {pid: ri for ri, pid, typ, _ in item_rows if "cash in transit" in typ}
    for pid, r in icr_at.items():
        adj = f"-{chr(69)}{transit[pid]}" if pid in transit else ""
        icr_ws[f"L{r}"] = f'=ROUND(H{r}{adj}+SUMIFS({pje["usd"]},{pje["pair"]},A{r}),2)'
    build_face(face, con, a.close, ents, us, elim, checks, icr_tot, period)
    order = [FACE, ICR, ELIM, USTB, USIC, ENT_TAB["TW01"], SCH_TAB["TW01"], ENT_TAB["EU01"], SCH_TAB["EU01"], FXT, CC, PJE]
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
