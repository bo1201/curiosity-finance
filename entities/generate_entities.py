#!/usr/bin/env python3
"""Generate the international entity layer: Curiosity AI Taiwan (TWD) and Curiosity AI Europe (EUR).

Deterministic (no randomness): re-running produces identical CSVs.

  entities/entities.csv                   legal entities, functional currency, who keeps the books
  entities/fx_rates.csv                   monthly average and month-end closing rates (USD per 1 unit of currency)
  entities/chart_of_accounts_local.csv    each subsidiary's local chart, mapped to the global (US) chart
  entities/trial_balance_monthly.csv      DELIVERABLE 1: each subsidiary's monthly trial balance (local currency; P&L YTD)
  entities/ic_schedule.csv                DELIVERABLE 2: each subsidiary's intercompany schedule by trading partner
                                          (document USD amount + local amount booked; ties to the TB IC accounts)
  entities/provider_books/journal_entries.csv  the provider's own ledger - NOT delivered or loaded (kept for transparency)
  entities/us_parent/journal_entries.csv  the US parent's side of every intercompany transaction (appended to the US GL)
  entities/us_parent/bank_statement.csv   the matching US bank activity (contributions, loan, settlements)
  entities/us_parent/chart_of_accounts.csv  intercompany accounts added to the US chart

Intercompany flows
  US -> TW   capital contribution (Jan 2025); TW performs R&D for the parent at cost plus 8%, invoiced monthly in USD;
             the parent settles quarterly by wire.
  US -> EU   capital contribution (Mar 2025); the parent charges EU a monthly platform fee (55% of EU's third-party
             revenue, invoiced in USD); USD 1M intercompany loan at 5% (Sep 2025); EU settles semi-annually.

October 2026 intercompany breaks (what the intercompany reconciliation has to surface)
  1. Timing        TW booked its Oct R&D invoice on 10/31; the US has not booked it.
  2. Cash in transit  The US wired the Q3 settlement to TW on 10/30; TW's bank received it 11/2.
  3. FX            EU did not remeasure its USD intercompany payable and loan at the Oct closing rate.
  4. Miscoding     EU booked Oct loan interest to trade creditors instead of the intercompany payable.
"""
from __future__ import annotations

import calendar
import csv
import math
import os
from collections import defaultdict
from datetime import date

HERE = os.path.dirname(os.path.abspath(__file__))
US_DIR = os.path.join(HERE, "us_parent")

PERIODS = [f"{y}-{m:02d}" for y in (2025, 2026) for m in range(1, 13) if f"{y}-{m:02d}" <= "2026-10"]
CLOSE = "2026-10"

US_NAME = "Curiosity AI, Inc."
TW, EU = "TW01", "EU01"
TW_NAME, EU_NAME = "Curiosity AI Taiwan Co., Ltd.", "Curiosity AI Europe B.V."

ENTITIES = [
    ("US00", US_NAME, "United States", "USD", "", "Parent - SaaS, usage and hardware", "2019-03-01", "In-house (NetSuite)", ""),
    (TW, TW_NAME, "Taiwan", "TWD", "US00", "R&D and hardware engineering center (cost plus 8%)", "2025-01-10",
     "Outside accounting provider (Taipei)", "BD3"),
    (EU, EU_NAME, "Netherlands", "EUR", "US00", "EMEA sales and customer support", "2025-02-24",
     "Outside accounting provider (Amsterdam)", "BD3"),
]


def month_end(p: str) -> date:
    y, m = int(p[:4]), int(p[5:])
    return date(y, m, calendar.monthrange(y, m)[1])


def day(p: str, d: int) -> date:
    return date(int(p[:4]), int(p[5:]), d)


def next_period(p: str, n: int = 1) -> str:
    i = int(p[:4]) * 12 + int(p[5:]) - 1 + n
    return f"{i // 12:04d}-{i % 12 + 1:02d}"


# ------------------------------------------------------------------ FX (USD per 1 unit), smooth deterministic paths

