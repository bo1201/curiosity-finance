#!/usr/bin/env python3
"""Generate the international entity layer: Curiosity AI Canada (CAD), India (INR) and Europe (EUR).

Deterministic (no randomness): re-running produces identical CSVs.

What each outside provider delivers every month (loaded into schema `entities`)
  entities/trial_balance_monthly.csv      1. local trial balance in functional currency (P&L year to date)
  entities/ic_schedule.csv                2. intercompany schedule by trading partner (document USD amount, amount booked
                                             locally, local account) - ties to the TB intercompany accounts
  entities/ic_fixed_assets.csv            3. fixed assets bought from an affiliate (for the unrealized-profit elimination)
Reference data
  entities/entities.csv, entities/fx_rates.csv (USD per 1 unit), entities/chart_of_accounts_local.csv (local -> global)
US parent side (appended to the NetSuite GL / TB / bank at load)
  entities/us_parent/journal_entries.csv, bank_statement.csv, chart_of_accounts.csv
Not delivered, not loaded
  entities/provider_books/journal_entries.csv   the providers' own ledgers (kept for transparency)

Entities
  CA01 Curiosity AI Canada Ltd. (Toronto, CAD)      core software R&D, cost plus 10%, invoiced monthly in USD, settled quarterly
  IN01 Curiosity AI India Pvt. Ltd. (Bengaluru, INR) engineering R&D and finance shared services, cost plus 15%, same terms
  EU01 Curiosity AI Europe SAS (Paris, EUR)         EMEA sales and support + Paris inference datacenter: platform fee to the
                                                    parent (55% of EMEA revenue), USD 8M intercompany loan at 5%, and four
                                                    inference systems bought from the parent at a 30% margin (unrealized
                                                    profit eliminated in consolidation)

October 2026 intercompany breaks (what the intercompany reconciliation has to surface)
  1. Timing           India booked its Oct services invoice on 10/31; the US has not.
  2. Cash in transit  The US wired Canada's Q3 settlement on 10/30; Canada's bank received it 11/2.
  3. FX               Europe did not remeasure its USD intercompany payable and loan at the Oct closing rate.
  4. Miscoding        Europe booked Oct loan interest to trade creditors instead of the intercompany payable.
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
CA, IN, EU = "CA01", "IN01", "EU01"
NAMES = {CA: "Curiosity AI Canada Ltd.", IN: "Curiosity AI India Pvt. Ltd.", EU: "Curiosity AI Europe SAS"}
CCY = {CA: "CAD", IN: "INR", EU: "EUR"}

ENTITIES = [
    ("US00", US_NAME, "United States", "USD", "", "Parent - IP owner; systems, cloud inference and SaaS", "2019-03-01", "In-house (NetSuite)", ""),
    (CA, NAMES[CA], "Canada", "CAD", "US00", "Core software R&D (cost plus 10%)", "2025-01-08", "Outside accounting provider (Toronto)", "BD3"),
    (IN, NAMES[IN], "India", "INR", "US00", "Engineering R&D and finance shared services (cost plus 15%)", "2025-01-14",
     "Outside accounting provider (Bengaluru)", "BD3"),
    (EU, NAMES[EU], "France", "EUR", "US00", "EMEA sales and support; Paris inference datacenter", "2025-02-24",
     "Outside accounting provider (Paris)", "BD3"),
]


def month_end(p: str) -> date:
    y, m = int(p[:4]), int(p[5:])
    return date(y, m, calendar.monthrange(y, m)[1])


def day(p: str, d: int) -> date:
    return date(int(p[:4]), int(p[5:]), min(d, calendar.monthrange(int(p[:4]), int(p[5:]))[1]))


def next_period(p: str, n: int = 1) -> str:
    i = int(p[:4]) * 12 + int(p[5:]) - 1 + n
    return f"{i // 12:04d}-{i % 12 + 1:02d}"


def quarter(p):
    return f"{p[:4]}Q{(int(p[5:]) - 1) // 3 + 1}"


def half(p):
    return f"{p[:4]}H{1 if int(p[5:]) <= 6 else 2}"


# ------------------------------------------------------------------ FX (USD per 1 unit), smooth deterministic paths

FX = {}
FX_PATH = {"CAD": (0.7150, 0.7440, 0.0060, 0.3), "INR": (0.011800, 0.011350, 0.000080, 0.8), "EUR": (1.0350, 1.1650, 0.0120, 1.1)}
for i, p in enumerate(PERIODS):
    n = len(PERIODS)
    for ccy, (s, e, a, ph) in FX_PATH.items():
        path = lambda x: s + (e - s) * x / (n - 1) + a * math.sin(x * 0.9 + ph)  # noqa: E731
        FX[(p, ccy)] = (round(path(i), 6), round(path(i + 0.5), 6))


def avg(p, ccy):
    return FX[(p, ccy)][0]


def close(p, ccy):
    return FX[(p, ccy)][1]


# ------------------------------------------------------------------ charts of accounts (local account -> global account)

def service_coa(ent, codes, names):
    globals_ = ["1000", "1900", "1700", "1750", "2110", "2000", "2300", "3000", "3100", "4500", "6000", "6020", "6500",
                "6600", "6780", "7200", "6900"]
    types = ["Asset", "Asset", "Asset", "Contra-Asset", "Liability", "Liability", "Liability", "Equity", "Equity", "Revenue",
             "Operating Expense", "Operating Expense", "Operating Expense", "Operating Expense", "Operating Expense",
             "Other Expense", "Income Tax"]
    rows = []
    for c, n, g, t in zip(codes, names, globals_, types):
        stmt = "BS" if t in ("Asset", "Contra-Asset", "Liability", "Equity") else "PL"
        rate = "Historical" if t == "Equity" else ("Closing" if stmt == "BS" else "Average")
        rows.append((ent, c, n, t, stmt, g, rate))
    return rows


SVC_KEYS = ["cash", "ic_ar", "equip", "accdep", "accrued", "ap", "tax_pay", "capital", "re", "ic_rev", "salaries", "benefits",
            "rent", "dep", "other", "fx", "tax"]
SVC = {
    CA: dict(zip(SVC_KEYS, ["1000", "1300", "1500", "1590", "2100", "2000", "2300", "3000", "3100", "4000", "5100", "5110",
                            "5200", "5300", "5400", "7100", "8000"])),
    IN: dict(zip(SVC_KEYS, ["10100", "13100", "15100", "15190", "21100", "20100", "23100", "30100", "31100", "40100", "50100",
                            "50110", "50200", "50300", "50400", "70100", "80100"])),
}
COA = service_coa(CA, list(SVC[CA].values()), [
    "Cash - CAD (chartered bank)", "Intercompany receivable - Curiosity AI, Inc. (USD)", "Computer equipment",
    "Accumulated amortization - computer equipment", "Accrued payroll and source deductions", "Accounts payable",
    "Income taxes payable", "Share capital", "Retained earnings", "Intercompany software development revenue", "Salaries",
    "Employer CPP / EI and benefits", "Rent", "Amortization", "Other operating expenses", "Foreign exchange (gain) loss",
    "Income tax expense"])
COA += service_coa(IN, list(SVC[IN].values()), [
    "Bank - INR", "Intercompany receivable - Curiosity AI, Inc. (USD)", "Computers", "Accumulated depreciation - computers",
    "Salaries payable and provident fund", "Sundry creditors", "Provision for income tax", "Equity share capital",
    "Reserves and surplus", "Income from intercompany services (export of services)", "Salaries and wages",
    "Provident fund and gratuity", "Rent", "Depreciation", "Other operating expenses", "Foreign exchange (gain) loss",
    "Income tax expense"])
COA += [
    (EU, "5120", "Bank - EUR", "Asset", "BS", "1000", "Closing"),
    (EU, "4110", "Trade debtors", "Asset", "BS", "1100", "Closing"),
    (EU, "2183", "Inference systems (bought from Curiosity AI, Inc.)", "Asset", "BS", "1700", "Closing"),
    (EU, "2818", "Accumulated depreciation - inference systems", "Contra-Asset", "BS", "1750", "Closing"),
    (EU, "4010", "Trade creditors", "Liability", "BS", "2000", "Closing"),
    (EU, "4210", "Accrued salaries and social charges", "Liability", "BS", "2110", "Closing"),
    (EU, "4510", "Intercompany payable - Curiosity AI, Inc. (USD)", "Liability", "BS", "2900", "Closing"),
    (EU, "1680", "Intercompany loan payable - Curiosity AI, Inc. (USD)", "Liability", "BS", "2910", "Closing"),
    (EU, "1013", "Share capital", "Equity", "BS", "3000", "Historical"),
    (EU, "1100", "Retained earnings", "Equity", "BS", "3100", "Historical"),
    (EU, "7060", "Revenue - inference and subscriptions (EMEA customers)", "Revenue", "PL", "4000", "Average"),
    (EU, "6040", "Intercompany platform fees", "Cost of Revenue", "PL", "5900", "Average"),
    (EU, "6061", "Datacenter power and colocation", "Cost of Revenue", "PL", "5080", "Average"),
    (EU, "6410", "Salaries", "Operating Expense", "PL", "6000", "Average"),
    (EU, "6450", "Social charges", "Operating Expense", "PL", "6010", "Average"),
    (EU, "6132", "Office rent", "Operating Expense", "PL", "6500", "Average"),
    (EU, "6811", "Depreciation - inference systems", "Operating Expense", "PL", "6600", "Average"),
    (EU, "6280", "Other operating expenses", "Operating Expense", "PL", "6780", "Average"),
    (EU, "6611", "Intercompany interest expense", "Other Expense", "PL", "7110", "Average"),
    (EU, "6660", "Foreign exchange (gain) loss", "Other Expense", "PL", "7200", "Average"),
]
NAME = {(e, a): n for e, a, n, *_ in COA}
STMT = {(e, a): s for e, a, _, _, s, *_ in COA}
GLOBAL = {(e, a): g for e, a, _, _, _, g, _ in COA}

US_COA = [
    ("1900", "Due from Affiliates", "Asset", "BS", "Debit"),
    ("1910", "Intercompany Loan Receivable", "Asset", "BS", "Debit"),
    ("1950", "Investment in Subsidiaries", "Asset", "BS", "Debit"),
    ("2900", "Due to Affiliates", "Liability", "BS", "Credit"),
    ("4110", "Intercompany Interest Income", "Other Income", "PL", "Credit"),
    ("4500", "Intercompany Revenue - Platform Fees", "Revenue", "PL", "Credit"),
    ("4510", "Intercompany Revenue - Systems", "Revenue", "PL", "Credit"),
    ("5056", "Cost of Revenue - Intercompany Systems", "Cost of Revenue", "PL", "Debit"),
    ("6250", "Intercompany R&D and Shared Services Fees", "Operating Expense", "PL", "Debit"),
]
US_ACCT = {a: n for a, n, *_ in US_COA} | {"1000": "Cash - Operating (First Harbor Bank)"}

# ------------------------------------------------------------------ journal writers

local_lines: list[dict] = []
us_lines: list[dict] = []
bank_rows: list[dict] = []
fixed_assets: list[dict] = []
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
    for i, (a, v, tc, ta) in enumerate(lines, start=1):
        local_lines.append({
            "entity_id": entity, "je_id": je_id, "line_no": i, "je_date": d.isoformat(), "period": d.isoformat()[:7],
            "local_account": a, "local_account_name": NAME[(entity, a)], "debit": max(v, 0), "credit": max(-v, 0),
            "currency": CCY[entity], "txn_currency": tc or CCY[entity], "txn_amount": "" if ta is None else round(ta, 2),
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
    bank_rows.append({"bank_txn_id": "", "posted_date": d.isoformat(), "description": desc, "amount": round(amount, 2),
                      "reference": ref, "running_balance": ""})


def capital(ent, p, d, usd):
    ccy, r = CCY[ent], avg(p, CCY[ent])
    ref = f"IC-{ent[:2]}-CAP-{p[:4]}"
    cash, cap = (SVC[ent]["cash"], SVC[ent]["capital"]) if ent in SVC else ("5120", "1013")
    local_je(ent, day(p, d), [(cash, usd / r, "USD", usd), (cap, -usd / r, "USD", -usd)], f"Capital contribution from {US_NAME}", ref, US_NAME)
    us_je(day(p, d), [("1950", usd), ("1000", -usd)], f"Capital contribution - {NAMES[ent]}", ref, NAMES[ent])
    bank(day(p, d), f"WIRE OUT {NAMES[ent].upper().replace('.', '').replace(',', '')} CAPITAL {ref}", -usd, ref)


# ------------------------------------------------------------------ cost-plus service entities (Canada, India)

SERVICE_CFG = {
    CA: dict(capital=1_500_000.0, hc=(15, 45), salary=11_000.0, benefits=0.12, rent=60_000.0, other=(35_000.0, 2_000.0),
             equip=900_000.0, life=36, markup=0.10, tax=0.265, dept=("110", "Engineering - Platform", "R&D"), label="Software R&D"),
    IN: dict(capital=1_000_000.0, hc=(25, 90), salary=250_000.0, benefits=0.15, rent=1_800_000.0, other=(900_000.0, 40_000.0),
             equip=40_000_000.0, life=36, markup=0.15, tax=0.2517, dept=("120", "Engineering - ML & AI", "R&D"),
             label="Engineering R&D and shared services"),
}


def service_entity(ent):
    c, A, ccy = SERVICE_CFG[ent], SVC[ent], CCY[ent]
    usd_ar, loc_ar = 0.0, 0.0
    accrued, ap = 0.0, 0.0
    tax_by_year, q_inv = defaultdict(float), defaultdict(float)
    capital(ent, "2025-01", 15, c["capital"])
    code = ent[:2]
    for i, p in enumerate(PERIODS):
        ra, rc = avg(p, ccy), close(p, ccy)
        prev = PERIODS[i - 1] if i else None
        if accrued:
            local_je(ent, day(p, 5), [(A["accrued"], accrued, None, None), (A["cash"], -accrued, None, None)], f"Payroll paid ({prev})", f"{code}-PAY-{prev}")
            accrued = 0.0
        if ap:
            local_je(ent, day(p, 20), [(A["ap"], ap, None, None), (A["cash"], -ap, None, None)], f"Vendor payments ({prev})", f"{code}-AP-{prev}")
            ap = 0.0
        if p.endswith("-04") and tax_by_year[int(p[:4]) - 1]:
            t = tax_by_year.pop(int(p[:4]) - 1)
            local_je(ent, day(p, 30), [(A["tax_pay"], t, None, None), (A["cash"], -t, None, None)], f"Income tax payment FY{int(p[:4]) - 1}", f"{code}-TAX-{int(p[:4]) - 1}")
        # quarterly settlement by the parent of the prior quarter's invoices
        if p[5:] in ("01", "04", "07", "10") and p != "2025-01":
            q = quarter(prev)
            usd = round(q_inv.pop(q), 2)
            ref = f"IC-{code}-SET-{q}"
            us_je(day(p, 30 if (ent == CA and p == CLOSE) else 15), [("2900", usd), ("1000", -usd)], f"Settlement of intercompany payable - {NAMES[ent]} {q}", ref, NAMES[ent])
            bank(day(p, 30 if (ent == CA and p == CLOSE) else 15), f"WIRE OUT {NAMES[ent].upper().replace('.', '')} {ref}", -usd, ref)
            if not (ent == CA and p == CLOSE):                     # break 2: Canada receives the Q3 wire on 11/2
                carry = loc_ar * usd / usd_ar
                cash = usd / ra
                local_je(ent, day(p, 15), [(A["cash"], cash, "USD", usd), (A["ic_ar"], -carry, "USD", -usd), (A["fx"], carry - cash, None, None)],
                         f"Settlement received from {US_NAME} {q}", ref, US_NAME)
                usd_ar, loc_ar = usd_ar - usd, loc_ar - carry
        if p == "2025-01":
            continue
        if p == "2025-02":
            local_je(ent, day(p, 20), [(A["equip"], c["equip"], None, None), (A["cash"], -c["equip"], None, None)], "Engineering workstations and lab servers", f"{code}-FA-001")
        hc = c["hc"][0] + round((c["hc"][1] - c["hc"][0]) * (i - 1) / (len(PERIODS) - 2))
        sal = hc * c["salary"]
        ben = round(sal * c["benefits"], 2)
        other = c["other"][0] + c["other"][1] * i
        dep = round(c["equip"] / c["life"], 2) if p >= "2025-03" else 0.0
        me = month_end(p)
        local_je(ent, day(p, 1), [(A["rent"], c["rent"], None, None), (A["cash"], -c["rent"], None, None)], f"Office rent {p}", f"{code}-RENT-{p}")
        local_je(ent, me, [(A["salaries"], sal, None, None), (A["benefits"], ben, None, None), (A["accrued"], -(sal + ben), None, None)],
                 f"Payroll accrual {p} ({hc} employees)", f"{code}-PR-{p}")
        accrued = sal + ben
        local_je(ent, me, [(A["other"], other, None, None), (A["ap"], -other, None, None)], f"Operating expenses {p}", f"{code}-OPEX-{p}")
        ap = other
        if dep:
            local_je(ent, me, [(A["dep"], dep, None, None), (A["accdep"], -dep, None, None)], f"Depreciation {p}", f"{code}-DEP-{p}")
        cost = sal + ben + c["rent"] + other + dep
        usd = round(cost * ra * (1 + c["markup"]), 2)
        ref = f"IC-{code}-{p}"
        local_je(ent, me, [(A["ic_ar"], usd / ra, "USD", usd), (A["ic_rev"], -usd / ra, "USD", -usd)],
                 f"{c['label']} for {US_NAME} {p} (cost {cost:,.0f} {ccy} + {c['markup']:.0%})", ref, US_NAME)
        usd_ar += usd
        loc_ar += round(usd / ra, 2)
        q_inv[quarter(p)] += usd
        if not (ent == IN and p == CLOSE):                         # break 1: the US has not booked India's Oct invoice
            us_je(me, [("6250", usd), ("2900", -usd)], f"{c['label']} from {NAMES[ent]} {p}", ref, NAMES[ent], c["dept"])
        target = round(usd_ar / rc, 2)
        fx = round(target - loc_ar, 2)
        if abs(fx) >= 0.01:
            local_je(ent, me, [(A["ic_ar"], fx, None, None), (A["fx"], -fx, None, None)], f"Remeasure USD intercompany receivable at {rc}", f"{code}-FX-{p}")
            loc_ar = target
        profit = usd / ra - cost + fx
        if profit > 0:
            t = round(profit * c["tax"], 2)
            local_je(ent, me, [(A["tax"], t, None, None), (A["tax_pay"], -t, None, None)], f"Income tax provision {p}", f"{code}-TAXP-{p}")
            tax_by_year[int(p[:4])] += t


# ------------------------------------------------------------------ Europe: sales + Paris inference datacenter

SYSTEMS = [("IC-EU-HW-001", "2025-10", 15), ("IC-EU-HW-002", "2025-10", 15), ("IC-EU-HW-003", "2026-06", 15), ("IC-EU-HW-004", "2026-06", 15)]
SYS_PRICE, SYS_COST, SYS_LIFE = 2_500_000.0, 1_750_000.0, 60


def europe():
    usd_pay, eur_pay = 0.0, 0.0
    usd_loan, eur_loan = 0.0, 0.0
    accrued, ap = 0.0, 0.0
    receivables, h_inv = {}, defaultdict(float)
    sys_cost_eur = []                                          # (start period, monthly depreciation EUR)
    capital(EU, "2025-03", 3, 8_000_000.0)
    for i, p in enumerate(PERIODS):
        if p < "2025-03":
            continue
        ra, rc = avg(p, "EUR"), close(p, "EUR")
        prev, me = PERIODS[i - 1], month_end(p)
        if accrued:
            local_je(EU, day(p, 5), [("4210", accrued, None, None), ("5120", -accrued, None, None)], f"Salaries and social charges paid ({prev})", f"EU-PAY-{prev}")
            accrued = 0.0
        if ap:
            local_je(EU, day(p, 25), [("4010", ap, None, None), ("5120", -ap, None, None)], f"Supplier payments ({prev})", f"EU-AP-{prev}")
            ap = 0.0
        coll = receivables.pop(next_period(p, -2), 0.0)
        if coll:
            local_je(EU, day(p, 15), [("5120", coll, None, None), ("4110", -coll, None, None)], f"Customer receipts (invoiced {next_period(p, -2)})", f"EU-REC-{next_period(p, -2)}")
        # semi-annual settlement of the intercompany payable (prior half-year's fees, interest and systems)
        if p[5:] in ("01", "07"):
            h = half(prev)
            usd = round(h_inv.pop(h, 0.0), 2)
            if usd:
                ref = f"IC-EU-SET-{h}"
                carry = eur_pay * usd / usd_pay
                cash = usd / ra
                local_je(EU, day(p, 20), [("4510", carry, "USD", usd), ("5120", -cash, "USD", -usd), ("6660", cash - carry, None, None)],
                         f"Settlement paid to {US_NAME} {h}", ref, US_NAME)
                usd_pay, eur_pay = usd_pay - usd, eur_pay - carry
                us_je(day(p, 20), [("1000", usd), ("1900", -usd)], f"Settlement received - {NAMES[EU]} {h}", ref, NAMES[EU])
                bank(day(p, 20), f"INCOMING WIRE CURIOSITY AI EUROPE SAS {ref}", usd, ref)
        if p == "2025-09":
            loan = 8_000_000.0
            local_je(EU, day(p, 1), [("5120", loan / ra, "USD", loan), ("1680", -loan / ra, "USD", -loan)],
                     f"Intercompany loan from {US_NAME} (5%, 5 years) - funds the Paris datacenter", "IC-EU-LOAN-001", US_NAME)
            usd_loan, eur_loan = loan, round(loan / ra, 2)
            us_je(day(p, 1), [("1910", loan), ("1000", -loan)], f"Intercompany loan to {NAMES[EU]} (5%, 5 years)", "IC-EU-LOAN-001", NAMES[EU])
            bank(day(p, 1), "WIRE OUT CURIOSITY AI EUROPE SAS LOAN IC-EU-LOAN-001", -loan, "IC-EU-LOAN-001")
        # inference systems bought from the parent (USD invoice), depreciated over 5 years from the month after delivery
        for ref, sp, d in SYSTEMS:
            if sp == p:
                eur = round(SYS_PRICE / ra, 2)
                local_je(EU, day(p, d), [("2183", eur, "USD", SYS_PRICE), ("4510", -eur, "USD", -SYS_PRICE)],
                         f"Inference system {ref[-3:]} from {US_NAME} (Paris datacenter)", ref, US_NAME)
                usd_pay += SYS_PRICE
                eur_pay += eur
                h_inv[half(p)] += SYS_PRICE
                us_je(day(p, d), [("1900", SYS_PRICE), ("4510", -SYS_PRICE)], f"Inference system {ref[-3:]} sold to {NAMES[EU]}", ref, NAMES[EU])
                us_je(day(p, d), [("5056", SYS_COST), ("1000", -SYS_COST)], f"Contract manufacturing cost - system {ref[-3:]} for {NAMES[EU]}", ref,
                      "Contract manufacturer (systems build)")
                bank(day(p, d), f"WIRE OUT CONTRACT MANUFACTURER SYSTEM BUILD {ref}", -SYS_COST, ref)
                sys_cost_eur.append((next_period(p), round(eur / SYS_LIFE, 2)))
                fixed_assets.append({"entity_id": EU, "asset_id": f"EU-SYS-{ref[-3:]}", "description": f"Inference system {ref[-3:]} - Paris datacenter",
                                     "seller_entity_id": "US00", "invoice_reference": ref, "acquisition_date": day(p, d).isoformat(),
                                     "depreciation_start_period": next_period(p), "useful_life_months": SYS_LIFE,
                                     "transfer_price_usd": SYS_PRICE, "local_cost": eur, "local_currency": "EUR"})
        hc = 4 + round(18 * (i - 2) / (len(PERIODS) - 3))
        sal = hc * 8_000.0
        soc = round(sal * 0.42, 2)
        other = 18_000.0 + 1_500.0 * (i - 2)
        local_je(EU, day(p, 1), [("6132", 22_000.0, None, None), ("5120", -22_000.0, None, None)], f"Office rent {p}", f"EU-RENT-{p}")
        local_je(EU, me, [("6410", sal, None, None), ("6450", soc, None, None), ("4210", -(sal + soc), None, None)], f"Salaries accrual {p} ({hc} employees)", f"EU-PR-{p}")
        accrued = sal + soc
        power = 45_000.0 * sum(1 for s, _ in sys_cost_eur if s <= p)
        local_je(EU, me, [("6280", other, None, None), ("6061", power, None, None), ("4010", -(other + power), None, None)] if power else
                 [("6280", other, None, None), ("4010", -other, None, None)], f"Operating, power and colocation costs {p}", f"EU-OPEX-{p}")
        ap = other + power
        dep = round(sum(m for s, m in sys_cost_eur if s <= p), 2)
        if dep:
            local_je(EU, me, [("6811", dep, None, None), ("2818", -dep, None, None)], f"Depreciation - inference systems {p}", f"EU-DEP-{p}")
        if p >= "2025-04":
            rev = round(90_000.0 * 1.10 ** (i - 3), 2)
            local_je(EU, me, [("4110", rev, None, None), ("7060", -rev, None, None)], f"Invoices to EMEA customers {p}", f"EU-INV-{p}")
            receivables[p] = rev
            fee = round(rev * ra * 0.55, 2)
            ref = f"IC-EU-{p}"
            local_je(EU, me, [("6040", fee / ra, "USD", fee), ("4510", -fee / ra, "USD", -fee)], f"Platform fee from {US_NAME} {p} (55% of EMEA revenue)", ref, US_NAME)
            usd_pay += fee
            eur_pay += round(fee / ra, 2)
            h_inv[half(p)] += fee
            us_je(me, [("1900", fee), ("4500", -fee)], f"Platform fee - {NAMES[EU]} {p}", ref, NAMES[EU])
        if usd_loan:
            intr = round(usd_loan * 0.05 / 12, 2)
            ref = f"IC-EU-INT-{p}"
            credit_acct = "4010" if p == CLOSE else "4510"        # break 4: Oct interest credited to trade creditors
            local_je(EU, me, [("6611", intr / ra, "USD", intr), (credit_acct, -intr / ra, "USD", -intr)], f"Interest on intercompany loan {p}", ref, US_NAME)
            if credit_acct == "4510":
                usd_pay += intr
                eur_pay += round(intr / ra, 2)
            h_inv[half(p)] += intr
            us_je(me, [("1900", intr), ("4110", -intr)], f"Interest on intercompany loan - {NAMES[EU]} {p}", ref, NAMES[EU])
        if p != CLOSE:                                             # break 3: no remeasurement in October
            for acct in ("4510", "1680"):
                usd_bal, loc_bal = (usd_pay, eur_pay) if acct == "4510" else (usd_loan, eur_loan)
                if not usd_bal:
                    continue
                target = round(usd_bal / rc, 2)
                fx = round(target - loc_bal, 2)
                if abs(fx) >= 0.01:
                    local_je(EU, me, [("6660", fx, None, None), (acct, -fx, None, None)], f"Remeasure USD intercompany balance at {rc}", f"EU-FX-{acct}-{p}")
                if acct == "4510":
                    eur_pay = target
                else:
                    eur_loan = target


# ------------------------------------------------------------------ deliverables

def trial_balances():
    act = defaultdict(lambda: [0.0, 0.0])
    for l in local_lines:
        k = (l["entity_id"], l["period"], l["local_account"])
        act[k][0] += l["debit"]
        act[k][1] += l["credit"]
    rows = []
    for ent in (CA, IN, EU):
        accts = [a for e, a, *_ in COA if e == ent]
        re_acct = next(a for e, a, *_ in COA if e == ent and GLOBAL[(e, a)] == "3100")
        cash_acct = next(a for e, a, *_ in COA if e == ent and GLOBAL[(e, a)] == "1000")
        bal = defaultdict(float)
        for p in PERIODS:
            if p.endswith("-01"):                      # year-end close: prior-year P&L into retained earnings
                ni = sum(bal[a] for a in accts if STMT[(ent, a)] == "PL")
                for a in accts:
                    if STMT[(ent, a)] == "PL":
                        bal[a] = 0.0
                bal[re_acct] += ni
            for a in accts:
                d, c = act.get((ent, p, a), (0.0, 0.0))
                beg = bal[a]
                bal[a] = round(beg + d - c, 2)
                rows.append({"entity_id": ent, "period": p, "local_account": a, "local_account_name": NAME[(ent, a)],
                             "statement": STMT[(ent, a)], "currency": CCY[ent], "beginning_balance": round(beg, 2),
                             "debits": round(d, 2), "credits": round(c, 2), "ending_balance": bal[a]})
            assert bal[cash_acct] > 0 or (ent == EU and p < "2025-03"), (ent, p, bal[cash_acct])
            assert abs(sum(bal[a] for a in accts)) < 0.05, (ent, p)
    return rows


IC_GLOBAL = {"1900", "1910", "2900", "2910", "3000", "4500", "5900", "7110"}


def ic_schedule():
    """Each provider's intercompany schedule: every entry with the trading partner - the intercompany accounts (with
    remeasurement), capital, and any entry referencing an intercompany document wherever it was coded (incl. assets
    bought from an affiliate). USD = document amount; local = amount booked."""
    rows = []
    for l in local_lines:
        g = GLOBAL[(l["entity_id"], l["local_account"])]
        ic_ref = l["reference"].startswith("IC-")
        coded_elsewhere = ic_ref and STMT[(l["entity_id"], l["local_account"])] == "BS" and g not in IC_GLOBAL | {"1000"}
        if not (g in IC_GLOBAL or coded_elsewhere):
            continue
        fx = "-FX-" in l["reference"]
        line_type = "Remeasurement" if fx else ("Capital" if g == "3000" else ("Asset purchase" if g == "1700" else "Transaction"))
        rows.append({
            "entity_id": l["entity_id"], "period": l["period"], "trading_partner": "US00", "local_account": l["local_account"],
            "local_account_name": l["local_account_name"], "global_account": g, "document_date": l["je_date"],
            "reference": l["reference"], "line_type": line_type, "description": l["memo"],
            "usd_amount": 0.0 if fx else (l["txn_amount"] if l["txn_amount"] != "" else 0.0),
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
    service_entity(CA)
    service_entity(IN)
    europe()
    local_lines.sort(key=lambda l: (l["entity_id"], l["je_date"], l["je_id"], l["line_no"]))
    us_lines.sort(key=lambda l: (l["je_date"], l["je_id"], l["line_no"]))
    bank_rows.sort(key=lambda b: (b["posted_date"], b["reference"]))
    for i, b in enumerate(bank_rows, start=1):
        b["bank_txn_id"] = f"BT-IC-{i:03d}"
    write(os.path.join(HERE, "entities.csv"),
          [dict(zip(["entity_id", "entity_name", "country", "functional_currency", "parent_entity_id", "role",
                     "incorporated", "books_kept_by", "tb_due"], e)) for e in ENTITIES])
    write(os.path.join(HERE, "fx_rates.csv"),
          [{"period": p, "currency": c, "average_rate": FX[(p, c)][0], "closing_rate": FX[(p, c)][1]} for p in PERIODS for c in FX_PATH])
    write(os.path.join(HERE, "chart_of_accounts_local.csv"),
          [dict(zip(["entity_id", "local_account", "local_account_name", "account_type", "statement", "global_account",
                     "translation_rate"], r)) for r in COA])
    write(os.path.join(HERE, "provider_books", "journal_entries.csv"), local_lines)
    write(os.path.join(HERE, "trial_balance_monthly.csv"), trial_balances())
    write(os.path.join(HERE, "ic_schedule.csv"), ic_schedule())
    write(os.path.join(HERE, "ic_fixed_assets.csv"), fixed_assets)
    write(os.path.join(US_DIR, "journal_entries.csv"), us_lines)
    write(os.path.join(US_DIR, "bank_statement.csv"), bank_rows)
    write(os.path.join(US_DIR, "chart_of_accounts.csv"),
          [dict(zip(["account", "account_name", "account_type", "statement", "normal_balance"], r)) for r in US_COA])
    print(f"local JE lines {len(local_lines):,}  US IC lines {len(us_lines)}  bank rows {len(bank_rows)}  IC assets {len(fixed_assets)}")


if __name__ == "__main__":
    main()