def _path(start, end, amp, i, n, phase):
    return start + (end - start) * i / (n - 1) + amp * math.sin(i * 0.9 + phase)


FX = {}
for i, p in enumerate(PERIODS):
    n = len(PERIODS)
    for ccy, (s, e, a, ph) in {"TWD": (0.03050, 0.03185, 0.00028, 0.4), "EUR": (1.0350, 1.1650, 0.0120, 1.1)}.items():
        avg = round(_path(s, e, a, i, n, ph), 6)
        close = round(_path(s, e, a, i + 0.5, n, ph), 6)
        FX[(p, ccy)] = (avg, close)


def avg(p, ccy):
    return FX[(p, ccy)][0]


def close(p, ccy):
    return FX[(p, ccy)][1]


# ------------------------------------------------------------------ charts of accounts

# entity, local account, name, type, statement, global account, translation rate
COA = [
    (TW, "1101", "Cash in bank - TWD", "Asset", "BS", "1000", "Closing"),
    (TW, "1301", "Intercompany receivable - Curiosity AI, Inc. (USD)", "Asset", "BS", "1900", "Closing"),
    (TW, "1601", "Computer and lab equipment", "Asset", "BS", "1700", "Closing"),
    (TW, "1609", "Accumulated depreciation", "Contra-Asset", "BS", "1750", "Closing"),
    (TW, "2101", "Accrued payroll and labor/health insurance", "Liability", "BS", "2110", "Closing"),
    (TW, "2111", "Accounts payable", "Liability", "BS", "2000", "Closing"),
    (TW, "2201", "Income tax payable", "Liability", "BS", "2300", "Closing"),
    (TW, "3101", "Share capital", "Equity", "BS", "3000", "Historical"),
    (TW, "3301", "Retained earnings", "Equity", "BS", "3100", "Historical"),
    (TW, "4101", "Intercompany R&D service revenue", "Revenue", "PL", "4500", "Average"),
    (TW, "6101", "Salaries", "Operating Expense", "PL", "6000", "Average"),
    (TW, "6102", "Labor and health insurance", "Operating Expense", "PL", "6020", "Average"),
    (TW, "6201", "Rent", "Operating Expense", "PL", "6500", "Average"),
    (TW, "6301", "Depreciation", "Operating Expense", "PL", "6600", "Average"),
    (TW, "6401", "Other operating expenses", "Operating Expense", "PL", "6780", "Average"),
    (TW, "7101", "Foreign exchange (gain) loss", "Other Expense", "PL", "7200", "Average"),
    (TW, "8101", "Income tax expense", "Income Tax", "PL", "6900", "Average"),
    (EU, "1010", "Bank - EUR", "Asset", "BS", "1000", "Closing"),
    (EU, "1200", "Trade debtors", "Asset", "BS", "1100", "Closing"),
    (EU, "2000", "Trade creditors", "Liability", "BS", "2000", "Closing"),
    (EU, "2100", "Accrued salaries and social charges", "Liability", "BS", "2110", "Closing"),
    (EU, "2400", "Intercompany payable - Curiosity AI, Inc. (USD)", "Liability", "BS", "2900", "Closing"),
    (EU, "2450", "Intercompany loan payable - Curiosity AI, Inc. (USD)", "Liability", "BS", "2910", "Closing"),
    (EU, "3000", "Share capital", "Equity", "BS", "3000", "Historical"),
    (EU, "3100", "Retained earnings", "Equity", "BS", "3100", "Historical"),
    (EU, "4000", "Revenue - subscriptions (EMEA customers)", "Revenue", "PL", "4000", "Average"),
    (EU, "5000", "Intercompany platform fees", "Cost of Revenue", "PL", "5900", "Average"),
    (EU, "6000", "Salaries", "Operating Expense", "PL", "6000", "Average"),
    (EU, "6050", "Social charges", "Operating Expense", "PL", "6010", "Average"),
    (EU, "6500", "Rent", "Operating Expense", "PL", "6500", "Average"),
    (EU, "6900", "Other operating expenses", "Operating Expense", "PL", "6780", "Average"),
    (EU, "7000", "Intercompany interest expense", "Other Expense", "PL", "7110", "Average"),
    (EU, "7100", "Foreign exchange (gain) loss", "Other Expense", "PL", "7200", "Average"),
]
NAME = {(e, a): n for e, a, n, *_ in COA}
STMT = {(e, a): s for e, a, _, _, s, *_ in COA}

# accounts added to the US chart (and used in the consolidation)
US_COA = [
    ("1900", "Due from Affiliates", "Asset", "BS", "Debit"),
    ("1910", "Intercompany Loan Receivable", "Asset", "BS", "Debit"),
    ("1950", "Investment in Subsidiaries", "Asset", "BS", "Debit"),
    ("2900", "Due to Affiliates", "Liability", "BS", "Credit"),
    ("4110", "Intercompany Interest Income", "Other Income", "PL", "Credit"),
    ("4500", "Intercompany Revenue - Services & Platform Fees", "Revenue", "PL", "Credit"),
    ("6250", "Intercompany R&D Service Fees", "Operating Expense", "PL", "Debit"),
]
US_ACCT = {a: n for a, n, *_ in US_COA} | {"1000": "Cash - Operating (First Harbor Bank)"}

# ------------------------------------------------------------------ journal writers

local_lines: list[dict] = []
us_lines: list[dict] = []
bank_rows: list[dict] = []
_seq = defaultdict(int)


def local_je(entity, d: date, lines, memo, ref, party=""):
    """lines: (account, amount_local (+debit / -credit), txn_ccy, txn_amount)."""
    _seq[entity] += 1
    je_id = f"{entity}-JE-{d:%Y%m}-{_seq[entity]:04d}"
    lines = [(a, round(v, 2), tc, ta) for a, v, tc, ta in lines]
    diff = round(sum(v for _, v, _, _ in lines), 2)
    if diff:                                   # rounding to the cent: land it on the largest line
        k = max(range(len(lines)), key=lambda i: abs(lines[i][1]))
        a, v, tc, ta = lines[k]
        lines[k] = (a, round(v - diff, 2), tc, ta)
    ccy = "TWD" if entity == TW else "EUR"
    for i, (a, v, tc, ta) in enumerate(lines, start=1):
        local_lines.append({
            "entity_id": entity, "je_id": je_id, "line_no": i, "je_date": d.isoformat(), "period": d.isoformat()[:7],
            "local_account": a, "local_account_name": NAME[(entity, a)], "debit": max(v, 0), "credit": max(-v, 0),
            "currency": ccy, "txn_currency": tc or ccy, "txn_amount": "" if ta is None else round(ta, 2),
            "counterparty": party, "memo": memo, "reference": ref,
        })


def us_je(d: date, lines, memo, ref, party, dept=None):
    _seq["US"] += 1
    je_id = f"JE-IC-{_seq['US']:04d}"
    for i, (a, v) in enumerate(lines, start=1):
        dep = dept if a == "6250" else None
        us_lines.append({
            "je_id": je_id, "line_no": i, "je_date": d.isoformat(), "period": d.isoformat()[:7], "source": "Intercompany",
            "account": a, "account_name": US_ACCT[a], "debit": round(max(v, 0), 2), "credit": round(max(-v, 0), 2),
            "department_id": dep[0] if dep else "", "department": dep[1] if dep else "",
            "department_category": dep[2] if dep else "", "product_id": "", "product_name": "", "party": party,
            "memo": memo, "reference": ref, "created_by": "a.garcia", "approved_by": "cfo.l.wong",
            "created_at": f"{d.isoformat()} 17:30:00",
        })


def bank(d: date, desc, amount, ref):
    bank_rows.append({"bank_txn_id": f"BT-IC-{len(bank_rows) + 1:03d}", "posted_date": d.isoformat(),
                      "description": desc, "amount": round(amount, 2), "reference": ref, "running_balance": ""})


R_AND_D = ("110", "Engineering - Platform", "R&D")

# ------------------------------------------------------------------ Taiwan

def taiwan():
    usd_ar = 0.0            # USD balance of the intercompany receivable
    twd_ar = 0.0            # its TWD carrying amount
    accrued_payroll = 0.0
    ap = 0.0
    tax_payable_by_year = defaultdict(float)
    quarter_invoices = defaultdict(float)
    ytd_profit = 0.0
    cap_usd = 2_000_000.0
    p0 = "2025-01"
    r = avg(p0, "TWD")
    local_je(TW, day(p0, 15), [("1101", cap_usd / r, "USD", cap_usd), ("3101", -cap_usd / r, "USD", -cap_usd)],
             "Capital contribution from Curiosity AI, Inc.", "IC-TW-CAP-2025", US_NAME)
    us_je(day(p0, 15), [("1950", cap_usd), ("1000", -cap_usd)], f"Capital contribution - {TW_NAME}", "IC-TW-CAP-2025", TW_NAME)
    bank(day(p0, 15), "WIRE OUT CURIOSITY AI TAIWAN CO LTD CAPITAL IC-TW-CAP-2025", -cap_usd, "IC-TW-CAP-2025")

    equip = 6_000_000.0
    for i, p in enumerate(PERIODS):
        ra, rc = avg(p, "TWD"), close(p, "TWD")
        prev = PERIODS[i - 1] if i else None
        # pay last month's payroll accrual and AP
        if accrued_payroll:
            local_je(TW, day(p, 5), [("2101", accrued_payroll, None, None), ("1101", -accrued_payroll, None, None)],
                     f"Payroll and insurance payment ({prev})", f"TW-PAY-{prev}")
            accrued_payroll = 0.0
        if ap:
            local_je(TW, day(p, 20), [("2111", ap, None, None), ("1101", -ap, None, None)], f"Vendor payments ({prev})", f"TW-AP-{prev}")
            ap = 0.0
        # pay last year's income tax in May
        if p.endswith("-05") and tax_payable_by_year[int(p[:4]) - 1]:
            t = tax_payable_by_year.pop(int(p[:4]) - 1)
            local_je(TW, day(p, 31), [("2201", t, None, None), ("1101", -t, None, None)], f"Income tax payment FY{int(p[:4]) - 1}", f"TW-TAX-{int(p[:4]) - 1}")
        # quarterly settlement from the parent: the balance invoiced in the prior quarter
        if p[5:] in ("01", "04", "07", "10") and p != "2025-01":
            q = f"{int(prev[:4])}Q{(int(prev[5:]) - 1) // 3 + 1}"
            usd = round(quarter_invoices.pop(q), 2)
            ref = f"IC-TW-SET-{q}"
            if p == CLOSE:                                          # break 2: wired 10/30, TW receives 11/2
                us_je(day(p, 30), [("2900", usd), ("1000", -usd)], f"Settlement of intercompany payable - {TW_NAME} {q}", ref, TW_NAME)
                bank(day(p, 30), f"WIRE OUT CURIOSITY AI TAIWAN CO LTD {ref}", -usd, ref)
            else:
                carry = twd_ar * usd / usd_ar
                cash = usd / ra
                local_je(TW, day(p, 15), [("1101", cash, "USD", usd), ("1301", -carry, "USD", -usd), ("7101", carry - cash, None, None)],
                         f"Settlement received from Curiosity AI, Inc. {q}", ref, US_NAME)
                usd_ar, twd_ar = usd_ar - usd, twd_ar - carry
                us_je(day(p, 15), [("2900", usd), ("1000", -usd)], f"Settlement of intercompany payable - {TW_NAME} {q}", ref, TW_NAME)
                bank(day(p, 15), f"WIRE OUT CURIOSITY AI TAIWAN CO LTD {ref}", -usd, ref)
        if p == "2025-01":
            continue                                               # operations start February
        if p == "2025-02":
            local_je(TW, day(p, 20), [("1601", equip, None, None), ("1101", -equip, None, None)], "Lab servers and test equipment", "TW-FA-001")
        hc = 12 + round(26 * (i - 1) / (len(PERIODS) - 2))
        salaries = hc * 110_000.0
        insurance = round(salaries * 0.18, 2)
        rent = 650_000.0
        other = 380_000.0 + 22_000.0 * i
        dep = round(equip / 36, 2) if p >= "2025-03" else 0.0
        me = month_end(p)
        local_je(TW, day(p, 1), [("6201", rent, None, None), ("1101", -rent, None, None)], f"Office rent {p}", f"TW-RENT-{p}")
        local_je(TW, me, [("6101", salaries, None, None), ("6102", insurance, None, None), ("2101", -(salaries + insurance), None, None)],
                 f"Payroll accrual {p} ({hc} employees)", f"TW-PR-{p}")
        accrued_payroll = salaries + insurance
        local_je(TW, me, [("6401", other, None, None), ("2111", -other, None, None)], f"Operating expenses {p}", f"TW-OPEX-{p}")
        ap = other
        if dep:
            local_je(TW, me, [("6301", dep, None, None), ("1609", -dep, None, None)], f"Depreciation {p}", f"TW-DEP-{p}")
        cost = salaries + insurance + rent + other + dep
        usd = round(cost * ra * 1.08, 2)
        ref = f"IC-TW-{p}"
        local_je(TW, me, [("1301", usd / ra, "USD", usd), ("4101", -usd / ra, "USD", -usd)],
                 f"R&D services to Curiosity AI, Inc. {p} (cost {cost:,.0f} TWD + 8%)", ref, US_NAME)
        usd_ar += usd
        twd_ar += round(usd / ra, 2)
        quarter_invoices[f"{p[:4]}Q{(int(p[5:]) - 1) // 3 + 1}"] += usd
        if p != CLOSE:                                              # break 1: the US has not booked the Oct invoice
            us_je(me, [("6250", usd), ("2900", -usd)], f"R&D services from {TW_NAME} {p}", ref, TW_NAME, R_AND_D)
        # month-end remeasurement of the USD receivable
        target = round(usd_ar / rc, 2)
        fx = round(target - twd_ar, 2)
        if abs(fx) >= 0.01:
            local_je(TW, me, [("1301", fx, None, None), ("7101", -fx, None, None)], f"Remeasure USD intercompany receivable at {rc}", f"TW-FX-{p}")
            twd_ar = target
        # income tax 20% on monthly profit (markup less FX)
        profit = usd / ra - cost + fx
        if profit > 0:
            t = round(profit * 0.20, 2)
            local_je(TW, me, [("8101", t, None, None), ("2201", -t, None, None)], f"Income tax provision {p}", f"TW-TAXP-{p}")
            tax_payable_by_year[int(p[:4])] += t
        ytd_profit += profit


# ------------------------------------------------------------------ Europe

def europe():
    usd_pay, eur_pay = 0.0, 0.0           # intercompany trade payable (USD-denominated)
    usd_loan, eur_loan = 0.0, 0.0         # intercompany loan
    accrued, ap = 0.0, 0.0
    receivables = {}                      # period invoiced -> EUR
    half_invoices = defaultdict(float)    # USD invoiced by half-year (platform fees + interest)
    cap_usd = 1_500_000.0
    p0 = "2025-03"
    r = avg(p0, "EUR")
    local_je(EU, day(p0, 3), [("1010", cap_usd / r, "USD", cap_usd), ("3000", -cap_usd / r, "USD", -cap_usd)],
             "Capital contribution from Curiosity AI, Inc.", "IC-EU-CAP-2025", US_NAME)
    us_je(day(p0, 3), [("1950", cap_usd), ("1000", -cap_usd)], f"Capital contribution - {EU_NAME}", "IC-EU-CAP-2025", EU_NAME)
    bank(day(p0, 3), "WIRE OUT CURIOSITY AI EUROPE BV CAPITAL IC-EU-CAP-2025", -cap_usd, "IC-EU-CAP-2025")

    for i, p in enumerate(PERIODS):
        if p < "2025-03":
            continue
        ra, rc = avg(p, "EUR"), close(p, "EUR")
        prev = PERIODS[i - 1]
        me = month_end(p)
        if accrued:
            local_je(EU, day(p, 5), [("2100", accrued, None, None), ("1010", -accrued, None, None)], f"Salaries and social charges paid ({prev})", f"EU-PAY-{prev}")
            accrued = 0.0
        if ap:
            local_je(EU, day(p, 25), [("2000", ap, None, None), ("1010", -ap, None, None)], f"Supplier payments ({prev})", f"EU-AP-{prev}")
            ap = 0.0
        # customer collections ~45 days after invoice (invoices at month-end, collected mid month+2)
        coll = receivables.pop(next_period(p, -2), 0.0)
        if coll:
            local_je(EU, day(p, 15), [("1010", coll, None, None), ("1200", -coll, None, None)], f"Customer receipts (invoiced {next_period(p, -2)})", f"EU-REC-{next_period(p, -2)}")
        # semi-annual settlement of the intercompany payable (balance invoiced in the prior half-year)
        if p[5:] in ("01", "07") and p != "2025-01":
            h = f"{int(prev[:4])}H{1 if int(prev[5:]) <= 6 else 2}"
            usd = round(half_invoices.pop(h, 0.0), 2)
            if usd:
                ref = f"IC-EU-SET-{h}"
                carry = eur_pay * usd / usd_pay
                cash = usd / ra
                local_je(EU, day(p, 20), [("2400", carry, "USD", usd), ("1010", -cash, "USD", -usd), ("7100", cash - carry, None, None)],
                         f"Settlement paid to Curiosity AI, Inc. {h}", ref, US_NAME)
                usd_pay, eur_pay = usd_pay - usd, eur_pay - carry
                us_je(day(p, 20), [("1000", usd), ("1900", -usd)], f"Settlement received - {EU_NAME} {h}", ref, EU_NAME)
                bank(day(p, 20), f"INCOMING WIRE CURIOSITY AI EUROPE BV {ref}", usd, ref)
        # intercompany loan (Sep 2025)
        if p == "2025-09":
            loan = 1_000_000.0
            local_je(EU, day(p, 1), [("1010", loan / ra, "USD", loan), ("2450", -loan / ra, "USD", -loan)],
                     "Intercompany loan from Curiosity AI, Inc. (5%, 3 years)", "IC-EU-LOAN-001", US_NAME)
            usd_loan, eur_loan = loan, round(loan / ra, 2)
            us_je(day(p, 1), [("1910", loan), ("1000", -loan)], f"Intercompany loan to {EU_NAME} (5%, 3 years)", "IC-EU-LOAN-001", EU_NAME)
            bank(day(p, 1), "WIRE OUT CURIOSITY AI EUROPE BV LOAN IC-EU-LOAN-001", -loan, "IC-EU-LOAN-001")
        hc = 4 + round(12 * (i - 2) / (len(PERIODS) - 3))
        sal = hc * 7_500.0
        soc = round(sal * 0.22, 2)
        rent = 18_000.0
        other = 15_000.0 + 1_300.0 * (i - 2)
        local_je(EU, day(p, 1), [("6500", rent, None, None), ("1010", -rent, None, None)], f"Office rent {p}", f"EU-RENT-{p}")
        local_je(EU, me, [("6000", sal, None, None), ("6050", soc, None, None), ("2100", -(sal + soc), None, None)], f"Salaries accrual {p} ({hc} employees)", f"EU-PR-{p}")
        accrued = sal + soc
        local_je(EU, me, [("6900", other, None, None), ("2000", -other, None, None)], f"Operating expenses {p}", f"EU-OPEX-{p}")
        ap = other
        if p >= "2025-04":
            rev = round(60_000.0 * 1.09 ** (i - 3), 2)
            local_je(EU, me, [("1200", rev, None, None), ("4000", -rev, None, None)], f"Subscription invoices to EMEA customers {p}", f"EU-INV-{p}")
            receivables[p] = rev
            fee = round(rev * ra * 0.55, 2)
            ref = f"IC-EU-{p}"
            local_je(EU, me, [("5000", fee / ra, "USD", fee), ("2400", -fee / ra, "USD", -fee)],
                     f"Platform fee from Curiosity AI, Inc. {p} (55% of EMEA revenue)", ref, US_NAME)
            usd_pay += fee
            eur_pay += round(fee / ra, 2)
            half_invoices[f"{p[:4]}H{1 if int(p[5:]) <= 6 else 2}"] += fee
            us_je(me, [("1900", fee), ("4500", -fee)], f"Platform fee - {EU_NAME} {p}", ref, EU_NAME)
        if usd_loan:
            intr = round(usd_loan * 0.05 / 12, 2)
            ref = f"IC-EU-INT-{p}"
            # break 4: Oct interest credited to trade creditors instead of the intercompany payable
            credit_acct = "2000" if p == CLOSE else "2400"
            local_je(EU, me, [("7000", intr / ra, "USD", intr), (credit_acct, -intr / ra, "USD", -intr)],
                     f"Interest on intercompany loan {p}", ref, US_NAME)
            if credit_acct == "2400":
                usd_pay += intr
                eur_pay += round(intr / ra, 2)
            half_invoices[f"{p[:4]}H{1 if int(p[5:]) <= 6 else 2}"] += intr
            us_je(me, [("1900", intr), ("4110", -intr)], f"Interest on intercompany loan - {EU_NAME} {p}", ref, EU_NAME)
        # month-end remeasurement (break 3: skipped in October)
        if p != CLOSE:
            for acct, usd_bal, eur_bal in (("2400", usd_pay, eur_pay), ("2450", usd_loan, eur_loan)):
                if not usd_bal:
                    continue
                target = round(usd_bal / rc, 2)
                fx = round(target - eur_bal, 2)                 # liability grows -> loss
                if abs(fx) >= 0.01:
                    local_je(EU, me, [("7100", fx, None, None), (acct, -fx, None, None)], f"Remeasure USD intercompany balance at {rc}", f"EU-FX-{acct}-{p}")
                if acct == "2400":
                    eur_pay = target
                else:
                    eur_loan = target


# ------------------------------------------------------------------ trial balances

def trial_balances():
    act = defaultdict(lambda: [0.0, 0.0])
    for l in local_lines:
        k = (l["entity_id"], l["period"], l["local_account"])
        act[k][0] += l["debit"]
        act[k][1] += l["credit"]
    rows = []
    for ent in (TW, EU):
        accts = [a for e, a, *_ in COA if e == ent]
        bal = defaultdict(float)
        for p in PERIODS:
            if p.endswith("-01"):                      # year-end close: prior-year P&L into retained earnings
                ni = sum(bal[a] for a in accts if STMT[(ent, a)] == "PL")
                for a in accts:
                    if STMT[(ent, a)] == "PL":
                        bal[a] = 0.0
                re_acct = "3301" if ent == TW else "3100"
                bal[re_acct] += ni
            for a in accts:
                d, c = act.get((ent, p, a), (0.0, 0.0))
                beg = bal[a]
                bal[a] = round(beg + d - c, 2)
                rows.append({"entity_id": ent, "period": p, "local_account": a, "local_account_name": NAME[(ent, a)],
                             "statement": STMT[(ent, a)], "currency": "TWD" if ent == TW else "EUR",
                             "beginning_balance": round(beg, 2), "debits": round(d, 2), "credits": round(c, 2),
                             "ending_balance": bal[a]})
            cash = bal["1101" if ent == TW else "1010"]
            assert cash > 0 or (ent == EU and p < "2025-03"), (ent, p, cash)
            assert abs(sum(bal[a] for a in accts)) < 0.05, (ent, p, sum(bal[a] for a in accts))
    return rows


IC_GLOBAL = {"1900", "1910", "2900", "2910", "3000", "4500", "5900", "7110"}
GLOBAL = {(e, a): g for e, a, _, _, _, g, _ in COA}


def ic_schedule():
    """What each provider sends with its trial balance: every entry with the trading partner in the period - the
    intercompany accounts (with remeasurement), capital, and any entry referencing an intercompany document wherever it
    was coded. USD = document currency amount; local = amount booked (ties to the TB intercompany accounts)."""
    rows = []
    for l in local_lines:
        g = GLOBAL[(l["entity_id"], l["local_account"])]
        is_ic_acct = g in IC_GLOBAL
        coded_elsewhere = l["reference"].startswith("IC-") and STMT[(l["entity_id"], l["local_account"])] == "BS" and g not in IC_GLOBAL | {"1000"}
        if not (is_ic_acct or coded_elsewhere):
            continue
        fx = l["reference"].startswith(("TW-FX", "EU-FX"))
        rows.append({
            "entity_id": l["entity_id"], "period": l["period"], "trading_partner": "US00", "local_account": l["local_account"],
            "local_account_name": l["local_account_name"], "global_account": g, "document_date": l["je_date"],
            "reference": l["reference"], "line_type": "Remeasurement" if fx else ("Capital" if g == "3000" else "Transaction"),
            "description": l["memo"], "usd_amount": 0.0 if fx else (l["txn_amount"] if l["txn_amount"] != "" else 0.0),
            "local_amount": round(l["debit"] - l["credit"], 2),
        })
    return rows


def write(path, rows, cols=None):
    os.makedirs(os.path.dirname(path), exist_ok=True)
    cols = cols or list(rows[0].keys())
    with open(path, "w", newline="") as f:
        w = csv.DictWriter(f, fieldnames=cols)
        w.writeheader()
        w.writerows(rows)


def main():
    taiwan()
    europe()
    local_lines.sort(key=lambda l: (l["entity_id"], l["je_date"], l["je_id"], l["line_no"]))
    us_lines.sort(key=lambda l: (l["je_date"], l["je_id"], l["line_no"]))
    bank_rows.sort(key=lambda b: b["posted_date"])
    for i, b in enumerate(bank_rows, start=1):
        b["bank_txn_id"] = f"BT-IC-{i:03d}"
    write(os.path.join(HERE, "entities.csv"),
          [dict(zip(["entity_id", "entity_name", "country", "functional_currency", "parent_entity_id", "role",
                     "incorporated", "books_kept_by", "tb_due"], e)) for e in ENTITIES])
    write(os.path.join(HERE, "fx_rates.csv"),
          [{"period": p, "currency": c, "average_rate": FX[(p, c)][0], "closing_rate": FX[(p, c)][1]}
           for p in PERIODS for c in ("TWD", "EUR")])
    write(os.path.join(HERE, "chart_of_accounts_local.csv"),
          [dict(zip(["entity_id", "local_account", "local_account_name", "account_type", "statement", "global_account",
                     "translation_rate"], r)) for r in COA])
    # the provider's own ledger stays with the provider (kept here for transparency, not loaded)
    write(os.path.join(HERE, "provider_books", "journal_entries.csv"), local_lines)
    write(os.path.join(HERE, "trial_balance_monthly.csv"), trial_balances())
    write(os.path.join(HERE, "ic_schedule.csv"), ic_schedule())
    write(os.path.join(US_DIR, "journal_entries.csv"), us_lines)
    write(os.path.join(US_DIR, "bank_statement.csv"), bank_rows)
    write(os.path.join(US_DIR, "chart_of_accounts.csv"),
          [dict(zip(["account", "account_name", "account_type", "statement", "normal_balance"], r)) for r in US_COA])
    print(f"local JE lines {len(local_lines):,}  US IC lines {len(us_lines)}  bank rows {len(bank_rows)}")


if __name__ == "__main__":
    main()
