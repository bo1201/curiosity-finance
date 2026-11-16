#!/usr/bin/env python3
"""
Generate a fake, internally consistent accounting dataset for a fictional AI SaaS
company ("Curiosity AI, Inc.") Jan-2024 to Oct-2026, with planted reconciliation outliers at the Oct-2026 close.

Everything here is invented for practice. Vendor names (Anthropic, OpenAI, Google
Cloud, AWS, Baseten) are used only as realistic labels; all amounts are fictional.

Usage:  python generate/generate_data.py && python generate/organize.py   (writes ./data/<schema>/*.csv and ./answer_key)
"""
import calendar
import os
from datetime import date, datetime, timedelta

import numpy as np
import pandas as pd

SEED = 7
rng = np.random.default_rng(SEED)
erng = np.random.default_rng(99)    # edge-case scenarios use their own stream so the base dataset is unchanged

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
OUTDIR = os.path.join(ROOT, "generate", "_out")      # raw generator output; generate/organize.py files it by source system
DATA = os.path.join(OUTDIR, "data")
KEY = os.path.join(ROOT, "answer_key")
os.makedirs(DATA, exist_ok=True)
os.makedirs(KEY, exist_ok=True)

SIM_START = date(2024, 1, 1)    # company founded; history simulated from here
FY_START = date(2026, 1, 1)     # current fiscal year (FY2026, calendar year)
END = date(2026, 10, 31)        # current close: Oct-2026 (FY2026 YTD); FY2024 and FY2025 are closed history
N_MONTHS = 34                   # Jan-2024 .. Oct-2026
LAST = N_MONTHS - 1             # month index of the current close
SH = 10                         # planted problems were designed against Dec-2025; shift them forward to the Oct-2026 close


# ----------------------------------------------------------------------------- helpers
def r2(x):
    return round(float(x) + 1e-9, 2)


def mdate(i):
    """First day of month index i (0 = Jan-2024)."""
    return date(2024 + i // 12, i % 12 + 1, 1)


def mend(i):
    d = mdate(i)
    return date(d.year, d.month, calendar.monthrange(d.year, d.month)[1])


def midx(d):
    return (d.year - 2024) * 12 + d.month - 1


def ym(d):
    return f"{d.year}-{d.month:02d}"


def sd(y, m, d=1):
    """Date shifted forward SH months (planted-problem timing relative to the current close)."""
    i = (y - 2024) * 12 + m - 1 + SH
    last = calendar.monthrange(2024 + i // 12, i % 12 + 1)[1]
    return date(2024 + i // 12, i % 12 + 1, min(d, last))


def shp(period):
    """'YYYY-MM' shifted forward SH months."""
    return ym(sd(int(period[:4]), int(period[5:7])))


CUR = ym(END)                   # '2026-10'
FY = str(END.year)              # '2026'
PRIOR = str(END.year - 1)       # '2025'


COA = [
    # acct, name, type, statement, normal balance
    ("1000", "Cash - Operating (First Harbor Bank)", "Asset", "BS", "Debit"),
    ("1010", "Cash - Customer Deposit Account (First Harbor Bank)", "Asset", "BS", "Debit"),
    ("1100", "Accounts Receivable", "Asset", "BS", "Debit"),
    ("1200", "Unbilled Receivables", "Asset", "BS", "Debit"),
    ("1250", "Contract Assets", "Asset", "BS", "Debit"),
    ("1300", "Inventory - Hardware", "Asset", "BS", "Debit"),
    ("1400", "Prepaid Expenses", "Asset", "BS", "Debit"),
    ("1450", "Prepayments & Vendor Deposits", "Asset", "BS", "Debit"),
    ("1500", "Short-term Investments", "Asset", "BS", "Debit"),
    ("1600", "Loan Receivable", "Asset", "BS", "Debit"),
    ("1700", "Fixed Assets - Computer & Server Equipment", "Asset", "BS", "Debit"),
    ("1710", "Fixed Assets - Furniture & Fixtures", "Asset", "BS", "Debit"),
    ("1750", "Accumulated Depreciation", "Contra-Asset", "BS", "Credit"),
    ("1800", "Long-term Investments", "Asset", "BS", "Debit"),
    ("1850", "Operating Lease Right-of-Use Asset", "Asset", "BS", "Debit"),
    ("2000", "Accounts Payable", "Liability", "BS", "Credit"),
    ("2010", "Ramp Card Payable", "Liability", "BS", "Credit"),
    ("2100", "Accrued Expenses - Legal", "Liability", "BS", "Credit"),
    ("2110", "Accrued Expenses - Salaries & Wages", "Liability", "BS", "Credit"),
    ("2115", "Accrued Benefits (Cigna / Principal)", "Liability", "BS", "Credit"),
    ("2120", "Accrued Expenses - Consulting", "Liability", "BS", "Credit"),
    ("2130", "Accrued Expenses - Compute / Cloud", "Liability", "BS", "Credit"),
    ("2150", "Accrued Partner Fees (revenue share)", "Liability", "BS", "Credit"),
    ("2200", "Deferred Revenue", "Liability", "BS", "Credit"),
    ("2250", "Customer Deposits", "Liability", "BS", "Credit"),
    ("2300", "Income Tax Payable", "Liability", "BS", "Credit"),
    ("2350", "Sales Tax Payable", "Liability", "BS", "Credit"),
    ("2400", "Operating Lease Liability - Current", "Liability", "BS", "Credit"),
    ("2600", "Deferred Income Tax Liability", "Liability", "BS", "Credit"),
    ("2700", "Operating Lease Liability - Noncurrent", "Liability", "BS", "Credit"),
    ("3000", "Common Stock & APIC", "Equity", "BS", "Credit"),
    ("3100", "Retained Earnings", "Equity", "BS", "Credit"),
    ("4000", "Revenue - SaaS Subscription", "Revenue", "PL", "Credit"),
    ("4010", "Revenue - Usage", "Revenue", "PL", "Credit"),
    ("4020", "Revenue - Hardware", "Revenue", "PL", "Credit"),
    ("4030", "Revenue - Implementation Services", "Revenue", "PL", "Credit"),
    ("4040", "Revenue - Support & Maintenance", "Revenue", "PL", "Credit"),
    ("4090", "Contra Revenue - Customer Credits & Research Grants", "Revenue", "PL", "Credit"),
    ("4100", "Interest Income", "Other Income", "PL", "Credit"),
    ("5000", "Cost of Revenue - Baseten", "Cost of Revenue", "PL", "Debit"),
    ("5005", "Cost of Revenue - CoreWeave", "Cost of Revenue", "PL", "Debit"),
    ("5007", "Cost of Revenue - Telephony (SkyDial)", "Cost of Revenue", "PL", "Debit"),
    ("5010", "Cost of Revenue - Anthropic", "Cost of Revenue", "PL", "Debit"),
    ("5020", "Cost of Revenue - OpenAI", "Cost of Revenue", "PL", "Debit"),
    ("5030", "Cost of Revenue - Google Cloud", "Cost of Revenue", "PL", "Debit"),
    ("5040", "Cost of Revenue - AWS", "Cost of Revenue", "PL", "Debit"),
    ("5050", "Cost of Revenue - Hardware", "Cost of Revenue", "PL", "Debit"),
    ("5060", "Cost of Revenue - Personnel (Support & Infra Ops)", "Cost of Revenue", "PL", "Debit"),
    ("5070", "Cost of Revenue - Freight & Fulfillment", "Cost of Revenue", "PL", "Debit"),
    ("5090", "Cost of Revenue - Partner Revenue Share", "Cost of Revenue", "PL", "Debit"),
    ("6000", "Salaries & Wages", "Operating Expense", "PL", "Debit"),
    ("6010", "Employer Payroll Taxes", "Operating Expense", "PL", "Debit"),
    ("6020", "Employee Benefits", "Operating Expense", "PL", "Debit"),
    ("6070", "Stock-Based Compensation", "Operating Expense", "PL", "Debit"),
    ("6100", "Legal Fees", "Operating Expense", "PL", "Debit"),
    ("6200", "Consulting Fees", "Operating Expense", "PL", "Debit"),
    ("6300", "Software & Subscriptions", "Operating Expense", "PL", "Debit"),
    ("6400", "Insurance", "Operating Expense", "PL", "Debit"),
    ("6500", "Rent", "Operating Expense", "PL", "Debit"),
    ("6600", "Depreciation Expense", "Operating Expense", "PL", "Debit"),
    ("6700", "Marketing", "Operating Expense", "PL", "Debit"),
    ("6750", "Travel, Meals & Entertainment", "Operating Expense", "PL", "Debit"),
    ("6760", "Recruiting & Training", "Operating Expense", "PL", "Debit"),
    ("6770", "Office Supplies & Small Equipment", "Operating Expense", "PL", "Debit"),
    ("6780", "Facilities, Utilities & Maintenance", "Operating Expense", "PL", "Debit"),
    ("6800", "Bank Fees", "Operating Expense", "PL", "Debit"),
    ("6850", "Loss on Disposal of Fixed Assets", "Operating Expense", "PL", "Debit"),
    ("6900", "Income Tax Expense - Current", "Income Tax", "PL", "Debit"),
    ("6910", "Income Tax Expense - Deferred", "Income Tax", "PL", "Debit"),
]
ACCT_NAME = {a: n for a, n, *_ in COA}

# departments: (id, name, category, payroll headcount share)
DEPTS = [
    ("110", "Engineering - Platform", "R&D", 0.20),
    ("120", "Engineering - ML & AI", "R&D", 0.15),
    ("131", "Product - Clinical Documentation", "R&D", 0.04),
    ("132", "Product - Legal Transcription", "R&D", 0.03),
    ("133", "Product - Sales Call Intelligence", "R&D", 0.03),
    ("134", "Product - Platform & API", "R&D", 0.03),
    ("210", "Sales", "S&M", 0.13),
    ("220", "Marketing", "S&M", 0.07),
    ("230", "Customer Success", "S&M", 0.09),
    ("310", "Finance (FP&A & Treasury)", "G&A", 0.03),
    ("315", "Accounting", "G&A", 0.04),
    ("320", "Legal", "G&A", 0.02),
    ("330", "Human Resources", "G&A", 0.04),
    ("335", "Workplace & Facilities", "G&A", 0.02),
    ("340", "IT & Security", "G&A", 0.03),
    ("350", "Executive", "G&A", 0.05),
    ("360", "Supply Chain & Fulfillment", "G&A", 0.03),
]
DEPT_NAME = {d: n for d, n, _, _ in DEPTS}
DEPT_CAT = {d: c for d, _, c, _ in DEPTS}
PAYROLL_DEPTS = [(d, sh) for d, _, _, sh in DEPTS if sh > 0]

# default department for P&L lines that don't carry one explicitly
SOFTWARE_DEPT = {"Salesforce": "210", "Slack": "340", "Oracle NetSuite": "315", "Datadog": "110", "Google Cloud": "110"}

# compute COGS is charged to the departments whose products/workloads consume it (R&D, S&M and G&A)
COMPUTE_SPLIT = {
    "5010": [("131", 0.40), ("132", 0.25), ("133", 0.20), ("134", 0.15)],                 # Anthropic
    "5020": [("131", 0.20), ("133", 0.40), ("134", 0.30), ("230", 0.10)],                 # OpenAI (230 = support copilot)
    "5030": [("110", 0.30), ("120", 0.40), ("134", 0.30)],                                # Google Cloud
    "5040": [("110", 0.60), ("134", 0.25), ("340", 0.15)],                                # AWS (340 = security tooling)
    "5000": [("120", 0.70), ("131", 0.30)],                                               # Baseten
    "5005": [("120", 0.60), ("110", 0.40)],                                               # CoreWeave
    "5007": [("133", 0.70), ("230", 0.30)],                                               # SkyDial telephony
}
# share of each department's payroll charged to Cost of Revenue (5060) instead of opex (6000)
PAYROLL_COGS_PCT = {"230": 0.50, "110": 0.25, "360": 0.60}

def default_dept(account, party):
    return {"5050": "360", "5090": "210", "6100": "320", "6200": "315", "6300": SOFTWARE_DEPT.get(party, "340"), "6400": "310",
            "6500": "335", "6600": "340", "6700": "220", "6800": "310", "6850": "315"}.get(account)
PL_ACCTS = {a for a, _, _, s, _ in COA if s == "PL"}

# ----------------------------------------------------------------------------- ledger
JES, LINES, BANK, KEYROWS = [], [], [], []
BANK_DEP = []   # customer deposit account (1010) bank statement
_key = [0]


def post(d, source, entries, memo, ref="", created_by="system", approved_by="auto",
         created_at=None, bank=None):
    """entries: list of (account, amount[+debit/-credit], party). bank: None|False|dict."""
    ents = [(e[0], r2(e[1]), e[2], e[3] if len(e) > 3 else None, e[4] if len(e) > 4 else None)
            for e in entries if r2(e[1]) != 0]
    tot = round(sum(e[1] for e in ents), 2)
    assert abs(tot) < 0.005, (memo, tot, ents)
    _key[0] += 1
    k = _key[0]
    if created_at is None:
        created_at = datetime(d.year, d.month, d.day, int(rng.integers(8, 19)), int(rng.integers(0, 60)))
    JES.append(dict(key=k, je_date=d, source=source, memo=memo, reference=ref,
                    created_by=created_by, approved_by=approved_by, created_at=created_at))
    for i, (a, amt, p, dpt, prd) in enumerate(ents, 1):
        LINES.append(dict(key=k, line_no=i, account=a, amount=amt, party=p, department_id=dpt, product_id=prd))
        if a == "1010" and bank is not False:
            b = bank or {}
            BANK_DEP.append(dict(date=d + timedelta(days=b.get("lag") or 0), description=b.get("desc") or
                                 (f"INCOMING WIRE {p.upper()}" if amt > 0 else f"TRANSFER TO OPERATING {p.upper()}"),
                                 amount=amt, reference=ref))
        if a == "1000" and bank is not False:
            b = bank or {}
            lag = b.get("lag")
            if lag is None:
                lag = int(rng.integers(0, 2)) if amt > 0 else int(rng.integers(1, 3))
            desc = b.get("desc") or (f"ACH CREDIT {p.upper()}" if amt > 0 else f"ACH DEBIT {p.upper()}")
            BANK.append(dict(date=d + timedelta(days=lag), description=desc, amount=amt, reference=ref))
    return k


def key(id_, area, account, period, kind, description, amount, where, legit=False):
    KEYROWS.append(dict(outlier_id=id_, area=area, account=account, period=period, type=kind,
                        description=description, amount=r2(amount), where_to_find=where,
                        is_error="No - legitimate item to explain" if legit else "Yes"))


# ----------------------------------------------------------------------------- equity
post(SIM_START, "Manual", [("1000", 25_000_000, "Series A investors"), ("3000", -25_000_000, "Series A investors")],
     "Series A preferred stock issuance", ref="EQ-0001", created_by="a.garcia", approved_by="cfo.l.wong",
     bank={"desc": "INCOMING WIRE SERIES A FUNDING", "lag": 0})
post(date(2024, 6, 17), "Manual", [("1000", 80_000_000, "Series B investors"), ("3000", -80_000_000, "Series B investors")],
     "Series B preferred stock issuance (10,000,000 sh at $8.00)", ref="EQ-0002", created_by="a.garcia",
     approved_by="cfo.l.wong", bank={"desc": "INCOMING WIRE SERIES B FUNDING", "lag": 0})

# ----------------------------------------------------------------------------- products, contract templates, customers & contracts
PRODUCTS = [
    dict(product_id="P1", product_name="Curiosity Clinical Notes", product_type="SaaS", pricing_unit="per seat per month", list_price=150.00),
    dict(product_id="P2", product_name="Curiosity Legal Transcribe", product_type="SaaS", pricing_unit="per seat per month", list_price=120.00),
    dict(product_id="P3", product_name="Curiosity Sales Call Intelligence", product_type="SaaS", pricing_unit="per seat per month", list_price=90.00),
    dict(product_id="P4", product_name="Edge Recorder Kit", product_type="Hardware", pricing_unit="each", list_price=1_200.00),
    dict(product_id="P5", product_name="Mic Array Add-on", product_type="Hardware", pricing_unit="each", list_price=300.00),
]
PROD = {p["product_id"]: p for p in PRODUCTS}
SKU_OF = {"P4": "HW-KIT", "P5": "HW-MIC"}
REV_ACCT = {"Sales Tax": "2350", "Subscription": "4000", "Amended Subscription": "4000", "Pilot Subscription": "4000", "Pilot Credit": "4000", "Committed Usage": "4010", "Usage": "4010", "Hardware": "4020", "Implementation": "4030",
            "Premium Support": "4040", "Hardware Support": "4040"}
TERMS_DAYS = {"Net 15": 15, "Net 30": 30, "Net 45": 45, "Net 60": 60, "Net 90": 90}

PLACES = ["Riverside", "Oakland", "Sunset", "Mission", "Harbor", "Summit", "Cedar", "Lakeview", "Hillcrest", "Pacific",
          "Golden State", "Bayview", "Redwood", "Sierra", "Coastal", "Valley", "Northgate", "Westlake", "Eastside",
          "Brookside", "Maplewood", "Pinecrest", "Silver Lake", "Mesa", "Canyon", "Fairview", "Glenwood", "Highland",
          "Ironwood", "Juniper", "Kingston", "Laurel", "Meadowbrook", "Newport", "Orchard", "Parkside", "Rosewood",
          "Seaside", "Tahoe", "Union Square", "Vista", "Willow Creek", "Alder", "Birchwood", "Clearwater", "Del Mar",
          "Elmwood", "Foothill", "Hampton", "Jefferson", "Kensington", "Liberty", "Marina", "Noe Valley", "Ocean",
          "Presidio", "Sacramento", "San Mateo", "Fremont", "Berkeley"]
SEGMENTS = {
    "Healthcare (Clinical Documentation)": ["Family Clinic", "Pediatrics", "Orthopedics", "Dermatology", "Urgent Care",
        "Medical Group", "Cardiology Associates", "Physical Therapy", "Dental Group", "Behavioral Health",
        "Women's Health Center", "Eye Care Center", "Community Hospital", "Primary Care"],
    "Legal (Legal Transcription)": ["Law Group", "Legal Associates", "Injury Lawyers", "Family Law Firm",
        "Immigration Law Office", "Estate Planning Attorneys", "Court Reporting Services", "Employment Law Firm"],
    "Sales Teams (Sales Call Intelligence)": ["Insurance Agency", "Realty Group", "Auto Group", "Mortgage Company",
        "Solar Installers", "Staffing Agency", "Wealth Advisors", "Home Security Sales"],
    "Contact Centers (Sales Call Intelligence)": ["Call Center", "Customer Support Center", "Answering Service",
        "Collections Agency", "Appointment Scheduling Service", "Telesales Group", "Help Desk Outsourcing", "Customer Care Center"],
}
SEG_PRODUCT = {"Healthcare (Clinical Documentation)": "P1", "Legal (Legal Transcription)": "P2",
               "Sales Teams (Sales Call Intelligence)": "P3", "Contact Centers (Sales Call Intelligence)": "P3"}
SEG_P = [0.45, 0.22, 0.18, 0.15]
seg_names = list(SEGMENTS)
_used = set()
cust_list = []
while len(cust_list) < 499:
    seg = seg_names[int(rng.choice(4, p=SEG_P))]
    nm = f"{rng.choice(PLACES)} {rng.choice(SEGMENTS[seg])}"
    if nm not in _used and nm != "Granite Legal Group":
        _used.add(nm)
        cust_list.append((nm, seg))

# ---- price book: each SaaS product has 3 tiers + a usage-based plan
PLANS = [
    # plan_id, product, tier, name, pricing model, unit, list price, annual minimum, usage unit, units per seat-equivalent / month
    ("P1-T1", "P1", "Tier 1", "Clinical Notes Essentials", "Per seat", "provider seat / month", 99.0, 0, None, 0),
    ("P1-T2", "P1", "Tier 2", "Clinical Notes Professional (EHR integrated)", "Per seat", "provider seat / month", 179.0, 0, None, 0),
    ("P1-T3", "P1", "Tier 3", "Clinical Notes Enterprise Unlimited", "Unlimited seats - flat annual platform fee",
     "per estimated provider / year", 1_400.0, 60_000, None, 0),
    ("P1-UB", "P1", "Usage", "Clinical Notes Pay-per-Encounter", "Encounter-based - annual committed minimum + overage",
     "per patient encounter", 1.75, 0, "encounters", 90),
    ("P2-T1", "P2", "Tier 1", "Legal Transcribe Solo", "Per seat", "attorney seat / month", 79.0, 0, None, 0),
    ("P2-T2", "P2", "Tier 2", "Legal Transcribe Firm", "Per seat", "attorney seat / month", 139.0, 0, None, 0),
    ("P2-T3", "P2", "Tier 3", "Legal Transcribe Enterprise Unlimited", "Unlimited seats - flat annual platform fee",
     "per estimated attorney / year", 1_100.0, 40_000, None, 0),
    ("P2-UB", "P2", "Usage", "Legal Transcribe Pay-per-Hour", "Audio-hour based - annual committed minimum + overage",
     "per audio hour", 10.0, 0, "audio hours", 12),
    ("P3-T1", "P3", "Tier 1", "Sales Call Intelligence Starter", "Per seat", "rep seat / month", 49.0, 0, None, 0),
    ("P3-T2", "P3", "Tier 2", "Sales Call Intelligence Pro", "Per seat", "rep seat / month", 99.0, 0, None, 0),
    ("P3-T3", "P3", "Tier 3", "Sales Call Intelligence Enterprise Unlimited", "Unlimited seats - flat annual platform fee",
     "per estimated rep / year", 800.0, 30_000, None, 0),
    ("P3-UB", "P3", "Usage", "Sales Call Intelligence Pay-per-Minute", "Call-minute based - annual committed minimum + overage",
     "per call minute", 0.06, 0, "call minutes", 1_500),
]
PLAN = {p[0]: dict(plan_id=p[0], product_id=p[1], tier=p[2], plan_name=p[3], pricing_model=p[4], pricing_unit=p[5],
                   list_price=p[6], annual_minimum=p[7], usage_unit=p[8], units_per_seat_month=p[9]) for p in PLANS}
TIER_RANK = {"Tier 1": 1, "Tier 2": 2, "Tier 3": 3}

# ---- 50 contract templates (commercial terms): 46 SaaS + 4 hardware-only
HW_OPTS = ["None", "Kits at list, billed on shipment", "Kits + Mics at 50% off, billed on shipment",
           "Kits included free (bundled)"]
IMPL_OPTS = ["None", "Ratable over term (not distinct)", "Distinct service - recognized over 3-month implementation"]
BILL_OPTS = ["Monthly in advance", "Quarterly in advance", "Annual in advance", "Upfront full term",
             "Annual in advance - billing starts at go-live (month 4)", "Annual in advance - ramped 50% / 75% / 100%"]
PAY_TERMS = ["Net 15", "Net 30", "Net 45", "Net 60", "Net 90"]
combos = []
for prod in ("P1", "P2", "P3"):
    for term in (12, 24, 36, 48):
        for bill in BILL_OPTS:
            if bill in ("Upfront full term", BILL_OPTS[5]) and term == 12:
                continue
            for impl in IMPL_OPTS:
                if bill == BILL_OPTS[4] and impl == "None":
                    continue                      # go-live billing only makes sense with an implementation
                for sup in (0.0, 0.15, 0.20):
                    for hw in (HW_OPTS if prod != "P3" else ["None"]):
                        combos.append((prod, term, bill, impl, sup, hw))
TEMPLATES = []

def add_template(prod, term, bill, impl, sup, hw, hw_kind="", disc=None, terms=None):
    tid = f"T{len(TEMPLATES) + 1:02d}"
    disc = float(rng.choice([0.0, 0.05, 0.10, 0.15])) if disc is None else disc
    terms = str(rng.choice(PAY_TERMS, p=[0.1, 0.45, 0.2, 0.15, 0.1])) if terms is None else terms
    parts = [PROD[prod]["product_name"], f"{term}-mo" if term else "one-time", bill, terms]
    if impl != "None":
        parts.append("Impl " + ("ratable" if impl.startswith("Ratable") else "distinct"))
    if sup:
        parts.append(f"Premium support {sup:.0%}")
    if hw != "None":
        parts.append("HW: " + hw.split(",")[0])
    if disc:
        parts.append(f"{disc:.0%} discount")
    TEMPLATES.append(dict(template_id=tid, template_name=" | ".join(parts), product_id=prod,
                          product_name=PROD[prod]["product_name"], term_months=term, billing_frequency=bill,
                          implementation=impl, premium_support_pct=sup, hardware_bundle=hw,
                          subscription_discount_pct=disc, payment_terms=terms, auto_renew=prod in ("P1", "P2", "P3"),
                          _hw_kind=hw_kind))

add_template("P2", 12, "Annual in advance", "None", 0.0, "None", disc=0.0, terms="Net 30")   # Granite (O28)
for prod, k in (("P1", 17), ("P2", 13), ("P3", 15)):
    pool = [c for c in combos if c[0] == prod and c != ("P2", 12, "Annual in advance", "None", 0.0, "None")]
    wts = np.array([4.0 if c[1] == 12 else 1.0 for c in pool])
    for j in sorted(rng.choice(len(pool), size=k, replace=False, p=wts / wts.sum())):
        add_template(*pool[j])
add_template("P4", 0, "Billed on shipment", "None", 0.0, "Kits at list", hw_kind="kits", disc=0.0)
add_template("P4", 0, "Billed on shipment", "None", 0.0, "Kits + Mics at list", hw_kind="kits_mics", disc=0.0)
add_template("P4", 12, "Hardware on shipment; support plan billed upfront", "None", 0.0,
             "Kits + 12-month hardware support plan (10% of list)", hw_kind="kits_support", disc=0.0)
add_template("P5", 0, "Prepaid at order; ships following month", "None", 0.0, "Mic Arrays at list",
             hw_kind="mics_prepaid", disc=0.0, terms="Net 15")
TPL = {t["template_id"]: t for t in TEMPLATES}
assert len(TEMPLATES) == 50

weights = np.linspace(1, 3, LAST)
weights /= weights.sum()
CUSTOMERS, CONTRACTS, CLINES, REVSCHED, BILLING, USAGE, SHIP_PLAN = [], [], [], [], [], [], []
USAGE_STMT, ARR_MOVES, AMENDMENTS = [], [], []
CHURNED = []
STATE = {}
REV_SCALE = 11.0          # enterprise-sized customers (500-employee company, ~$130M revenue)
T3_MIN, BIG = round(15 * REV_SCALE), round(40 * REV_SCALE)
SEAT_MEDIAN = {p: round(v * REV_SCALE) for p, v in {"P1": 18, "P2": 14, "P3": 30}.items()}


def split_even(total, n):
    base = r2(total / n)
    return [base] * (n - 1) + [r2(total - base * (n - 1))]


def freq_k(freq, n):
    if freq.startswith("Monthly"):
        return 1
    if freq.startswith("Quarterly"):
        return 3
    if freq == "Upfront full term":
        return n
    return 12


def bill_events(vec, freq):
    """Group a per-month billed vector into invoices: chunks start at the first billable month."""
    n = len(vec)
    first = next((i for i, v in enumerate(vec) if v), None)
    if first is None:
        return []
    k = freq_k(freq, n - first)
    return [(c, min(c + k, n), r2(sum(vec[c:min(c + k, n)]))) for c in range(first, n, k)]


def build_contract(cid, cname, tpl, plan_id, s, n, order_type, seq, specs, start_date=None, ship_date=None,
                   parent=None, arr=0.0, seats=None, terms=None, freq=None):
    """specs: dict(element, product_id, qty, ssp, billed, pattern[, rec_off, rec_n, bill_vec, consumption]).
    Price is allocated to performance obligations on relative SSP; each obligation gets its own pattern."""
    ctr = f"CT-{cid[1:]}-{seq:02d}"
    start_date = start_date or mdate(s)
    terms = terms or tpl["payment_terms"]
    freq = freq or tpl["billing_frequency"]
    if ship_date is None:
        ship_date = (mdate(s + 1) + timedelta(days=int(rng.integers(5, 15)))) if tpl.get("_hw_kind") == "mics_prepaid" \
            else start_date + timedelta(days=int(rng.integers(5, 20)))
    tp = r2(sum(e["billed"] for e in specs))
    ssp = sum(e["ssp"] for e in specs)
    done = 0.0
    for k_, e in enumerate(specs):
        e["alloc"] = r2(tp - done) if k_ == len(specs) - 1 else r2(tp * e["ssp"] / ssp)
        done = r2(done + e["alloc"])
    pl = PLAN.get(plan_id, {})
    CONTRACTS.append(dict(contract_id=ctr, master_agreement_id=f"MSA-{cid}", parent_contract_id=parent or "",
                          customer_id=cid, customer_name=cname, order_type=order_type, template_id=tpl["template_id"],
                          product_id=tpl["product_id"], plan_id=plan_id or "", plan_name=pl.get("plan_name", "Hardware order"),
                          tier=pl.get("tier", ""), pricing_model=pl.get("pricing_model", "One-time hardware"),
                          seats=seats if seats is not None else "", start_date=start_date,
                          end_date=mend(s + n - 1) if n else ship_date, term_months=n, billing_frequency=freq,
                          payment_terms=terms, total_ssp=r2(ssp), total_contract_value=tp, arr_change=r2(arr),
                          amendment_count=0, current_plan_id=plan_id or "", current_end_date=mend(s + n - 1) if n else ship_date,
                          current_billing_frequency=freq, current_payment_terms=terms))
    emit_lines(ctr, cid, cname, plan_id, s, n, specs, ship_date, start_date, terms, freq, tpl, version=1, first_line=1)
    STATE[ctr] = dict(cid=cid, cname=cname, tpl=tpl, plan=plan_id, s=s, n=n, freq=freq, terms=terms, seats=seats,
                      lines=len(specs), version=1, has_exp=False, amendments=0, row=CONTRACTS[-1])
    return ctr


def emit_lines(ctr, cid, cname, plan_id, s, n, specs, ship_date, start_date, terms, freq, tpl, version, first_line,
               amendment_id=""):
    for ln_no, e in enumerate(specs, first_line):
        el, pid, a, bil, pat = e["element"], e["product_id"], e["alloc"], e["billed"], e["pattern"]
        if pat == "ship":
            method, rs_, re_, sched = "Point in time - on shipment", ship_date, ship_date, [(midx(ship_date), a)]
        elif pat == "distinct3":
            method, rs_, re_ = "Over time - as delivered (3-month implementation)", mdate(s), mend(s + 2)
            sched = list(zip(range(s, s + 3), split_even(a, 3)))
        elif pat == "commit":
            method, rs_, re_ = ("Over time - as consumed; unused commitment recognized as breakage at end of each "
                                "contract year"), mdate(s), mend(s + n - 1)
            sched = [(s + m, r2(a * f)) for m, f in enumerate(e["consumption"])]
            sched[-1] = (sched[-1][0], r2(a - sum(x for _, x in sched[:-1])))
        else:
            o, L = e.get("rec_off", 0), e.get("rec_n", n)
            method = "Over time - ratable (straight-line)" + (" - not distinct; over contract term" if el == "Implementation" else "")
            if e.get("ramped"):
                method += " - ramped billing recognized straight-line"
            if version > 1:
                method += f" - prospective after amendment {amendment_id}"
            rs_, re_ = mdate(s + o), mend(s + o + L - 1)
            sched = list(zip(range(s + o, s + o + L), split_even(a, L)))
        CLINES.append(dict(contract_id=ctr, version=version, amendment_id=amendment_id, line_no=ln_no, customer_id=cid,
                           customer_name=cname, element=el, product_id=pid, product_name=PROD[pid]["product_name"],
                           plan_id=plan_id or "", quantity=e["qty"], ssp_list_value=r2(e["ssp"]), billed_value=bil,
                           allocated_transaction_price=a, allocation_difference=r2(a - bil), revenue_account=REV_ACCT[el],
                           recognition_method=method, recognition_start=rs_, recognition_end=re_))
        for m, amt in sched:
            if amt:
                REVSCHED.append(dict(contract_id=ctr, version=version, line_no=ln_no, customer_id=cid, customer_name=cname,
                                     element=el, product_id=pid, revenue_account=REV_ACCT[el], period=ym(mdate(m)),
                                     amount=amt, status="Recognized" if m <= LAST else "Scheduled"))
        if el == "Pilot Credit":
            BILLING.append(dict(contract_id=ctr, customer_id=cid, customer_name=cname, invoice_date=mdate(s), element=el,
                                product_id=pid, amount=bil, service_start=None, service_end=None, terms=terms))
            continue
        if bil <= 0 and "bill_vec" not in e:
            continue
        if el in ("Subscription", "Premium Support", "Committed Usage", "Amended Subscription", "Pilot Subscription"):
            f_ = "Quarterly in advance" if (el == "Committed Usage" and freq.startswith("Monthly")) else freq
            vec = e.get("bill_vec") or split_even(bil, n)
            for c0, c1, amt in bill_events(vec, f_):
                if amt:
                    BILLING.append(dict(contract_id=ctr, customer_id=cid, customer_name=cname, invoice_date=mdate(s + c0),
                                        element=el, product_id=pid, amount=amt, service_start=mdate(s + c0),
                                        service_end=mend(s + c1 - 1), terms=terms))
        elif el == "Implementation":
            pts = [(mdate(s), r2(bil / 2)), (mdate(s + 2) + timedelta(days=14), r2(bil - r2(bil / 2)))] \
                if pat == "distinct3" else [(mdate(s), bil)]
            for d, amt in pts:
                BILLING.append(dict(contract_id=ctr, customer_id=cid, customer_name=cname, invoice_date=d, element=el,
                                    product_id=pid, amount=amt, service_start=None, service_end=None, terms=terms))
        elif el == "Hardware Support":
            BILLING.append(dict(contract_id=ctr, customer_id=cid, customer_name=cname, invoice_date=start_date, element=el,
                                product_id=pid, amount=bil, service_start=mdate(s), service_end=mend(s + n - 1), terms=terms))
        elif el == "Hardware":
            bd = start_date if tpl.get("_hw_kind") == "mics_prepaid" else ship_date
            BILLING.append(dict(contract_id=ctr, customer_id=cid, customer_name=cname, invoice_date=bd, element=el,
                                product_id=pid, amount=bil, service_start=None, service_end=None, terms=terms))
        if el == "Hardware":
            SHIP_PLAN.append(dict(contract_id=ctr, customer_id=cid, customer_name=cname, product_id=pid,
                                  sku=SKU_OF[pid], quantity=e["qty"], ship_date=ship_date))


def hw_specs(tpl, kits_for, at_list=False):
    """Hardware elements for a SaaS order (bundle per template; add-on orders always at list)."""
    hw = tpl["hardware_bundle"]
    if hw == "None" or kits_for <= 0:
        return []
    f = 1.0 if (at_list or "at list" in hw) else 0.5 if "50%" in hw else 0.0
    kits = max(1, round(kits_for * 1.0 * rng.uniform(0.8, 1.2)))
    out_ = [dict(element="Hardware", product_id="P4", qty=kits, ssp=kits * 1_200.0, billed=r2(kits * 1_200.0 * f), pattern="ship")]
    if "Mics" in hw:
        mics = max(1, round(kits * 0.5))
        out_.append(dict(element="Hardware", product_id="P5", qty=mics, ssp=mics * 300.0, billed=r2(mics * 300.0 * f), pattern="ship"))
    return out_


def plan_monthly(plan_id, seats, mult):
    pl = PLAN[plan_id]
    if pl["tier"] in ("Tier 1", "Tier 2"):
        return seats * pl["list_price"] * mult
    return max(pl["annual_minimum"], seats * pl["list_price"]) * mult / 12


def sub_specs(tpl, plan_id, n, seats, mult, first, kits_for=0, freq=None):
    """Subscription (or committed usage) + implementation + premium support (+ hardware) for an order."""
    pl, prod, disc = PLAN[plan_id], tpl["product_id"], tpl["subscription_discount_pct"]
    freq = freq or tpl["billing_frequency"]
    specs = []
    golive = first and "go-live" in freq and n > 6
    ramped = "ramped" in freq and n >= 24
    if pl["tier"] != "Usage":
        mo = plan_monthly(plan_id, seats, mult)
        off = 3 if golive else 0
        L = n - off
        lst = r2(mo * L)
        factors = [(0.5 if m // 12 == 0 else 0.75 if m // 12 == 1 else 1.0) if ramped else 1.0 for m in range(L)]
        vec = [0.0] * off + [r2(mo * (1 - disc) * f) for f in factors]
        specs.append(dict(element="Subscription", product_id=prod, qty=seats if pl["tier"] != "Tier 3" else 1, ssp=lst,
                          billed=r2(sum(vec)), pattern="ratable", rec_off=off, rec_n=L, bill_vec=vec, ramped=ramped))
    else:   # committed usage
        rate = pl["list_price"] * mult
        units = [seats * pl["units_per_seat_month"] * rng.uniform(0.75, 1.25) * (1 + 0.015 * m) for m in range(n)]
        commit_annual = r2(np.mean(units) * 12 * rate * rng.uniform(0.75, 1.05))
        commit = r2(commit_annual * n / 12)
        cons = []
        for y0 in range(0, n, 12):
            y1 = min(y0 + 12, n)
            left = commit_annual * (y1 - y0) / 12
            for m in range(y0, y1):
                val = units[m] * rate
                used = min(val, left)
                left -= used
                if s_abs[0] + m <= LAST:
                    USAGE_STMT.append(dict(contract_id=None, customer_id=None, usage_month=ym(mdate(s_abs[0] + m)),
                                           plan_id=plan_id, usage_unit=pl["usage_unit"], units=round(units[m]),
                                           unit_price=round(rate, 4), usage_value=r2(val), commitment_consumed=r2(used),
                                           overage=r2(val - used)))
                    if val - used > 0.005:
                        USAGE.append(dict(midx=s_abs[0] + m, amount=r2(val - used), product_id=prod))
                cons.append(used / commit)
            cons[-1] += left / commit          # breakage at contract-year end
        specs.append(dict(element="Committed Usage", product_id=prod, qty=1, ssp=commit, billed=r2(commit * (1 - disc)),
                          pattern="commit", consumption=cons))
    base = specs[0]
    if first and tpl["implementation"] != "None":
        fee = float(min(75_000 * REV_SCALE / 2, max(15_000, round(450 * seats, -2)))) if pl["tier"] == "Tier 3" else \
            float(min(40_000 * REV_SCALE / 2, max(2_500, round(300 * seats, -2))))
        specs.append(dict(element="Implementation", product_id=prod, qty=1, ssp=fee, billed=fee,
                          pattern="distinct3" if tpl["implementation"].startswith("Distinct") else "ratable"))
    if tpl["premium_support_pct"]:
        p_ = tpl["premium_support_pct"]
        sup = dict(element="Premium Support", product_id=prod, qty=base["qty"], ssp=r2(base["ssp"] * p_),
                   billed=r2(base["billed"] * p_), pattern=base["pattern"] if base["pattern"] != "commit" else "ratable")
        if "bill_vec" in base:
            sup.update(bill_vec=[r2(v * p_) for v in base["bill_vec"]], rec_off=base["rec_off"], rec_n=base["rec_n"],
                       billed=r2(sum(r2(v * p_) for v in base["bill_vec"])))
        specs.append(sup)
    specs += hw_specs(tpl, kits_for)
    return specs


def arr_of(specs, n):
    return sum(e["billed"] for e in specs if e["element"] in ("Subscription", "Committed Usage", "Premium Support",
                                                                "Amended Subscription")) / max(n, 1) * 12


s_abs = [0]   # absolute start month of the order being built (used by committed-usage simulation)


def finish_usage(ctr, cid, cname, start_idx):
    for u in USAGE_STMT:
        if u["contract_id"] is None:
            u.update(contract_id=ctr, customer_id=cid)
    for u in USAGE:
        if "contract_id" not in u:
            u.update(contract_id=ctr, customer_id=cid, customer_name=cname)


def amend(ctr, m, kind, new_plan=None, new_freq=None, new_terms=None, extend=0):
    """Contract amendment effective month m. Prospective treatment (ASC 606-10-25-13a): remaining services are
    distinct, so unrecognized consideration + new consideration is recognized over the remaining (or extended) term."""
    st = STATE[ctr]
    st["amendments"] += 1
    aid = f"AMD-{ctr[3:]}-{st['amendments']}"
    eff = mdate(m)
    old = dict(plan=st["plan"], freq=st["freq"], terms=st["terms"], end=mend(st["s"] + st["n"] - 1))
    new_plan, new_freq, new_terms = new_plan or st["plan"], new_freq or st["freq"], new_terms or st["terms"]
    if kind != "Payment terms change" and ("ramped" in new_freq or "go-live" in new_freq):
        new_freq = "Annual in advance"      # amended billing is re-papered as flat annual billing
    row = st["row"]
    if kind == "Payment terms change":
        for b in BILLING:
            if b["contract_id"] == ctr and b["invoice_date"] >= eff:
                b["terms"] = new_terms
        treatment, carried, new_cons = "No change to revenue - billing terms only", 0.0, 0.0
    else:
        p_m = ym(eff)
        rec_before = sum(r["amount"] for r in REVSCHED if r["contract_id"] == ctr and r["period"] < p_m)
        billed_before = sum(b["amount"] for b in BILLING if b["contract_id"] == ctr and b["invoice_date"] < eff)
        REVSCHED[:] = [r for r in REVSCHED if not (r["contract_id"] == ctr and r["period"] >= p_m and r["element"] != "Hardware")]
        BILLING[:] = [b for b in BILLING if not (b["contract_id"] == ctr and b["invoice_date"] >= eff and b["element"] != "Hardware")]
        carried = r2(billed_before - rec_before)
        end_idx = st["s"] + st["n"] - 1 + extend
        rem = end_idx - m + 1
        mult = 1.05 ** (1 if extend else 0)
        tpl = st["tpl"]
        disc = tpl["subscription_discount_pct"]
        mo = plan_monthly(new_plan, st["seats"], mult)
        vec = [r2(mo * (1 - disc))] * rem
        specs = [dict(element="Subscription", product_id=tpl["product_id"],
                      qty=1 if PLAN[new_plan]["tier"] == "Tier 3" else st["seats"], ssp=r2(mo * rem),
                      billed=r2(sum(vec)), pattern="ratable", bill_vec=vec)]
        if tpl["premium_support_pct"]:
            p_ = tpl["premium_support_pct"]
            v2 = [r2(v * p_) for v in vec]
            specs.append(dict(element="Premium Support", product_id=tpl["product_id"], qty=st["seats"],
                              ssp=r2(mo * rem * p_), billed=r2(sum(v2)), pattern="ratable", bill_vec=v2))
        new_cons = r2(sum(e["billed"] for e in specs))
        tp = r2(carried + new_cons)
        ssp = sum(e["ssp"] for e in specs)
        done = 0.0
        for k_, e in enumerate(specs):
            e["alloc"] = r2(tp - done) if k_ == len(specs) - 1 else r2(tp * e["ssp"] / ssp)
            done = r2(done + e["alloc"])
        # billed for the new consideration only; carried amount was billed (or will be collected) under the original
        emit_lines(ctr, st["cid"], st["cname"], new_plan, m, rem, specs, None, eff, new_terms, new_freq, tpl,
                   version=st["version"] + 1, first_line=st["lines"] + 1, amendment_id=aid)
        st["lines"] += len(specs)
        st["version"] += 1
        st["n"] = end_idx - st["s"] + 1
        treatment = ("Prospective - remaining services distinct: unrecognized consideration "
                     f"({carried:,.2f}) + new consideration ({new_cons:,.2f}) recognized over remaining {rem} months")
    AMENDMENTS.append(dict(amendment_id=aid, contract_id=ctr, customer_id=st["cid"], customer_name=st["cname"],
                           effective_date=eff, amendment_type=kind, old_plan=old["plan"], new_plan=new_plan,
                           old_billing_frequency=old["freq"], new_billing_frequency=new_freq,
                           old_payment_terms=old["terms"], new_payment_terms=new_terms, old_end_date=old["end"],
                           new_end_date=mend(st["s"] + st["n"] - 1), unrecognized_consideration_carried=carried,
                           new_consideration=new_cons, accounting_treatment=treatment))
    st.update(plan=new_plan, freq=new_freq, terms=new_terms)
    row.update(amendment_count=st["amendments"], current_plan_id=new_plan, current_end_date=mend(st["s"] + st["n"] - 1),
               current_billing_frequency=new_freq, current_payment_terms=new_terms)
    return aid


def initial_plan(prod, seats):
    r = rng.random()
    if seats >= BIG:
        return f"{prod}-T3" if r < 0.55 else f"{prod}-UB" if r < 0.8 else f"{prod}-T2"
    if seats >= T3_MIN:
        return f"{prod}-T2" if r < 0.5 else f"{prod}-UB" if r < 0.7 else f"{prod}-T1" if r < 0.9 else f"{prod}-T3"
    return f"{prod}-T1" if r < 0.55 else f"{prod}-T2" if r < 0.85 else f"{prod}-UB"


def pick_other(options, current):
    return str(rng.choice([o for o in options if o != current]))


def run_pilot(cid, nm, tpl, s, seats):
    """Pilot: free or paid, 2-12 months, a small pilot group on Tier 2. Free pilot = no consideration, no revenue;
    paid pilot = recognized ratably over the pilot. Returns (conversion month, creditable fee, pilot contract)."""
    prod = tpl["product_id"]
    d = int(rng.choice([2, 3, 6, 12], p=[0.2, 0.35, 0.3, 0.15]))
    pseats = max(2, round(seats * rng.uniform(0.2, 0.5)))
    paid = rng.random() < 0.5
    lst = r2(plan_monthly(f"{prod}-T2", pseats, 1.0) * d)
    fee = float(max(2_500, round(lst * rng.uniform(0.3, 0.6), -2))) if paid else 0.0
    ptpl = {**tpl, "billing_frequency": "Upfront full term", "payment_terms": "Net 30"}
    spec = dict(element="Pilot Subscription", product_id=prod, qty=pseats, ssp=lst, billed=fee, pattern="ratable")
    if paid:
        spec["bill_vec"] = [fee] + [0.0] * (d - 1)
    otype = f"Pilot - {'paid' if paid else 'free'} ({d} months)"
    ctr = build_contract(cid, nm, ptpl, f"{prod}-T2", s, d, otype, 1, [spec], seats=pseats,
                         freq="Upfront full term", terms="Net 30")
    ARR_MOVES.append(dict(customer_id=cid, customer_name=nm, month=ym(mdate(s)), contract_id=ctr, movement="Pilot started",
                          plan_id=f"{prod}-T2", arr_change=0.0, arr_after=0.0))
    creditable = fee if (paid and rng.random() < 0.5) else 0.0
    return s + d, creditable, ctr


def lifecycle(cid, nm, tpl, s, seats, plan=None, order_type="New - Direct", seq=1, credit=0.0, parent=None):
    """New -> mid-term expansions (separate co-termed orders) and amendments (upgrade + billing/payment-term
    changes, billing change, payment-terms change, blend & extend) -> renewal or churn."""
    prod = tpl["product_id"]
    plan = plan or initial_plan(prod, seats)
    n, mult, first = tpl["term_months"], 1.0, True
    prev_arr, ofreq = 0.0, tpl["billing_frequency"]
    simple = lambda f: "Annual in advance" if ("go-live" in f or "ramped" in f) else f
    while s <= LAST:
        s_abs[0] = s
        specs = sub_specs(tpl, plan, n, seats, mult, first, kits_for=seats if first else 0, freq=ofreq)
        arr = arr_of(specs, n)
        if first and credit and not ofreq.startswith("Monthly") and "go-live" not in ofreq:
            first_bill = sum(x.get("bill_vec", [x["billed"]])[0] for x in specs if x["element"] in ("Subscription", "Implementation"))
            cr = r2(min(credit, 0.5 * first_bill))
            if cr > 0:
                specs.insert(0, dict(element="Pilot Credit", product_id=prod, qty=1, ssp=0.0, billed=-cr, pattern="ratable"))
        ctr = build_contract(cid, nm, tpl, plan, s, n, order_type, seq, specs, parent=parent, arr=arr - prev_arr,
                             seats=seats, freq=ofreq)
        finish_usage(ctr, cid, nm, s)
        ARR_MOVES.append(dict(customer_id=cid, customer_name=nm, month=ym(mdate(s)), contract_id=ctr, movement=order_type,
                              plan_id=plan, arr_change=r2(arr - prev_arr), arr_after=r2(arr)))
        base_ctr, seq, parent, first, cur_arr = ctr, seq + 1, ctr, False, arr
        st = STATE[ctr]
        for m in range(s + 2, N_MONTHS):
            if m > st["s"] + st["n"] - 2:
                break
            r = rng.random()
            tier = PLAN[st["plan"]]["tier"]
            rem = st["s"] + st["n"] - m
            if tier in ("Tier 1", "Tier 2") and r < 0.025:                  # expansion: separate co-termed order
                add = max(1, round(st["seats"] * rng.uniform(0.1, 0.4)))
                s_abs[0] = m
                xf = simple(st["freq"]) if rng.random() < 0.7 else pick_other(
                    ["Monthly in advance", "Quarterly in advance", "Annual in advance"], simple(st["freq"]))
                xt = st["terms"] if rng.random() < 0.8 else pick_other(PAY_TERMS, st["terms"])
                sp = sub_specs({**tpl, "implementation": "None"}, st["plan"], rem, add, mult, False, freq=xf)
                sp = [x for x in sp if x["element"] != "Hardware"] + hw_specs(tpl, add, at_list=True)
                a = arr_of(sp, rem)
                c2 = build_contract(cid, nm, tpl, st["plan"], m, rem, "Expansion - add seats (co-termed)", seq, sp,
                                    parent=base_ctr, arr=a, seats=add, freq=xf, terms=xt)
                ARR_MOVES.append(dict(customer_id=cid, customer_name=nm, month=ym(mdate(m)), contract_id=c2,
                                      movement="Expansion", plan_id=st["plan"], arr_change=r2(a), arr_after=r2(cur_arr + a)))
                st["seats"] += add
                st["has_exp"] = True
                cur_arr += a
                seq += 1
            elif rem >= 6 and st["n"] >= 24 and r < 0.045 and tier in ("Tier 1", "Tier 2", "Tier 3"):   # amendment
                kind_r = rng.random()
                before = plan_monthly(st["plan"], st["seats"], 1.0) if tier != "Usage" else 0
                big = st["seats"] >= T3_MIN
                new_plan = (f"{prod}-T3" if big and rng.random() < 0.4 else f"{prod}-T2") if tier == "Tier 1" else \
                    (f"{prod}-T3" if tier == "Tier 2" and big else None)
                if new_plan and kind_r < 0.5:
                    nf = pick_other(["Quarterly in advance", "Annual in advance", "Monthly in advance"], st["freq"]) if rng.random() < 0.6 else None
                    nt = pick_other(PAY_TERMS, st["terms"]) if rng.random() < 0.6 else None
                    label = f"Upgrade {tier} to {PLAN[new_plan]['tier']}" + (" + billing change" if nf else "") + \
                            (" + payment terms change" if nt else "")
                    amend(base_ctr, m, label, new_plan=new_plan, new_freq=nf, new_terms=nt)
                    a = (plan_monthly(new_plan, st["seats"], 1.0) - before) * 12 * (1 - tpl["subscription_discount_pct"])
                    ARR_MOVES.append(dict(customer_id=cid, customer_name=nm, month=ym(mdate(m)), contract_id=base_ctr,
                                          movement="Upgrade (amendment)", plan_id=new_plan, arr_change=r2(a), arr_after=r2(cur_arr + a)))
                    cur_arr += a
                elif kind_r < 0.7:
                    amend(base_ctr, m, "Billing frequency change", new_freq=pick_other(
                        ["Monthly in advance", "Quarterly in advance", "Annual in advance"], st["freq"]))
                elif kind_r < 0.85:
                    amend(base_ctr, m, "Payment terms change", new_terms=pick_other(PAY_TERMS, st["terms"]))
                elif not st["has_exp"]:
                    ext = int(rng.choice([12, 24]))
                    amend(base_ctr, m, f"Blend and extend (+{ext} months, 5% uplift)", extend=ext)
        s = st["s"] + st["n"]
        plan, seats = st["plan"], st["seats"]
        if s > LAST:
            break
        if rng.random() < 0.09:
            ARR_MOVES.append(dict(customer_id=cid, customer_name=nm, month=ym(mdate(s)), contract_id=base_ctr,
                                  movement="Churn", plan_id=plan, arr_change=r2(-cur_arr), arr_after=0.0))
            CHURNED.append(dict(customer_id=cid, customer_name=nm, contract_id=base_ctr, churn_month=s, arr=cur_arr,
                                terms=st["terms"], product_id=prod))
            break
        r = rng.random()
        tier = PLAN[plan]["tier"]
        up = (f"{prod}-T3" if seats >= T3_MIN and rng.random() < 0.3 else f"{prod}-T2") if tier == "Tier 1" else \
            (f"{prod}-T3" if tier == "Tier 2" and seats >= T3_MIN else None)
        if up and r < 0.15:
            plan = up
            order_type = "Renewal - Upgrade"
        elif tier in ("Tier 2", "Tier 3") and r < 0.20:
            plan = f"{prod}-T{TIER_RANK[tier] - 1}"
            order_type = "Renewal - Downgrade"
        elif tier == "Usage" and r < 0.15:
            plan = f"{prod}-T3"
            order_type = "Renewal - Upgrade"
        elif r < 0.32:
            seats = max(2, round(seats * rng.uniform(0.6, 0.9)))
            order_type = "Renewal - Contraction"
        else:
            seats = max(2, round(seats * rng.uniform(1.0, 1.2)))
            order_type = "Renewal"
        mult *= 1.05
        prev_arr = cur_arr
        n = 12 if rng.random() < 0.4 else tpl["term_months"]
        ofreq = simple(st["freq"])
    return plan


# assign commercial templates: every template used at least once, then random by product
by_prod = {p: [t for t in TEMPLATES if t["product_id"] == p] for p in ("P1", "P2", "P3")}
hw_only = [t for t in TEMPLATES if t["product_id"] in ("P4", "P5")]
assign = [None] * len(cust_list)
need = list(TEMPLATES[1:])
forced_direct = set()
for k, (nm, seg) in enumerate(cust_list):
    prod = SEG_PRODUCT[seg]
    want = next((t for t in need if t["product_id"] == prod or (t in hw_only and prod in ("P1", "P2"))), None)
    if want is not None:
        assign[k] = want
        need.remove(want)
        forced_direct.add(k)
    elif prod in ("P1", "P2") and rng.random() < 0.05:
        assign[k] = hw_only[int(rng.integers(len(hw_only)))]
    else:
        assign[k] = by_prod[prod][int(rng.integers(len(by_prod[prod])))]
assert not need

for k, ((nm, seg), tpl) in enumerate(zip(cust_list, assign)):
    cid = f"C{k + 1:04d}"
    s = int(rng.choice(LAST, p=weights))
    if tpl in hw_only:
        qty, seq = int(rng.integers(15, 80) * REV_SCALE * 1.2), 1
        CUSTOMERS.append(dict(customer_id=cid, customer_name=nm, segment=seg, primary_product=tpl["product_name"],
                              acquisition_channel="Direct (hardware)", initial_plan="Hardware only",
                              payment_terms=tpl["payment_terms"], first_contract_start=mdate(s)))
        while s <= LAST:
            kind = tpl["_hw_kind"]
            sp = []
            if kind in ("kits", "kits_mics", "kits_support"):
                sp.append(dict(element="Hardware", product_id="P4", qty=qty, ssp=qty * 1_200.0, billed=qty * 1_200.0, pattern="ship"))
            if kind == "kits_mics":
                mm = max(1, round(qty * 0.6))
                sp.append(dict(element="Hardware", product_id="P5", qty=mm, ssp=mm * 300.0, billed=mm * 300.0, pattern="ship"))
            if kind == "kits_support":
                sp.append(dict(element="Hardware Support", product_id="P4", qty=qty, ssp=r2(qty * 120.0), billed=r2(qty * 120.0), pattern="ratable"))
            if kind == "mics_prepaid":
                sp.append(dict(element="Hardware", product_id="P5", qty=qty, ssp=qty * 300.0, billed=qty * 300.0, pattern="ship"))
            build_contract(cid, nm, tpl, None, s, max(tpl["term_months"], 1) if kind == "kits_support" else 1,
                           "New" if seq == 1 else "Repeat hardware order", seq, sp,
                           start_date=mdate(s) + timedelta(days=int(rng.integers(2, 20))))
            s, seq = s + 12, seq + 1
            if rng.random() > 0.35:
                break
        continue
    seats = max(2, round(float(rng.lognormal(np.log(SEAT_MEDIAN[tpl["product_id"]]), 0.8))))
    CUSTOMERS.append(dict(customer_id=cid, customer_name=nm, segment=seg, primary_product=tpl["product_name"],
                          acquisition_channel="", initial_plan="", payment_terms=tpl["payment_terms"], first_contract_start=mdate(s)))
    prod = tpl["product_id"]
    if k in forced_direct or rng.random() < 0.4:
        # direct: signs straight onto Enterprise Unlimited (larger orgs) or a usage plan, no pilot
        seats = max(seats, int(rng.integers(15, 60))) if rng.random() < 0.6 else seats
        plan = f"{prod}-T3" if seats >= T3_MIN and rng.random() < 0.6 else f"{prod}-UB"
        CUSTOMERS[-1]["acquisition_channel"] = "Direct"
        lifecycle(cid, nm, tpl, s, seats, plan=plan, order_type="New - Direct")
    else:
        conv_m, credit, pctr = run_pilot(cid, nm, tpl, s, seats)
        if conv_m > LAST:
            CUSTOMERS[-1]["acquisition_channel"] = "Pilot - in progress at year-end"
        elif rng.random() < 0.63:
            plan = (f"{prod}-T3" if seats >= BIG and rng.random() < 0.3 else
                    f"{prod}-T2" if rng.random() < 0.55 else f"{prod}-T1")
            CUSTOMERS[-1]["acquisition_channel"] = "Pilot - converted"
            lifecycle(cid, nm, tpl, conv_m, seats, plan=plan, order_type="New - Pilot conversion", seq=2,
                      credit=credit, parent=pctr)
        else:
            CUSTOMERS[-1]["acquisition_channel"] = "Pilot - not converted"
            ARR_MOVES.append(dict(customer_id=cid, customer_name=nm, month=ym(mdate(conv_m)), contract_id=pctr,
                                  movement="Pilot not converted", plan_id=f"{prod}-T2", arr_change=0.0, arr_after=0.0))
    CUSTOMERS[-1]["initial_plan"] = next(c["plan_name"] for c in CONTRACTS if c["customer_id"] == cid)

# dedicated customer for O28 (annual invoice credited straight to revenue)
CUSTOMERS.append(dict(customer_id="C0500", customer_name="Granite Legal Group", segment="Legal (Legal Transcription)",
                      primary_product="Curiosity Legal Transcribe", acquisition_channel="Direct", initial_plan=PLAN["P2-T2"]["plan_name"],
                      payment_terms="Net 30", first_contract_start=mdate(15 + SH)))
s_abs[0] = 15 + SH
_sp = sub_specs(TEMPLATES[0], "P2-T2", 12, 160, 1.0, True)
O28_CTR = build_contract("C0500", "Granite Legal Group", TEMPLATES[0], "P2-T2", 15 + SH, 12, "New", 1, _sp,
                         arr=arr_of(_sp, 12), seats=160)
ARR_MOVES.append(dict(customer_id="C0500", customer_name="Granite Legal Group", month=shp("2025-04"), contract_id=O28_CTR,
                      movement="New", plan_id="P2-T2", arr_change=r2(arr_of(_sp, 12)), arr_after=r2(arr_of(_sp, 12))))
CUST_BY_ID = {c["customer_id"]: c["customer_name"] for c in CUSTOMERS}
CUST_SEG = {c["customer_id"]: c["segment"] for c in CUSTOMERS}

# O37: hardware prepaid order billed just before the close, ships after it - revenue recognized early in GL
_o37_cust = next(c for c in CUSTOMERS if c["segment"].startswith("Healthcare") and c["initial_plan"] != "Hardware only")
O37_CTR = build_contract(_o37_cust["customer_id"], _o37_cust["customer_name"], TPL["T50"], None, LAST, 1,
                         "Hardware add-on order", 90,
                         [dict(element="Hardware", product_id="P5", qty=60, ssp=18_000.0, billed=18_000.0, pattern="ship")],
                         start_date=sd(2025, 12, 20), ship_date=sd(2026, 1, 8))

# ----------------------------------------------------------------------------- customer tax & EHR profile (edge cases)
TAX_RATE_STATE = {"CA": 0.0875, "WA": 0.101}
for c in CUSTOMERS:
    c["ship_to_state"] = str(erng.choice(["CA", "WA", "OR", "NV", "AZ", "TX"], p=[0.55, 0.15, 0.08, 0.07, 0.07, 0.08]))
    hc = c["segment"].startswith("Healthcare")
    c["tax_exempt"] = bool(hc and erng.random() < 0.45)                      # nonprofit hospitals / clinics
    c["exemption_certificate_on_file"] = c["tax_exempt"]
    c["exemption_certificate_expiry"] = date(2027, 12, 31) if c["tax_exempt"] else None
    c["ehr_system"] = (str(erng.choice(["Meridian EHR", "Summit Health Records", "Other EHR"], p=[0.45, 0.2, 0.35]))
                       if hc else "n/a")
# O61: exempt per CRM, but no certificate on file - tax not charged on hardware sales
_hw_custs = {x["customer_id"] for x in SHIP_PLAN if x["ship_date"] <= END}
_o61 = next(c for c in CUSTOMERS if c["tax_exempt"] and c["ship_to_state"] == "CA" and c["customer_id"] in _hw_custs)
_o61.update(exemption_certificate_on_file=False, exemption_certificate_expiry=None)
CUST = {c["customer_id"]: c for c in CUSTOMERS}

# ----------------------------------------------------------------------------- hardware & inventory
SKUS = {"HW-KIT": ("Edge Recorder Kit", 540.00, 1_200.00), "HW-MIC": ("Mic Array Add-on", 120.00, 300.00)}
on_hand = {"HW-KIT": 0, "HW-MIC": 0}
INV_MOVES, HW_SALES = [], []
HW_VENDOR = "Shenzhen Audio Device Manufacturing"

def inv_purchase(d, sku, qty, post_gl=True, bill=True):
    name, cost, _ = SKUS[sku]
    on_hand[sku] += qty
    INV_MOVES.append(dict(date=d, sku=sku, description=name, movement_type="RECEIPT", quantity=qty,
                          unit_cost=cost, extended_cost=r2(qty * cost), reference=f"PO-{d:%y%m}-{sku[-3:]}"))
    if bill:
        ap_bill(HW_VENDOR, d, r2(qty * cost), "1300", f"{qty} x {name}", terms=45, post_gl=post_gl)


# ----------------------------------------------------------------------------- AP
BILLS = []
_pay = [0]

def ap_bill(vendor, bill_date, amount, account, desc, service_period="", inv_no=None, terms=30,
            gl_date=None, post_gl=True, pay=True, pay_date=None, dup_payment=False, created_by="m.chen", dept=None):
    bill_id = f"BILL-{len(BILLS) + 1:05d}"
    inv_no = inv_no or f"{''.join(ch for ch in vendor.upper() if ch.isalpha())[:4]}-{int(rng.integers(100000, 999999))}"
    gl_date = gl_date or bill_date
    due = bill_date + timedelta(days=terms)
    if pay and pay_date is None:
        pay_date = due + timedelta(days=int(rng.integers(-4, 3)))
    paid = pay and pay_date <= END
    approver = "a.garcia" if amount >= 50_000 else "s.kim"
    if post_gl and gl_date <= END:
        post(gl_date, "AP", [(account, amount, vendor, dept), ("2000", -amount, vendor)],
             f"{vendor} inv {inv_no} - {desc}", ref=bill_id, created_by=created_by, approved_by=approver)
    pay_id = ""
    if paid:
        _pay[0] += 1
        pay_id = f"PAY-{_pay[0]:05d}"
        post(pay_date, "AP Payment", [("2000", amount, vendor), ("1000", -amount, vendor)],
             f"Payment to {vendor} inv {inv_no}", ref=pay_id, created_by="m.chen", approved_by="a.garcia",
             bank={"desc": f"ACH DEBIT {vendor.upper()} {pay_id}"})
        if dup_payment:
            post(pay_date, "AP Payment", [("2000", amount, vendor), ("1000", -amount, vendor)],
                 f"Payment to {vendor} inv {inv_no}", ref=pay_id, created_by="m.chen", approved_by="a.garcia",
                 bank=False)
    BILLS.append(dict(bill_id=bill_id, vendor=vendor, vendor_invoice_no=inv_no, bill_date=bill_date,
                      gl_posting_date=gl_date, due_date=due, amount=amount, gl_account=account,
                      description=desc, service_period=service_period,
                      paid_date=pay_date if paid else None, payment_id=pay_id, po_number=""))
    return BILLS[-1]


# ----------------------------------------------------------------------------- AR posting
# invoices = billing schedule events on or before year-end, grouped by contract and date
bdf = pd.DataFrame(BILLING)
bdf = bdf[bdf.invoice_date <= END]
INVOICES, INV_LINES = [], []
for (ctr, d), g in bdf.groupby(["contract_id", "invoice_date"], sort=False):
    g0 = g.iloc[0]
    ss = [x for x in g.service_start if x is not None and not pd.isna(x)]
    se = [x for x in g.service_end if x is not None and not pd.isna(x)]
    lines_ = g.to_dict("records")
    cu_ = CUST[g0.customer_id]
    hw_amt = sum(l["amount"] for l in lines_ if l["element"] == "Hardware")
    if hw_amt > 0 and cu_["ship_to_state"] in TAX_RATE_STATE and not cu_["tax_exempt"]:
        lines_.append(dict(element="Sales Tax", product_id="P4", amount=r2(hw_amt * TAX_RATE_STATE[cu_["ship_to_state"]]),
                           service_start=None, service_end=None))
    INVOICES.append(dict(customer_id=g0.customer_id, customer_name=g0.customer_name,
                         doc_type="HARDWARE" if set(g.element) == {"Hardware"} else "CONTRACT", invoice_date=d,
                         amount=r2(sum(l["amount"] for l in lines_)), contract_id=ctr, service_start=min(ss) if ss else None,
                         service_end=max(se) if se else None, _terms=g0.terms, _lines=lines_))
# O49: churned customers that were auto-billed for a renewal they never signed (AR + deferred revenue overstated)
O49_INV = []
for ch in sorted([c for c in CHURNED if 14 + SH <= c["churn_month"] <= 22 + SH], key=lambda x: -x["arr"])[:3]:
    amt = r2(ch["arr"])
    INVOICES.append(dict(customer_id=ch["customer_id"], customer_name=ch["customer_name"], doc_type="CONTRACT",
                         invoice_date=mdate(ch["churn_month"]), amount=amt, contract_id=ch["contract_id"],
                         service_start=mdate(ch["churn_month"]), service_end=mend(ch["churn_month"] + 11),
                         _terms=ch["terms"], _o49=True,
                         _lines=[dict(element="Subscription", product_id=ch["product_id"], amount=amt,
                                      service_start=mdate(ch["churn_month"]), service_end=mend(ch["churn_month"] + 11))]))
    O49_INV.append(INVOICES[-1])

# usage: unbilled at month end, invoiced on the 5th of next month
UNBILLED = []
o7_cust = None
o7_pick = max((u for u in USAGE if u["midx"] == 20 + SH), key=lambda x: x["amount"])["contract_id"]
CTR_TERMS = {c["contract_id"]: c["payment_terms"] for c in CONTRACTS}
for u in sorted(USAGE, key=lambda x: (x["midx"], x["customer_id"])):
    bill_d = mdate(u["midx"] + 1) + timedelta(days=4)
    rec = dict(customer_id=u["customer_id"], customer_name=u["customer_name"], contract_id=u["contract_id"],
               product_id=u["product_id"], usage_month=ym(mdate(u["midx"])), usage_amount=u["amount"],
               billed_date=bill_d, billed_invoice_id="")
    if u["midx"] == 20 + SH and o7_cust is None and u["contract_id"] == o7_pick:   # Sep-2025: never billed (O7)
        o7_cust = u["customer_id"]
        rec["billed_date"] = None
        key("O7", "Unbilled Receivables", "1200", "2026-07", "Stale unbilled",
            f"Jul-2026 usage for {u['customer_name']} was accrued to unbilled but never invoiced; still sitting in "
            "unbilled at period-end (>90 days). Bill it or write it off.", u["amount"], "unbilled_schedule.csv")
    elif bill_d <= END:
        INVOICES.append(dict(customer_id=u["customer_id"], customer_name=u["customer_name"], doc_type="USAGE",
                             invoice_date=bill_d, amount=u["amount"], contract_id=u["contract_id"],
                             service_start=mdate(u["midx"]), service_end=mend(u["midx"]), _unbilled=rec,
                             _terms=CTR_TERMS[u["contract_id"]],
                             _lines=[dict(element="Usage", product_id=u["product_id"], amount=u["amount"],
                                          service_start=mdate(u["midx"]), service_end=mend(u["midx"]))]))
    UNBILLED.append(rec)

INVOICES.sort(key=lambda x: (x["invoice_date"], x["customer_id"], x["doc_type"]))
for n, inv in enumerate(INVOICES, 1):
    inv["invoice_id"] = f"INV-{n:05d}"
    inv["payment_terms"] = inv["_terms"]
    inv["due_date"] = inv["invoice_date"] + timedelta(days=TERMS_DAYS[inv["_terms"]])
    if "_unbilled" in inv:
        inv["_unbilled"]["billed_invoice_id"] = inv["invoice_id"]
    for k, l in enumerate(inv["_lines"], 1):
        INV_LINES.append(dict(invoice_id=inv["invoice_id"], line_no=k, contract_id=inv["contract_id"],
                              customer_id=inv["customer_id"], element=l["element"], product_id=l["product_id"],
                              revenue_account=REV_ACCT[l["element"]], amount=l["amount"],
                              service_start=l.get("service_start"), service_end=l.get("service_end")))
for rec in UNBILLED:
    if rec["billed_date"] and rec["billed_date"] > END:
        rec["billed_invoice_id"] = "Billed after the Oct-2026 close"

o28 = next(i for i in INVOICES if i["contract_id"] == O28_CTR)
for inv in INVOICES:
    c = inv["customer_name"]
    if inv["doc_type"] == "USAGE":
        post(inv["invoice_date"], "Billing", [("1100", inv["amount"], c), ("1200", -inv["amount"], c, None, inv["_lines"][0]["product_id"])],
             f"Usage invoice {inv['invoice_id']} for {inv['service_start']:%b-%y}", ref=inv["invoice_id"],
             created_by="billing.integration")
        continue
    cr = [(("2350" if l["element"] == "Sales Tax" else REV_ACCT[l["element"]] if inv is o28 else "2200"),
           -l["amount"], c, None, l["product_id"]) for l in inv["_lines"]]
    post(inv["invoice_date"], "Billing", [("1100", inv["amount"], c)] + cr,
         f"Invoice {inv['invoice_id']} {inv['contract_id']} ({', '.join(sorted({l['element'] for l in inv['_lines']}))})",
         ref=inv["invoice_id"], created_by="billing.integration")
key("O28", "Deferred Revenue / Revenue", "4000 / 2200", "2026-02", "Revenue recognized upfront",
    f"Granite Legal Group annual subscription invoice {o28['invoice_id']} (${o28['amount']:,.0f}, 12-month term, "
    f"contract {O28_CTR}) was credited straight to Subscription Revenue instead of Deferred Revenue. Monthly rev rec "
    "still released deferred revenue per the schedule, so Deferred Revenue for this contract goes negative and "
    "Feb-2026 revenue spikes.", o28["amount"],
    "ar_invoice_lines.csv vs revenue_schedule.csv; flux on 4000 in Feb-2026; deferred revenue by contract")

# ---- hardware: monthly purchasing sized to shipments, then ship (COGS relief at shipment)
SHIPMENTS = []
plan = sorted(SHIP_PLAN, key=lambda x: x["ship_date"])
for i in range(N_MONTHS):
    month_ship = [x for x in plan if midx(x["ship_date"]) == i]
    next_ship = [x for x in plan if midx(x["ship_date"]) == i + 1]
    for sku in ("HW-KIT", "HW-MIC"):
        need = sum(x["quantity"] for x in month_ship if x["sku"] == sku) + 50 + 0.8 * sum(
            x["quantity"] for x in next_ship if x["sku"] == sku) - on_hand[sku]
        if need > 0:
            inv_purchase(mdate(i) + timedelta(days=1), sku, int(np.ceil(need / 50.0) * 50))
    for x in month_ship:
        if x["ship_date"] > END:
            continue
        name, cost, _ = SKUS[x["sku"]]
        on_hand[x["sku"]] -= x["quantity"]
        assert on_hand[x["sku"]] >= 0
        sid = f"SHP-{len(SHIPMENTS) + 1:05d}"
        SHIPMENTS.append(dict(shipment_id=sid, contract_id=x["contract_id"], customer_id=x["customer_id"],
                              customer_name=x["customer_name"], product_id=x["product_id"], sku=x["sku"],
                              quantity=x["quantity"], ship_date=x["ship_date"], carrier="Summit Shipping & Logistics"))
        INV_MOVES.append(dict(date=x["ship_date"], sku=x["sku"], description=name, movement_type="SHIPMENT",
                              quantity=-x["quantity"], unit_cost=cost, extended_cost=r2(-x["quantity"] * cost), reference=sid))
        amt = r2(x["quantity"] * cost)
        post(x["ship_date"], "Inventory", [("5050", amt, x["customer_name"], None, x["product_id"]),
                                           ("1300", -amt, x["customer_name"], None, x["product_id"])],
             f"COGS relief {sid} {x['quantity']} x {name} ({x['contract_id']})", ref=sid, created_by="system")
# shipments scheduled after year-end (for cutoff testing)
for x in plan:
    if x["ship_date"] > END:
        SHIPMENTS.append(dict(shipment_id="Scheduled", contract_id=x["contract_id"], customer_id=x["customer_id"],
                              customer_name=x["customer_name"], product_id=x["product_id"], sku=x["sku"],
                              quantity=x["quantity"], ship_date=x["ship_date"], carrier="Summit Shipping & Logistics"))

# ---- monthly revenue recognition from the revenue schedule (deferred revenue -> revenue)
rs = pd.DataFrame(REVSCHED)
gl_rs = rs.copy()
# O36: ratable (not distinct) implementation fee recognized 100% in month 1 in the GL
_impl = pd.DataFrame(CLINES)
_impl = _impl[(_impl.element == "Implementation") & _impl.recognition_method.str.contains("not distinct")]
_impl = _impl[_impl.recognition_start.map(lambda d: (d.year, d.month) in [(x.year, x.month) for x in (sd(2025, 5), sd(2025, 6), sd(2025, 7))])].sort_values("allocated_transaction_price")
o36 = _impl.iloc[-1]
m36 = (gl_rs.contract_id == o36.contract_id) & (gl_rs.line_no == o36.line_no)
first_p = gl_rs[m36].period.min()
gl_rs.loc[m36, "amount"] = np.where(gl_rs.loc[m36, "period"] == first_p, o36.allocated_transaction_price, 0.0)
sched_through = rs[m36 & (rs.period <= CUR)].amount.sum()
key("O36", "Deferred Revenue / Implementation Revenue", "2200 / 4030", first_p, "Rev rec - wrong pattern",
    f"Implementation fee on {o36.contract_id} ({o36.customer_name}) is not distinct (template says ratable over the "
    f"{o36.recognition_start:%b-%Y}-{o36.recognition_end:%b-%Y} term) but the GL recognized the full "
    f"${o36.allocated_transaction_price:,.2f} in {first_p}. Implementation revenue overstated / deferred revenue "
    f"understated by ${o36.allocated_transaction_price - sched_through:,.2f} at 10/31/2026.",
    o36.allocated_transaction_price - sched_through, "contract_lines.csv (recognition_method) vs revenue_schedule.csv vs GL 4030")
# O37: hardware recognized on billing (Dec) though shipped Jan-2026
m37 = (gl_rs.contract_id == O37_CTR) & (gl_rs.element == "Hardware")
gl_rs.loc[m37, "period"] = CUR
o37_amt = rs[(rs.contract_id == O37_CTR) & (rs.element == "Hardware")].amount.sum()
key("O37", "Revenue - Hardware / Deferred Revenue", "4020 / 2200", "2026-10", "Cutoff - revenue before shipment",
    f"Prepaid hardware order {O37_CTR} for {_o37_cust['customer_name']} was invoiced 10/20/2026 and recognized as "
    f"Oct-2026 hardware revenue (${o37_amt:,.2f}), but per hardware_shipments.csv it ships 11/8/2026. Control "
    "transfers on shipment, so revenue belongs in Nov-2026; no COGS was recorded either.", o37_amt,
    "hardware_shipments.csv (ship_date 2026) vs GL 4020; contract_lines.csv")

for i in range(N_MONTHS):
    p = ym(mdate(i))
    m = gl_rs[gl_rs.period == p]
    if len(m):
        dr = m.groupby(["customer_name", "product_id"]).amount.sum()
        cr = m.groupby(["customer_name", "revenue_account", "product_id"]).amount.sum()
        ents = [("2200", v, c, None, pid) for (c, pid), v in dr.items()] + \
               [(a, -v, c, None, pid) for (c, a, pid), v in cr.items()]
        post(mend(i), "RevRec", ents, f"Revenue recognition per contract schedule {p}", ref=f"RR-{p}",
             created_by="s.kim", approved_by="a.garcia")
    us = [u for u in USAGE if u["midx"] == i]
    if us:
        ents = [("1200", u["amount"], u["customer_name"], None, u["product_id"]) for u in us] + \
               [("4010", -u["amount"], u["customer_name"], None, u["product_id"]) for u in us]
        post(mend(i), "RevRec", ents, f"Usage revenue accrual {p}", ref=f"UR-{p}", created_by="s.kim", approved_by="a.garcia")
    # contract assets: contracts where cumulative revenue (per schedule) exceeds cumulative billing
    billed = bdf[bdf.invoice_date <= mend(i)].groupby("contract_id").amount.sum()
    recog = rs[rs.period <= p].groupby("contract_id").amount.sum()
    net = recog.subtract(billed, fill_value=0)
    ca = net[net > 0.005]
    if len(ca):
        cmap = {c["contract_id"]: c["customer_name"] for c in CONTRACTS}
        ents = [("1250", v, cmap[c]) for c, v in ca.items()] + [("2200", -v, cmap[c]) for c, v in ca.items()]
        post(mend(i), "RevRec", ents, f"Reclass contract assets (revenue in excess of billings) {p}", ref=f"CA-{p}",
             created_by="s.kim", approved_by="a.garcia")
        if i < LAST:
            post(mdate(i + 1), "RevRec", [(a, -v, c) for a, v, c in ents], f"Reverse contract asset reclass {p}",
                 ref=f"CA-{p}-REV", created_by="system")

# O8 duplicate usage accrual (month before the close)
u8 = max([u for u in USAGE if u["midx"] == 22 + SH], key=lambda x: x["amount"])
post(mend(22 + SH), "RevRec", [("1200", u8["amount"], u8["customer_name"], None, u8["product_id"]),
                          ("4010", -u8["amount"], u8["customer_name"], None, u8["product_id"])],
     f"Usage revenue accrual {shp('2025-11')} (re-run)", ref=f"UR-{shp('2025-11')}", created_by="s.kim", approved_by="a.garcia")
key("O8", "Unbilled Receivables / Usage Revenue", "1200 / 4010", "2026-09", "Duplicate entry",
    f"Sep-2026 usage accrual for {u8['customer_name']} posted twice (re-run of usage JE). Unbilled GL exceeds "
    "unbilled schedule and usage revenue is overstated.", u8["amount"],
    "journal_entries.csv (reference UR-2026-09 appears twice) vs unbilled_schedule.csv")

# ---- collections
RECEIPTS = []
_rc = [0]

def receipt(d, inv, amount, lag=None, account="1100"):
    _rc[0] += 1
    rid = f"RCPT-{_rc[0]:05d}"
    RECEIPTS.append(dict(receipt_id=rid, receipt_date=d, customer_id=inv["customer_id"], customer_name=inv["customer_name"],
                         invoice_id=inv["invoice_id"], amount=amount, payment_method="ACH"))
    post(d, "CashReceipts", [("1000", amount, inv["customer_name"]), (account, -amount, inv["customer_name"])],
         f"Customer payment {inv['customer_name']} {inv['invoice_id']}", ref=rid, created_by="r.patel",
         approved_by="auto", bank={"desc": f"ACH CREDIT {inv['customer_name'].upper()} {rid}", "lag": lag})

o5 = max([i for i in INVOICES if (i["invoice_date"].year, i["invoice_date"].month) == (sd(2025, 6).year, sd(2025, 6).month)], key=lambda x: x["amount"])
o6 = next(i for i in INVOICES if i["invoice_date"] >= sd(2025, 8, 1) and i["doc_type"] == "CONTRACT" and 5_000 < i["amount"] < 80_000)
o3_done = False
# O47: collection problems - customers that stopped paying mid-2025 (aged > 120 days at year-end)
_cands = [i for i in INVOICES if i["doc_type"] == "CONTRACT" and sd(2025, 3, 1) <= i["invoice_date"] <= sd(2025, 8, 1)
          and i["amount"] > 8_000 and not i.get("_o49") and i is not o5]
_bad_custs = []
for i in sorted(_cands, key=lambda x: -x["amount"]):
    if i["customer_id"] not in _bad_custs:
        _bad_custs.append(i["customer_id"])
    if len(_bad_custs) == 4:
        break
O47_INV = [i for i in INVOICES if i["customer_id"] in _bad_custs and sd(2025, 3, 1) <= i["invoice_date"] <= END
           and not i.get("_o49")]
O47_IDS = {id(i) for i in O47_INV}
# customer deposits: direct enterprise customers wire a deposit before the first invoice
DEPOSITS = []
_dep_custs = [c["customer_id"] for c in CUSTOMERS if c.get("acquisition_channel") == "Direct"]
_first_inv = {}
for i in INVOICES:
    if i["doc_type"] == "CONTRACT" and i["customer_id"] in _dep_custs and i["customer_id"] not in _first_inv \
            and i["amount"] >= 15_000 and i["invoice_date"] >= date(2024, 3, 1):
        _first_inv[i["customer_id"]] = i
_fi = list(_first_inv.values())
DEP_INV = {id(i): i for i in _fi[::max(1, len(_fi) // 12)][:12]}
for n_, i in enumerate(DEP_INV.values(), 1):
    did = f"DEP-{n_:03d}"
    rd = i["invoice_date"] - timedelta(days=int(erng.integers(10, 30)))
    post(rd, "CashReceipts", [("1010", i["amount"], i["customer_name"]), ("2250", -i["amount"], i["customer_name"])],
         f"Customer deposit received {i['customer_name']} {did}", ref=did, created_by="r.patel",
         bank={"desc": f"INCOMING WIRE {i['customer_name'].upper()} {did}"})
    DEPOSITS.append(dict(deposit_id=did, customer_id=i["customer_id"], customer_name=i["customer_name"], received_date=rd,
                         amount=i["amount"], applied_invoice_id=None, applied_date=i["invoice_date"], status="Applied",
                         swept_to_operating=i["invoice_date"]))
    i["_deposit"] = DEPOSITS[-1]
# slow payer (feeds the Bluegrass "recognized AND paid" rule, O66): pays 2025 invoices ~150 days late
CUST_BY_ID_FULL = {c["customer_id"]: c for c in CUSTOMERS}
_dep_c = {i["customer_id"] for i in DEP_INV.values()}
_sp = {}
_subcust = {r["customer_id"] for r in REVSCHED if r["element"] == "Subscription" and r["period"] >= shp("2025-04")}
for i in INVOICES:
    c_ = CUST_BY_ID_FULL[i["customer_id"]]
    if (i["doc_type"] == "CONTRACT" and sd(2025, 4, 1) <= i["invoice_date"] and c_.get("ehr_system") == "Meridian EHR"
            and c_.get("acquisition_channel") == "Direct" and i["customer_id"] not in _bad_custs + list(_dep_c)
            and i is not o5 and i is not o6 and i["customer_id"] in _subcust):
        n0, a0 = _sp.get(i["customer_id"], (0, 0.0))
        _sp[i["customer_id"]] = (n0 + 1, a0 + i["amount"])
SLOW_PAYER = max(_sp, key=_sp.get)       # most frequently billed (monthly / quarterly) -> unpaid revenue builds up
for inv in INVOICES:
    if inv.get("_o49"):
        continue
    if "_deposit" in inv:
        dp = inv["_deposit"]
        dp["applied_invoice_id"] = inv["invoice_id"]
        _rc[0] += 1
        rid = f"RCPT-{_rc[0]:05d}"
        RECEIPTS.append(dict(receipt_id=rid, receipt_date=inv["invoice_date"], customer_id=inv["customer_id"],
                             customer_name=inv["customer_name"], invoice_id=inv["invoice_id"], amount=inv["amount"],
                             payment_method="Applied from customer deposit " + dp["deposit_id"]))
        post(inv["invoice_date"], "CashReceipts", [("2250", inv["amount"], inv["customer_name"]),
                                                   ("1100", -inv["amount"], inv["customer_name"])],
             f"Apply deposit {dp['deposit_id']} to {inv['invoice_id']}", ref=rid, created_by="r.patel")
        post(inv["invoice_date"], "Bank", [("1000", inv["amount"], "First Harbor Bank"), ("1010", -inv["amount"], "First Harbor Bank")],
             f"Sweep deposit {dp['deposit_id']} to operating", ref=f"SWP-{dp['deposit_id']}", created_by="r.patel",
             bank={"desc": f"BOOK TRANSFER FROM DEPOSIT ACCT {dp['deposit_id']}", "lag": 0})
        continue
    pdays = int(np.clip(rng.normal(TERMS_DAYS[inv["payment_terms"]] + 2, 12), 5, 100))
    pd_ = inv["invoice_date"] + timedelta(days=pdays)
    if inv["customer_id"] == SLOW_PAYER and inv["invoice_date"] >= sd(2025, 4, 1):
        pd_ += timedelta(days=170)
    if inv is o5 or pd_ > END or id(inv) in O47_IDS:
        continue
    lag = None
    if not o3_done and sd(2025, 12, 15) <= pd_ <= END and 5_000 < inv["amount"] < 150_000:
        pd_, lag, o3_done = END, 2, True
        key("O3", "Cash", "1000", "2026-10", "Deposit in transit",
            f"Customer receipt from {inv['customer_name']} (${inv['amount']:,.2f}) recorded 10/31/2026 but cleared the bank "
            "on 11/2/2026. Legitimate reconciling item; confirm it clears in November.", inv["amount"],
            "journal_entries.csv vs bank_statement.csv (Nov-2026 lines)", legit=True)
    receipt(pd_, inv, inv["amount"], lag=lag)
    if inv is o6:
        receipt(pd_ + timedelta(days=12), inv, inv["amount"])
key("O5", "Accounts Receivable", "1100", "2026-04", "Aged receivable",
    f"{o5['customer_name']} invoice {o5['invoice_id']} dated {o5['invoice_date']} (${o5['amount']:,.2f}) is unpaid and "
    ">180 days past due at period-end with no allowance recorded.", o5["amount"], "ar_invoices.csv / ar_receipts.csv (aging)")
key("O6", "Accounts Receivable", "1100", ym(o6["invoice_date"]), "Customer credit balance",
    f"{o6['customer_name']} paid invoice {o6['invoice_id']} twice; customer has a credit balance in AR. Reclass to "
    "customer refund liability or refund.", o6["amount"], "ar_receipts.csv (same invoice_id twice)")

# O4 credit memo in billing system not posted to GL
cm_src = max([i for i in INVOICES if i["invoice_date"].year == END.year and i["doc_type"] == "CONTRACT"], key=lambda x: x["amount"])
CM_AMT = 15_000.00
INVOICES.append(dict(invoice_id="CM-00001", customer_id=cm_src["customer_id"], customer_name=cm_src["customer_name"],
                     doc_type="CREDIT_MEMO", invoice_date=sd(2025, 12, 18), due_date=sd(2025, 12, 18),
                     payment_terms=cm_src["payment_terms"], amount=-CM_AMT, contract_id=cm_src["contract_id"],
                     service_start=None, service_end=None))
INV_LINES.append(dict(invoice_id="CM-00001", line_no=1, contract_id=cm_src["contract_id"], customer_id=cm_src["customer_id"],
                      element="Service credit", product_id=cm_src["_lines"][0]["product_id"], revenue_account="",
                      amount=-CM_AMT, service_start=None, service_end=None))
key("O4", "Accounts Receivable", "1100", "2026-10", "Subledger item not in GL",
    f"Service credit memo CM-00001 (-${CM_AMT:,.0f}) for {cm_src['customer_name']} issued in billing system 10/18/2026 but "
    "never posted to the GL. AR GL is higher than AR subledger (and the credit's revenue impact is unrecorded).",
    CM_AMT, "ar_invoices.csv (doc_type CREDIT_MEMO) vs GL 1100")

# ----- AR / deposit edge cases
_aged_amt = r2(sum(i["amount"] for i in O47_INV if i["invoice_date"] <= sd(2025, 9, 1)))
key("O47", "Accounts Receivable", "1100", "2026-10", "Aged receivables > 120 days",
    f"{len(_bad_custs)} customers ({', '.join(CUST_BY_ID[c] for c in _bad_custs)}) stopped paying in 2026; "
    f"${_aged_amt:,.2f} of their invoices is more than 120 days past due at 10/31/2026 with no reserve. Escalate for "
    "collection and record an allowance (no 1150 allowance account exists yet).", _aged_amt,
    "ar_invoices.csv + ar_receipts.csv aging by customer")
_o49_amt = r2(sum(i["amount"] for i in O49_INV))
key("O49", "Accounts Receivable / Deferred Revenue", "1100 / 2200", "2026-10", "Overstated AR - billed after churn",
    f"Renewal invoices were auto-generated for {len(O49_INV)} customers who churned and never signed a renewal "
    f"({', '.join(i['customer_name'] for i in O49_INV)}). AR and deferred revenue are overstated by ${_o49_amt:,.2f}; "
    "invoices should be voided.", _o49_amt, "ar_invoices.csv vs arr_movements.csv (Churn) / contracts.csv end dates")

# O63: stale deposit - prospect wired a deposit, deal never closed, money still sitting in the deposit account
_o63c = next(c for c in CUSTOMERS if c.get("acquisition_channel") == "Pilot - in progress at year-end")
post(sd(2025, 8, 20), "CashReceipts", [("1010", 48_000.00, _o63c["customer_name"]), ("2250", -48_000.00, _o63c["customer_name"])],
     f"Customer deposit received {_o63c['customer_name']} DEP-901", ref="DEP-901", created_by="r.patel",
     bank={"desc": f"INCOMING WIRE {_o63c['customer_name'].upper()} DEP-901"})
DEPOSITS.append(dict(deposit_id="DEP-901", customer_id=_o63c["customer_id"], customer_name=_o63c["customer_name"],
                     received_date=sd(2025, 8, 20), amount=48_000.00, applied_invoice_id=None, applied_date=None,
                     status="Unapplied", swept_to_operating=None))
key("O63", "Customer Deposits / Cash - Deposit Account", "2250 / 1010", "2026-06", "Stale unapplied deposit",
    f"{_o63c['customer_name']} wired a $48,000 deposit on 6/20/2026 ahead of a deal that has not closed (pilot still "
    "running). It has sat unapplied >130 days in the deposit account; confirm with the customer and refund or apply.",
    48_000, "customer_deposits.csv (status Unapplied) / bank_statement_customer_deposits.csv")
# O64: a deposit applied to AR twice in the GL
_o64 = next(d for d in DEPOSITS if d["applied_date"] and d["applied_date"].year == END.year)
post(_o64["applied_date"] + timedelta(days=3), "CashReceipts", [("2250", _o64["amount"], _o64["customer_name"]),
                                                                 ("1100", -_o64["amount"], _o64["customer_name"])],
     f"Apply deposit {_o64['deposit_id']} to {_o64['applied_invoice_id']}", ref=f"{_o64['deposit_id']}-APP2", created_by="r.patel")
key("O64", "Customer Deposits / Accounts Receivable", "2250 / 1100", ym(_o64["applied_date"]), "Deposit applied twice",
    f"Deposit {_o64['deposit_id']} (${_o64['amount']:,.2f}, {_o64['customer_name']}) was applied to invoice "
    f"{_o64['applied_invoice_id']} twice in the GL. 2250 shows a debit balance for this customer and GL AR is understated "
    "vs the AR subledger.", _o64["amount"], "customer_deposits.csv vs GL 2250 by customer; GL 1100 vs AR subledger")

# O48: research grants funded to customers as AR credits (consideration payable to a customer)
RESEARCH_GRANTS = []
_rg_custs = [c for c in CUSTOMERS if c["segment"].startswith("Healthcare") and
             any(i["customer_id"] == c["customer_id"] and i["invoice_date"].year == END.year and i["doc_type"] == "CONTRACT"
                 for i in INVOICES)]
_rg_custs = sorted(_rg_custs, key=lambda c: ("Hospital" not in c["customer_name"], c["customer_id"]))[:3]
for n_, (c, d, amt, acct) in enumerate(zip(_rg_custs, [sd(2025, 6, 16), sd(2025, 9, 10), sd(2025, 11, 20)],
                                           [30_000.00, 45_000.00, 75_000.00], ["4090", "4090", "6200"]), 1):
    gid = f"RG-{n_:03d}"
    INVOICES.append(dict(invoice_id=gid, customer_id=c["customer_id"], customer_name=c["customer_name"], doc_type="CREDIT_MEMO",
                         invoice_date=d, due_date=d, payment_terms="n/a", amount=-amt, contract_id="", service_start=None,
                         service_end=None))
    INV_LINES.append(dict(invoice_id=gid, line_no=1, contract_id="", customer_id=c["customer_id"], element="Research Grant Credit",
                          product_id="P1", revenue_account="4090", amount=-amt, service_start=None, service_end=None))
    post(d, "Billing", [(acct, amt, c["customer_name"], "120" if acct == "6200" else None), ("1100", -amt, c["customer_name"])],
         f"Research collaboration grant {gid} credited to customer account", ref=gid, created_by="r.patel",
         approved_by="a.garcia")
    RESEARCH_GRANTS.append(dict(grant_id=gid, customer_id=c["customer_id"], customer_name=c["customer_name"], grant_date=d,
                                amount=amt, purpose="Clinical documentation accuracy research collaboration",
                                funding_method="Credit memo against customer AR", distinct_good_or_service_received="No",
                                required_accounting="Reduction of transaction price / revenue (ASC 606-10-32-25) - contra revenue 4090",
                                gl_account_booked=acct, approved_by="cfo.l.wong"))
_o48 = RESEARCH_GRANTS[-1]
key("O48", "Accounts Receivable / Revenue", "1100 / 4090 / 6200", "2026-09", "Research grant misclassified; negative AR",
    f"{_o48['grant_id']} ${_o48['amount']:,.0f} research grant to {_o48['customer_name']} was credited to AR but booked to "
    "R&D consulting expense (6200) instead of contra revenue 4090 (consideration payable to a customer, no distinct "
    "service). The credits exceed open invoices, leaving customers with negative AR balances - reclass to a customer "
    "liability or apply to future invoices.", _o48["amount"], "research_grants.csv; AR balances by customer < 0; GL 6200 vs 4090")

# ----- sales tax: quarterly returns per state (O62 under-reported), exemption without certificate (O61)
_inv_date = {i["invoice_id"]: i["invoice_date"] for i in INVOICES}
_inv_cust = {i["invoice_id"]: i["customer_id"] for i in INVOICES}
_tx = [(l, _inv_date[l["invoice_id"]], CUST[_inv_cust[l["invoice_id"]]]["ship_to_state"]) for l in INV_LINES if l["element"] == "Sales Tax"]
TAX_RETURNS = []
for y in (2024, 2025, 2026):
    for q in (1, 2, 3, 4):
        for st_ in ("CA", "WA"):
            coll = r2(sum(l["amount"] for l, d, s_ in _tx if s_ == st_ and d.year == y and (d.month - 1) // 3 + 1 == q))
            due = mend((y - 2024) * 12 + q * 3)
            if not coll:
                continue
            rep_ = r2(coll * 0.8) if (y, q, st_) == (2026, 2, "CA") else coll
            filed = due <= END
            TAX_RETURNS.append(dict(state=st_, agency="CDTFA" if st_ == "CA" else "WA Dept of Revenue", period=f"{y}-Q{q}",
                                    tax_collected_per_billing=coll, tax_reported_on_return=rep_ if filed else None,
                                    tax_paid=rep_ if filed else None, filed_date=due if filed else None,
                                    status="Filed" if filed else f"Due {due.month}/{due.day}/{due.year}"))
            if filed:
                post(due, "Manual", [("2350", rep_, "CDTFA" if st_ == "CA" else "WA Dept of Revenue"),
                                     ("1000", -rep_, "CDTFA" if st_ == "CA" else "WA Dept of Revenue")],
                     f"Sales tax return {st_} {y}-Q{q}", ref=f"STX-{st_}-{y}Q{q}", created_by="s.kim", approved_by="a.garcia",
                     bank={"desc": f"{'CDTFA' if st_ == 'CA' else 'WA DOR'} SALES TAX {y}Q{q}", "lag": 0})
_q3 = next(t for t in TAX_RETURNS if (t["state"], t["period"]) == ("CA", "2026-Q2"))
key("O62", "Sales Tax Payable", "2350", "2026-07", "Under-remitted sales tax",
    f"The CA 2026-Q2 sales tax return reported ${_q3['tax_reported_on_return']:,.2f} but billing collected "
    f"${_q3['tax_collected_per_billing']:,.2f}. ${_q3['tax_collected_per_billing'] - _q3['tax_reported_on_return']:,.2f} "
    "of collected tax is still sitting in 2350 unremitted; file an amended return.",
    _q3["tax_collected_per_billing"] - _q3["tax_reported_on_return"], "sales_tax_returns.csv vs ar_invoice_lines.csv (Sales Tax)")
_o61hw = sum(l["amount"] for l in INV_LINES if l["element"] == "Hardware" and _inv_cust[l["invoice_id"]] == _o61["customer_id"])
key("O61", "Sales Tax Payable", "2350", "2026-10", "Exempt customer without certificate",
    f"{_o61['customer_name']} (CA) is flagged tax-exempt so no tax was charged on ${_o61hw:,.2f} of hardware, but no "
    f"exemption certificate is on file. Potential exposure ${_o61hw * 0.0875:,.2f}; obtain the certificate.",
    r2(_o61hw * 0.0875), "customers.csv (tax_exempt, exemption_certificate_on_file) + ar_invoice_lines.csv")

# ----------------------------------------------------------------------------- compute vendors
rev_month = np.zeros(N_MONTHS)
for r in REVSCHED:
    if r["element"] != "Hardware" and r["period"] <= CUR:
        rev_month[midx(date.fromisoformat(r["period"] + "-01"))] += r["amount"]
for u in USAGE:
    rev_month[u["midx"]] += u["amount"]
VENDORS = {  # vendor, account, share, product
    "Anthropic": ("5010", 0.30, "Claude API (tokens)"),
    "OpenAI": ("5020", 0.20, "OpenAI API (tokens)"),
    "Google Cloud": ("5030", 0.25, "Vertex AI / Compute Engine"),
    "Amazon Web Services": ("5040", 0.15, "EC2 / S3 / RDS"),
    "Baseten": ("5000", 0.10, "Dedicated GPU inference"),
}
COMPUTE_USAGE = []
usage_amt = {}
for i in range(N_MONTHS):
    total = max(25_000, 0.33 * rev_month[i]) * rng.uniform(0.92, 1.08)
    for v, (acct, sh, prod) in VENDORS.items():
        a = total * sh * rng.uniform(0.9, 1.1)
        if v == "Baseten" and i == 19 + SH:
            a *= 3.0
        if v == "Anthropic" and i == LAST:
            a *= 1.6
        a = r2(a)
        usage_amt[(v, i)] = a
        unit_price = {"Anthropic": 9.0, "OpenAI": 7.5, "Google Cloud": 2.1, "Amazon Web Services": 1.4, "Baseten": 3.2}[v]
        COMPUTE_USAGE.append(dict(vendor=v, usage_month=ym(mdate(i)), product=prod,
                                  usage_units=round(a / unit_price, 1),
                                  unit=("M tokens" if v in ("Anthropic", "OpenAI") else "GPU/compute hours"),
                                  usage_cost=a, source="Vendor usage dashboard export at month-end"))
key("O33", "Cost of Revenue - Baseten", "5000", "2026-06", "Flux - legitimate",
    f"Baseten Jun-2026 cost ~3x prior months (${usage_amt[('Baseten', 19 + SH)]:,.0f}). Supported by usage dashboard "
    "(GPU hours tripled for new model launch). Legitimate - document the flux explanation.",
    usage_amt[("Baseten", 19 + SH)], "compute_usage.csv; TB flux on 5000", legit=True)

# GCP commitment prepayment for the current year (CY2026): sized to Jan-Aug usage, overage after that
GCP_FROM = 12 + SH + 2          # Jan-2026
gcp_commit = round(sum(usage_amt[("Google Cloud", i)] for i in range(GCP_FROM, 22 + SH)), -4)
ap_bill("Google Cloud", date(2026, 1, 8), gcp_commit, "1450", "2026 committed-use prepayment", "CY2026",
        inv_no="GCP-COMMIT-2026", terms=10)
remaining = gcp_commit
GCP_STMT = []

def compute_cycle(v, i):
    """Month-end accrual (auto-reversing) + vendor invoice next month."""
    acct = VENDORS[v][0]
    amt = usage_amt[(v, i)]
    me, nxt = mend(i), mdate(i + 1)
    accr = r2(amt * rng.uniform(0.97, 1.0))
    if v == "Anthropic" and i == LAST:      # O26
        accr = prev_anthropic_invoice[0]
        key("O26", "Accrued Expenses - Compute", "2130 / 5010", "2026-10", "Under-accrual",
            f"Oct-2026 Anthropic accrual used the Sep invoice amount (${accr:,.2f}) instead of Oct usage per dashboard "
            f"(${amt:,.2f}); usage spiked. Under-accrued by ${amt - accr:,.2f}. Nov-2026 invoice confirms.",
            amt - accr, "compute_usage.csv; ap_bills.csv (Nov-2026 Anthropic bill); GL 2130")
    post(me, "Accrual", [(acct, accr, v), ("2130", -accr, v)], f"Accrue {v} usage {ym(me)}", ref=f"ACC-{v[:3].upper()}-{ym(me)}",
         created_by="s.kim", approved_by="a.garcia")
    skip_rev = (v == "OpenAI" and i == 17 + SH)
    if nxt <= END and not skip_rev:
        post(nxt, "Accrual", [("2130", accr, v), (acct, -accr, v)], f"Reverse {v} usage accrual {ym(me)}",
             ref=f"ACC-{v[:3].upper()}-{ym(me)}-REV", created_by="system", approved_by="auto")
    if skip_rev:
        key("O27", "Accrued Expenses - Compute", "2130 / 5020", "2026-04", "Accrual not reversed",
            f"Apr-2026 OpenAI accrual (${accr:,.2f}) was never reversed in May; the May invoice was also booked to COGS. "
            "Stale accrual sits in 2130 through period-end and Apr usage is double-counted in COGS.", accr,
            "GL 2130 by vendor; journal_entries.csv (no ACC-OPE-2026-04-REV)")
    bd = me + timedelta(days=int(rng.integers(3, 9)))
    b = ap_bill(v, bd, amt, acct, f"{VENDORS[v][2]} usage {ym(me)}", ym(me),
                inv_no=f"{v[:3].upper()}-{me:%Y%m}-{int(rng.integers(1000, 9999))}", terms=30,
                dup_payment=(v == "Amazon Web Services" and i == 20 + SH))
    if v == "Amazon Web Services" and i == 20 + SH:
        key("O2", "Cash / Accounts Payable", "1000 / 2000", "2026-08", "Duplicate GL entry",
            f"AWS payment {b['payment_id']} (${amt:,.2f}) posted twice in GL but cleared bank once. Cash GL understated vs "
            "bank; AWS shows a debit balance in AP.", amt, "journal_entries.csv (same reference twice) vs bank_statement.csv")
    if v == "Anthropic" and i == 20 + SH:      # O21 duplicate bill
        b2 = ap_bill(v, bd + timedelta(days=9), amt, acct, f"{VENDORS[v][2]} usage {ym(me)}", ym(me),
                     inv_no=b["vendor_invoice_no"], pay=False)
        key("O21", "Accounts Payable / COGS - Anthropic", "2000 / 5010", "2026-08", "Duplicate vendor invoice",
            f"Anthropic invoice {b['vendor_invoice_no']} (Jul usage) entered twice ({b['bill_id']} and {b2['bill_id']}). "
            "Second copy unpaid in AP; Anthropic COGS overstated.", amt, "ap_bills.csv (duplicate vendor_invoice_no)")
    if v == "Anthropic":
        prev_anthropic_invoice[0] = amt

prev_anthropic_invoice = [0.0]
for i in range(N_MONTHS):
    for v in VENDORS:
        if v == "Google Cloud" and i >= GCP_FROM:
            amt = usage_amt[(v, i)]
            applied = r2(min(amt, remaining))
            remaining = r2(remaining - applied)
            over = r2(amt - applied)
            GCP_STMT.append(dict(usage_month=ym(mdate(i)), usage_cost=amt, commit_credit_applied=applied,
                                 overage_billed=over, remaining_commitment=remaining))
            if applied and i != 18 + SH:   # O13: drawdown missed
                post(mend(i), "Manual", [("5030", applied, v), ("1450", -applied, v)],
                     f"GCP commitment drawdown {ym(mdate(i))}", ref=f"GCP-DD-{ym(mdate(i))}", created_by="s.kim",
                     approved_by="a.garcia")
            if i == 18 + SH:
                key("O13", "Prepayments", "1450 / 5030", "2026-05", "Missed amortization/drawdown",
                    f"May-2026 GCP commitment drawdown (${applied:,.2f}) not recorded. Prepayment overstated vs GCP "
                    "commitment statement; May GCP COGS understated.", applied, "gcp_commitment_statement.csv vs GL 1450")
            if over:
                me = mend(i)
                accr = r2(over)
                post(me, "Accrual", [("5030", accr, v), ("2130", -accr, v)], f"Accrue GCP overage {ym(me)}",
                     ref=f"ACC-GOO-{ym(me)}", created_by="s.kim", approved_by="a.garcia")
                if mdate(i + 1) <= END:
                    post(mdate(i + 1), "Accrual", [("2130", accr, v), ("5030", -accr, v)], f"Reverse GCP overage accrual {ym(me)}",
                         ref=f"ACC-GOO-{ym(me)}-REV", created_by="system")
                acct = "6300" if i == 22 + SH else "5030"
                b = ap_bill(v, me + timedelta(days=5), over, acct, f"GCP overage beyond commitment {ym(me)}", ym(me),
                            inv_no=f"GCP-OVG-{me:%Y%m}")
                if i == 22 + SH:
                    key("O32", "Cost of Revenue - Google Cloud", "5030 / 6300", "2026-10", "Misclassification",
                        f"Sep-2026 GCP overage invoice {b['bill_id']} (${over:,.2f}) coded to 6300 Software & Subscriptions "
                        "instead of COGS. Oct GCP COGS drops sharply after the Sep accrual reverses while 6300 spikes; gross margin overstated.",
                        over, "ap_bills.csv gl_account; TB flux on 5030 and 6300")
            continue
        compute_cycle(v, i)

# O14 Baseten deposit coded to COGS
dep = ap_bill("Baseten", sd(2025, 3, 12), 75_000.00, "5000", "Reserved GPU capacity deposit (refundable, applies to 2027)",
              inv_no="BAS-DEP-2026")
key("O14", "Prepayments / COGS - Baseten", "1450 / 5000", "2026-01", "Misclassification",
    "Refundable $75,000 Baseten GPU capacity deposit expensed to COGS instead of Prepayments & Vendor Deposits.",
    75_000, "vendor_deposits.csv vs GL 1450; flux on 5000 in Jan-2026")
VENDOR_DEPOSITS = [
    dict(vendor="Google Cloud", reference="GCP-COMMIT-2026", paid_date=date(2026, 1, 18), amount=gcp_commit,
         type="Committed-use prepayment", terms="Drawn down by monthly usage during CY2026; see gcp_commitment_statement.csv"),
    dict(vendor="Baseten", reference="BAS-DEP-2026", paid_date=dep["paid_date"], amount=75_000.00,
         type="Refundable capacity deposit", terms="Applied against Q4-2027 invoices or refunded at contract end"),
]

# O35 self-approved reclass out of COGS
post(END, "Manual", [("6700", 125_000, "OpenAI"), ("5020", -125_000, "OpenAI")],
     "Reclass OpenAI spend to marketing pilot per CEO", ref=f"MJE-{CUR}-RC1", created_by="a.garcia",
     approved_by="a.garcia", created_at=datetime(2026, 11, 9, 21, 47))
key("O35", "Cost of Revenue - OpenAI / Marketing", "5020 / 6700", "2026-10", "JE testing - self-approved manual entry",
    "Round-dollar $125,000 manual reclass from COGS to Marketing, created and approved by the same user after close "
    "(posted 11/9/2026 for Oct), no support. Improves gross margin; requires investigation.", 125_000,
    "journal_entries.csv (created_by = approved_by)")

# ----------------------------------------------------------------------------- legal & consulting
LEGAL_EST, TIMESHEETS = [], []
for i in range(N_MONTHS):
    me = mend(i)
    actual = r2(rng.uniform(22_000, 45_000)) if i != LAST else 187_350.00
    est = r2(actual * rng.uniform(0.95, 1.05)) if i != LAST else 185_000.00
    LEGAL_EST.append(dict(firm="Harbor & Pike Law Firm LLP", service_month=ym(me), estimate_received_date=me, estimated_fees=est,
                          matter=("General corporate & commercial" if i != LAST else "General corporate + Verity Health litigation")))
    booked = 40_000.00 if i == LAST else est
    post(me, "Accrual", [("6100", booked, "Harbor & Pike Law Firm LLP"), ("2100", -booked, "Harbor & Pike Law Firm LLP")],
         f"Accrue legal fees {ym(me)}", ref=f"ACC-LEG-{ym(me)}", created_by="s.kim", approved_by="a.garcia")
    if i < LAST:
        post(mdate(i + 1), "Accrual", [("2100", booked, "Harbor & Pike Law Firm LLP"), ("6100", -booked, "Harbor & Pike Law Firm LLP")],
             f"Reverse legal accrual {ym(me)}", ref=f"ACC-LEG-{ym(me)}-REV", created_by="system")
    ap_bill("Harbor & Pike Law Firm LLP", me + timedelta(days=int(rng.integers(17, 23))), actual, "6100",
            f"Legal services {ym(me)}", ym(me))
key("O23", "Accrued Expenses - Legal", "2100 / 6100", "2026-10", "Under-accrual",
    "Oct-2026 legal accrual booked at $40,000 run-rate, but Harbor & Pike's 10/31 estimate was $185,000 (new "
    "litigation). Under-accrued by $145,000; Nov-2026 invoice of $187,350 confirms.", 145_000,
    "legal_fee_estimates.csv vs GL 2100; ap_bills.csv Nov-2026")

for i in range(5, N_MONTHS):
    me = mend(i)
    hrs = int(rng.integers(60, 160))
    amt = r2(hrs * 250)
    TIMESHEETS.append(dict(consultant_firm="Northbeam Accounting Systems Consulting", service_month=ym(me), hours=hrs, rate=250.0, amount=amt,
                           sow="SOW-NB-01 Finance systems implementation"))
    post(me, "Accrual", [("6200", amt, "Northbeam Accounting Systems Consulting"), ("2120", -amt, "Northbeam Accounting Systems Consulting")],
         f"Accrue Northbeam consulting {ym(me)}", ref=f"ACC-CON-{ym(me)}", created_by="s.kim", approved_by="a.garcia")
    if i < LAST:
        post(mdate(i + 1), "Accrual", [("2120", amt, "Northbeam Accounting Systems Consulting"), ("6200", -amt, "Northbeam Accounting Systems Consulting")],
             f"Reverse consulting accrual {ym(me)}", ref=f"ACC-CON-{ym(me)}-REV", created_by="system")
    ap_bill("Northbeam Accounting Systems Consulting", me + timedelta(days=int(rng.integers(6, 12))), amt, "6200",
            f"Consulting {hrs} hrs {ym(me)}", ym(me))
for m in (12 + SH, 13 + SH):
    TIMESHEETS.append(dict(consultant_firm="Ridgeline Revenue Process Consulting", service_month=ym(mdate(m)), hours=56, rate=250.0,
                           amount=14_000.00, sow="SOW-RP-01 Revenue process assessment (completed Dec-2025)"))
post(mend(13 + SH), "Manual", [("6200", 28_000, "Ridgeline Revenue Process Consulting"), ("2120", -28_000, "Ridgeline Revenue Process Consulting")],
     "Accrue Ridgeline Revenue Process Consulting Nov-Dec SOW", ref="MJE-2025-12-07", created_by="s.kim", approved_by="a.garcia")
ap_bill("Ridgeline Revenue Process Consulting", sd(2025, 3, 8), 28_000.00, "6200", "Revenue process assessment Nov-Dec 2025", "2025-11..12")
key("O25", "Accrued Expenses - Consulting", "2120 / 6200", "2025-12", "Stale accrual",
    "Manual non-reversing $28,000 Ridgeline Revenue Process Consulting accrual (Dec-2025) was never relieved; the Jan-2026 invoice was "
    "expensed again. Stale accrual sits in 2120 for 10 months; consulting expense double-counted.", 28_000,
    "GL 2120 by party; consulting_timesheets.csv")
post(date(2026, 9, 20), "Manual", [("6200", 50_000, "", "NONE"), ("2120", -50_000, "")], "adj", ref="MJE-2026-09-99",
     created_by="j.doe", approved_by="", created_at=datetime(2026, 9, 20, 23, 12))   # a Sunday, 11pm
key("O34", "Accrued Expenses - Consulting / Consulting Fees", "2120 / 6200", "2026-09", "JE testing - unusual manual entry",
    "Round $50,000 manual JE posted on a Sunday at 11pm by an intern account, memo 'adj', no approver, no party, no "
    "support. Unsupported accrual remains at period-end.", 50_000, "journal_entries.csv (approved_by blank, weekend)")

# ----------------------------------------------------------------------------- employees (bottom-up payroll by department)
SAL_SCALE = 1.0
TITLES = {  # dept: [(title, level, base salary, option grant)]  - first entry is the department lead
    "110": [("Head of Engineering", "L7", 245_000, 250_000), ("Staff Software Engineer", "L6", 215_000, 90_000),
            ("Senior Software Engineer", "L5", 190_000, 60_000), ("Software Engineer II", "L4", 160_000, 35_000),
            ("Site Reliability Engineer", "L5", 185_000, 55_000)],
    "120": [("Head of AI", "L7", 260_000, 260_000), ("Staff ML Engineer", "L6", 230_000, 100_000),
            ("Senior ML Engineer", "L5", 205_000, 70_000), ("ML Engineer", "L4", 170_000, 40_000),
            ("Research Scientist", "L5", 210_000, 75_000)],
    "131": [("Group Product Manager - Clinical", "L6", 200_000, 80_000), ("Product Designer", "L4", 150_000, 30_000)],
    "132": [("Senior Product Manager - Legal", "L5", 180_000, 55_000), ("Product Designer", "L4", 150_000, 30_000)],
    "133": [("Senior Product Manager - Sales Intelligence", "L5", 180_000, 55_000), ("Product Analyst", "L3", 120_000, 15_000)],
    "134": [("Senior Product Manager - Platform & API", "L5", 185_000, 55_000), ("Developer Advocate", "L4", 145_000, 25_000)],
    "210": [("VP Sales", "L7", 210_000, 200_000), ("Senior Account Executive", "L5", 145_000, 35_000),
            ("Account Executive", "L4", 120_000, 25_000), ("Sales Development Rep", "L2", 75_000, 8_000),
            ("Solutions Engineer", "L5", 165_000, 40_000)],
    "220": [("Head of Marketing", "L6", 190_000, 90_000), ("Product Marketing Manager", "L5", 150_000, 30_000),
            ("Demand Generation Manager", "L4", 130_000, 20_000)],
    "230": [("Head of Customer Success", "L6", 175_000, 70_000), ("Customer Success Manager", "L4", 110_000, 15_000),
            ("Support Engineer", "L3", 95_000, 10_000), ("Implementation Specialist", "L4", 115_000, 15_000)],
    "310": [("Chief Financial Officer", "L8", 290_000, 300_000), ("FP&A Manager", "L5", 165_000, 35_000),
            ("Treasury Analyst", "L3", 105_000, 12_000)],
    "315": [("Controller", "L6", 200_000, 80_000), ("Senior Accountant", "L4", 125_000, 18_000),
            ("Staff Accountant", "L3", 100_000, 10_000), ("AP/AR Specialist", "L2", 78_000, 6_000)],
    "320": [("General Counsel", "L7", 260_000, 200_000), ("Paralegal", "L3", 95_000, 8_000)],
    "330": [("Head of People", "L6", 190_000, 80_000), ("HR Business Partner", "L4", 130_000, 18_000),
            ("Recruiter", "L3", 110_000, 12_000)],
    "335": [("Office Manager", "L3", 85_000, 8_000), ("Workplace Coordinator", "L2", 70_000, 5_000)],
    "340": [("IT & Security Lead", "L5", 180_000, 45_000), ("IT Support Specialist", "L3", 95_000, 8_000)],
    "350": [("Chief Executive Officer (Co-founder)", "L9", 250_000, 0), ("Chief Technology Officer (Co-founder)", "L9", 240_000, 0),
            ("Chief Operating Officer", "L8", 260_000, 300_000), ("Executive Assistant", "L3", 95_000, 8_000)],
    "360": [("Supply Chain Manager", "L5", 140_000, 25_000), ("Fulfillment Coordinator", "L2", 72_000, 5_000)],
}
FIRST = ["Avery", "Jordan", "Priya", "Mateo", "Chen", "Olivia", "Diego", "Hana", "Marcus", "Sofia", "Ethan", "Leila",
         "Noah", "Aisha", "Lucas", "Mei", "Gabriel", "Nora", "Ravi", "Elena", "Samuel", "Yuki", "Isaac", "Zara",
         "Daniel", "Camila", "Omar", "Grace", "Kenji", "Amara", "Theo", "Lina", "Arjun", "Maya", "Felix", "Rosa",
         "Kofi", "Ingrid", "Tariq", "Sienna"]
LAST_NAMES = ["Nguyen", "Patel", "Okafor", "Lindqvist", "Ramirez", "Kowalski", "Haddad", "Tanaka", "Brennan", "Mbeki",
        "Castillo", "Fischer", "Sato", "Delgado", "Novak", "Iyer", "Moreau", "Adeyemi", "Larsen", "Vargas",
        "Kim", "Osei", "Becker", "Rossi", "Chandra", "Walsh", "Yamada", "Herrera", "Petrov", "Abara",
        "Murphy", "Silva", "Cohen", "Ali", "Johansson", "Reyes", "Park", "Mensah", "Dubois", "Gupta", "Schmidt", "Lopez",
        "Hughes", "Wang", "Morales", "Singh", "Kaur", "Ortiz", "Bauer", "Costa", "Novotny", "Shah", "Evans", "Torres"]
LOCATIONS = ["San Francisco, CA"] * 6 + ["Seattle, WA"] * 3 + ["Remote - US"] * 2
_names = set()
EMPLOYEES = []

def new_employee(dept, title_idx, hire, is_lead=False):
    while True:
        nm = f"{rng.choice(FIRST)} {rng.choice(LAST_NAMES)}"
        if nm not in _names:
            _names.add(nm)
            break
    title, lvl, base, grant = TITLES[dept][title_idx]
    eid = f"E{len(EMPLOYEES) + 1:03d}"
    EMPLOYEES.append(dict(employee_id=eid, employee_name=nm, title=title, level=lvl, department_id=dept,
                          department=DEPT_NAME[dept], department_category=DEPT_CAT[dept],
                          location=str(rng.choice(LOCATIONS)), employment_type="Full-time", hire_date=hire,
                          termination_date=None, termination_reason="",
                          annual_salary_2024=r2(round(base * rng.uniform(0.93, 1.07) * SAL_SCALE, -2)),
                          option_grant_shares=int(round(grant * 0.5 * rng.uniform(0.85, 1.15), -2)) if grant else 0,
                          cogs_allocation_pct=PAYROLL_COGS_PCT.get(dept, 0.0), manager_id=""))
    return EMPLOYEES[-1]

# founders on day one
new_employee("350", 0, date(2024, 1, 1), True)
new_employee("350", 1, date(2024, 1, 1), True)
DEPT_SHARE = {d: sh for d, _, _, sh in DEPTS}
for i in range(N_MONTHS):
    total_target = round(160 + (494 - 160) * i / LAST)
    active = [e for e in EMPLOYEES if e["hire_date"] <= mend(i) and (e["termination_date"] is None or e["termination_date"] > mend(i))]
    # attrition (~8% a year), never founders
    for e in active:
        if e["title"].endswith("(Co-founder)") or e["hire_date"] > mdate(i) - timedelta(days=90):
            continue
        if rng.random() < 0.007:
            e["termination_date"] = mdate(i) + timedelta(days=int(rng.integers(0, 27)))
            e["termination_reason"] = str(rng.choice(["Voluntary - new role", "Voluntary - relocation", "Involuntary - performance"]))
    active = [e for e in EMPLOYEES if e["hire_date"] <= mend(i) and (e["termination_date"] is None or e["termination_date"] > mend(i))]
    for d in sorted(DEPT_SHARE, key=lambda x: -DEPT_SHARE[x]):
        if d == "350" or not DEPT_SHARE[d]:
            continue
        tgt = int(round(total_target * DEPT_SHARE[d] / 0.97))
        have = [e for e in active if e["department_id"] == d]
        for _ in range(tgt - len(have)):
            lead_exists = any(e["department_id"] == d and e["title"] == TITLES[d][0][0] for e in EMPLOYEES
                              if e["termination_date"] is None)
            idx = 0 if not lead_exists and len(TITLES[d]) > 2 else int(rng.integers(1, len(TITLES[d])))
            new_employee(d, idx, mdate(i) + timedelta(days=int(rng.integers(0, 25))))
            active.append(EMPLOYEES[-1])
    if i in (4, 13):    # COO, then CFO / EA hires
        new_employee("350", 2 if i == 4 else 3, mdate(i) + timedelta(days=6))
        if i == 13:
            new_employee("310", 0, mdate(i) + timedelta(days=10))
# make sure at least one option holder leaves mid-year (used by outlier O38)
if not any(e["termination_date"] and sd(2025, 3, 1) <= e["termination_date"] <= sd(2025, 9, 30) and e["option_grant_shares"]
           for e in EMPLOYEES):
    _cand = [e for e in EMPLOYEES if e["option_grant_shares"] and e["termination_date"] is None
             and e["hire_date"] < sd(2024, 9, 1) and not e["title"].endswith("(Co-founder)") and e["level"] in ("L3", "L4", "L5")]
    _cand[len(_cand) // 2].update(termination_date=sd(2025, 6, 13), termination_reason="Voluntary - new role")
# managers: department lead, else CEO
ceo = EMPLOYEES[0]["employee_id"]
for e in EMPLOYEES:
    lead = next((x for x in EMPLOYEES if x["department_id"] == e["department_id"] and x["title"] == TITLES[e["department_id"]][0][0]
                 and x is not e), None)
    e["manager_id"] = "" if e is EMPLOYEES[0] else (lead["employee_id"] if lead else ceo)
    e["annual_salary_2025"] = r2(round(e["annual_salary_2024"] * (1.04 if e["hire_date"] < date(2024, 10, 1) else 1.0), -2))
    e["annual_salary_2026"] = r2(round(e["annual_salary_2025"] * (1.04 if e["hire_date"] < date(2025, 10, 1) else 1.0), -2))

PAYROLL_RATES = [
    dict(rate_type="Employer tax", item="Social Security (OASDI)", rate=0.062, wage_base_2024=168_600, wage_base_2025=176_100, wage_base_2026=184_500, basis="Gross wages up to wage base"),
    dict(rate_type="Employer tax", item="Medicare", rate=0.0145, wage_base_2024=None, wage_base_2025=None, wage_base_2026=None, basis="All gross wages"),
    dict(rate_type="Employer tax", item="FUTA (net of credit)", rate=0.006, wage_base_2024=7_000, wage_base_2025=7_000, wage_base_2026=7_000, basis="First $7,000 per employee"),
    dict(rate_type="Employer tax", item="CA SUI", rate=0.034, wage_base_2024=7_000, wage_base_2025=7_000, wage_base_2026=7_000, basis="First $7,000 per employee"),
    dict(rate_type="Employer tax", item="CA ETT", rate=0.001, wage_base_2024=7_000, wage_base_2025=7_000, wage_base_2026=7_000, basis="First $7,000 per employee"),
    dict(rate_type="Benefit", item="Medical / dental / vision (employer share)", rate=1_150.0, wage_base_2024=None, wage_base_2025=None, wage_base_2026=None, basis="Per employee per month"),
    dict(rate_type="Benefit", item="401(k) employer match", rate=0.04, wage_base_2024=None, wage_base_2025=None, wage_base_2026=None, basis="Percent of gross wages"),
]
TAX_RATE = {"ss": 0.062, "med": 0.0145, "futa": 0.006, "sui": 0.034, "ett": 0.001}
WAGE_BASE = {2024: 168_600, 2025: 176_100, 2026: 184_500}

PAYROLL, PAYROLL_EMP = [], []
ytd = {}
ps = date(2024, 1, 1)
while ps <= END:
    pe = ps + timedelta(days=13)
    pay = pe + timedelta(days=5)
    by_dept = {}
    for e in EMPLOYEES:
        start, stop = max(ps, e["hire_date"]), min(pe, e["termination_date"] - timedelta(days=1) if e["termination_date"] else pe)
        if start > stop:
            continue
        days = (stop - start).days + 1
        sal = e[f"annual_salary_{min(max(pay.year, 2024), 2026)}"]
        gross = r2(sal / 26 * days / 14)
        k = (e["employee_id"], pay.year)
        prior = ytd.get(k, 0.0)
        ss = r2(max(0.0, min(gross, WAGE_BASE.get(pay.year, 176_100) - prior)) * TAX_RATE["ss"])
        small = r2(max(0.0, min(gross, 7_000 - prior)) * (TAX_RATE["futa"] + TAX_RATE["sui"] + TAX_RATE["ett"]))
        tax = r2(ss + gross * TAX_RATE["med"] + small)
        med = r2(1_150 * 12 / 26 * days / 14)
        k401 = r2(gross * 0.04)
        ben = r2(med + k401)
        ytd[k] = prior + gross
        PAYROLL_EMP.append(dict(period_start=ps, period_end=pe, pay_date=pay, employee_id=e["employee_id"],
                                employee_name=e["employee_name"], department_id=e["department_id"], department=e["department"],
                                days_worked=days, gross_wages=gross, employer_taxes=tax, benefits=ben, medical=med, k401_match=k401,
                                total_cost=r2(gross + tax + ben), cogs_allocation_pct=e["cogs_allocation_pct"]))
        b = by_dept.setdefault(e["department_id"], [0, 0.0, 0.0, 0.0])
        b[0] += 1
        b[1] += gross
        b[2] += tax
        b[3] += ben
    ents = []
    for d, (hc, g, t, b) in sorted(by_dept.items()):
        g, t, b = r2(g), r2(t), r2(b)
        PAYROLL.append(dict(period_start=ps, period_end=pe, pay_date=pay, department_id=d, department=DEPT_NAME[d],
                            department_category=DEPT_CAT[d], headcount=hc, gross_wages=g, employer_taxes=t, benefits=b,
                            total_cost=r2(g + t + b)))
        p_ = PAYROLL_COGS_PCT.get(d, 0)
        og, ot, ob = r2(g * (1 - p_)), r2(t * (1 - p_)), r2(b * (1 - p_))
        ents += [("6000", og, "ADP Payroll Services", d), ("6010", ot, "ADP Payroll Services", d),
                 ("6020", ob, "ADP Payroll Services", d), ("5060", r2(g + t + b - og - ot - ob), "ADP Payroll Services", d)]
    if pay <= END and ents:
        tot = r2(sum(e[1] for e in ents))
        bsum = r2(sum(v[3] for v in by_dept.values()))
        post(pay, "Payroll", ents + [("1000", -r2(tot - bsum), "ADP Payroll Services"), ("2115", -bsum, "Benefit providers")],
             f"Payroll {ps:%m/%d}-{pe:%m/%d}", ref=f"PR-{pay:%Y%m%d}", created_by="adp.integration",
             bank={"desc": f"ADP PAYROLL DEBIT PR-{pay:%Y%m%d}", "lag": 0})
    ps = pe + timedelta(days=1)
# ---- benefit provider bills (loaded into AP and paid): Cigna = medical, Principal = 401(k) match, Rippling = admin fee
BEN_INV, BEN_CENSUS = [], []
_pe = pd.DataFrame(PAYROLL_EMP)
_pe["month"] = _pe.pay_date.map(ym)
_term_late = sorted([e for e in EMPLOYEES if e["termination_date"] and sd(2025, 3, 1) <= e["termination_date"] <= sd(2025, 10, 15)],
                    key=lambda e: e["termination_date"])[:2]
for i in range(N_MONTHS):
    p = ym(mdate(i))
    m = _pe[_pe.month == p]
    if not len(m):
        continue
    med = m.groupby(["employee_id", "employee_name"]).medical.sum().round(2)
    extra = []
    if i in (22 + SH, 23 + SH):          # O56: Cigna kept billing two terminated employees in the last two months
        extra = [(e["employee_id"], e["employee_name"], 1_150.00) for e in _term_late]
    for (eid, nm), v in med.items():
        BEN_CENSUS.append(dict(provider="Cigna Healthcare", coverage_month=p, employee_id=eid, employee_name=nm, premium=v,
                               employment_status="Active"))
    for eid, nm, v in extra:
        BEN_CENSUS.append(dict(provider="Cigna Healthcare", coverage_month=p, employee_id=eid, employee_name=nm, premium=v,
                               employment_status="Enrolled per carrier"))
    amts = {"Cigna Healthcare": r2(med.sum() + sum(x[2] for x in extra)),
            "Principal Financial Group (401k)": r2(m.k401_match.sum()),
            "Rippling": r2(15 * m.employee_id.nunique())}
    for v, a in amts.items():
        acct = "6020" if v == "Rippling" else "2115"
        b = ap_bill(v, mend(i), a, acct, f"{'Benefits admin fee' if v == 'Rippling' else 'Premium / contribution'} {p}", p,
                    inv_no=f"{v[:3].upper()}-{p.replace('-', '')}")
        BEN_INV.append(dict(provider=v, coverage_month=p, bill_id=b["bill_id"], amount=a,
                            covered_employees=(med.size + len(extra)) if v.startswith("Cigna") else m.employee_id.nunique()))
_o56 = r2(1_150 * 2 * len(_term_late))
key("O56", "Accrued Benefits", "2115 / 6020", "2026-10", "Benefit provider overbilling",
    f"Cigna's Sep and Oct 2026 invoices still bill {len(_term_late)} terminated employees "
    f"({', '.join(e['employee_name'] for e in _term_late)}) at $1,150/month. Bills exceed the benefit cost accrued "
    "through payroll; request a carrier credit and update the enrollment census.", _o56,
    "benefit_census.csv vs employees.csv termination dates; GL 2115 (accrued vs billed)")

# ---- WA payroll taxes (ESD unemployment + PFML) for Seattle employees, paid quarterly
WA_FILINGS = []
_seattle = {e["employee_id"] for e in EMPLOYEES if e["location"] == "Seattle, WA"}
_pe["q"] = _pe.pay_date.map(lambda d: f"{d.year}-Q{(d.month - 1) // 3 + 1}")
O39_AMT = 0.0
for q in [f"{y}-Q{n}" for y in (2024, 2025, 2026) for n in (1, 2, 3, 4)][:11]:     # through 2026-Q3 (due 10/31/2026)
    waw = _pe[(_pe.q == q) & _pe.employee_id.isin(_seattle)].gross_wages.sum()
    amt = r2(waw * 0.014)
    y, qq = int(q[:4]), int(q[-1])
    due = mend((y - 2024) * 12 + qq * 3)          # last day of the month after quarter-end
    synced = q not in ("2026-Q2", "2026-Q3")
    WA_FILINGS.append(dict(agency="WA ESD + Paid Family & Medical Leave", quarter=q, wa_wages=r2(waw), rate=0.014,
                           amount_paid=amt, paid_date=due, synced_to_gl="Yes" if synced else "No - payroll tax sync failed"))
    if synced:
        post(due, "Payroll", [("6010", amt, "WA Employment Security Dept", "330"), ("1000", -amt, "WA Employment Security Dept")],
             f"WA ESD/PFML payroll tax {q}", ref=f"WATAX-{q}", created_by="adp.integration",
             bank={"desc": f"WA ESD TAX PAYMENT {q}", "lag": 0})
    else:
        BANK.append(dict(date=due, description=f"WA ESD TAX PAYMENT {q}", amount=-amt, reference=f"WATAX-{q}"))
        O39_AMT += amt
key("O39", "Cash / Payroll Taxes", "1000 / 6010", "2026-08", "Bank items not in GL - tax sync",
    f"WA ESD/PFML payroll tax payments for 2026 Q2 and Q3 (${O39_AMT:,.2f}) cleared the bank but never synced from the "
    "payroll tax provider into the GL. Book Dr 6010 / Cr 1000.", O39_AMT, "bank_statement.csv vs GL 1000; wa_payroll_tax_filings.csv")

for i in range(N_MONTHS):
    me = mend(i)
    acc = {}
    for p in PAYROLL:
        if p["pay_date"] > me and p["period_start"] <= me:
            days = (min(p["period_end"], me) - p["period_start"]).days + 1
            acc[p["department_id"]] = acc.get(p["department_id"], 0) + p["total_cost"] / 14 * days
    acc = {d: r2(v) for d, v in acc.items()}
    tot = r2(sum(acc.values()))
    if i == 14 + SH:
        key("O24", "Accrued Expenses - Salaries & Wages", "2110 / 6000", "2026-01", "Missed accrual",
            f"Jan-2026 payroll accrual (${tot:,.2f} for days worked but unpaid at 1/31, all departments) was not "
            "recorded. Jan salary expense understated; 2110 is zero at Jan month-end.", tot,
            "payroll_register.csv vs GL 2110 at 2026-01")
        continue
    if tot:
        split = [(a_, r2(v * f), d) for d, v in acc.items()
                 for a_, f in (("5060", PAYROLL_COGS_PCT.get(d, 0)), ("6000", 1 - PAYROLL_COGS_PCT.get(d, 0)))]
        split = [(a_, v, d) for a_, v, d in split]
        diff = r2(tot - sum(v for _, v, _ in split))
        split[-1] = (split[-1][0], r2(split[-1][1] + diff), split[-1][2])
        post(me, "Accrual", [(a_, v, "ADP Payroll Services", d) for a_, v, d in split] + [("2110", -tot, "ADP Payroll Services")],
             f"Accrue unpaid wages {ym(me)}", ref=f"ACC-PR-{ym(me)}", created_by="s.kim", approved_by="a.garcia")
        if i < LAST:
            post(mdate(i + 1), "Accrual", [("2110", tot, "ADP Payroll Services")] + [(a_, -v, "ADP Payroll Services", d) for a_, v, d in split],
                 f"Reverse wage accrual {ym(me)}", ref=f"ACC-PR-{ym(me)}-REV", created_by="system")

# ----------------------------------------------------------------------------- equity (Carta-style) and stock-based compensation
from math import erf, exp, log, sqrt

def _ncdf(x):
    return 0.5 * (1 + erf(x / sqrt(2)))

def black_scholes_call(S, K, T, r, vol):
    d1 = (log(S / K) + (r + vol ** 2 / 2) * T) / (vol * sqrt(T))
    return S * _ncdf(d1) - K * exp(-r * T) * _ncdf(d1 - vol * sqrt(T))

VALUATIONS_409A = [  # rate table: common stock fair market value per share
    dict(valuation_date=date(2024, 1, 1), effective_from=date(2024, 1, 1), fmv_per_common_share=0.55,
         provider="Summit Valuation Advisors", method="OPM backsolve to Series A", latest_preferred_price=2.50),
    dict(valuation_date=date(2024, 7, 15), effective_from=date(2024, 7, 15), fmv_per_common_share=2.10,
         provider="Summit Valuation Advisors", method="OPM backsolve to Series B + income approach", latest_preferred_price=8.00),
    dict(valuation_date=date(2025, 1, 15), effective_from=date(2025, 1, 15), fmv_per_common_share=2.60,
         provider="Summit Valuation Advisors", method="OPM backsolve to Series B + income approach", latest_preferred_price=8.00),
    dict(valuation_date=date(2025, 7, 15), effective_from=date(2025, 7, 15), fmv_per_common_share=3.20,
         provider="Summit Valuation Advisors", method="OPM backsolve to Series B + income approach", latest_preferred_price=8.00),
    dict(valuation_date=date(2026, 1, 15), effective_from=date(2026, 1, 15), fmv_per_common_share=3.80,
         provider="Summit Valuation Advisors", method="Income + market approach, OPM allocation", latest_preferred_price=8.00),
    dict(valuation_date=date(2026, 7, 15), effective_from=date(2026, 7, 15), fmv_per_common_share=4.40,
         provider="Summit Valuation Advisors", method="Income + market approach, OPM allocation", latest_preferred_price=8.00),
]
BS_RATES = []   # Black-Scholes assumptions by grant month (rate table)
for i in range(N_MONTHS):
    BS_RATES.append(dict(grant_month=ym(mdate(i)), expected_volatility=round(0.62 - 0.002 * i, 4),
                         risk_free_rate=round(0.0425 + 0.004 * np.sin(i / 4), 4), expected_term_years=6.08,
                         dividend_yield=0.0, method="Simplified (SAB 107) expected term; peer-group volatility"))
BSR = {b["grant_month"]: b for b in BS_RATES}

def fmv_on(d):
    return [v for v in VALUATIONS_409A if v["effective_from"] <= d][-1]["fmv_per_common_share"]

SHARE_CLASSES = [
    dict(share_class="Common", authorized=60_000_000, original_issue_price=0.0001, liquidation_preference="n/a", conversion_ratio=1.0),
    dict(share_class="Series A Preferred", authorized=10_000_000, original_issue_price=2.50, liquidation_preference="1x non-participating", conversion_ratio=1.0),
    dict(share_class="Series B Preferred", authorized=10_000_000, original_issue_price=8.00, liquidation_preference="1x non-participating, senior to Series A", conversion_ratio=1.0),
]
STAKEHOLDERS = [
    dict(stakeholder_id="SH-001", stakeholder_name=EMPLOYEES[0]["employee_name"], stakeholder_type="Founder", employee_id=EMPLOYEES[0]["employee_id"], share_class="Common", shares=7_000_000, issue_date=date(2024, 1, 1), price_per_share=0.0001),
    dict(stakeholder_id="SH-002", stakeholder_name=EMPLOYEES[1]["employee_name"], stakeholder_type="Founder", employee_id=EMPLOYEES[1]["employee_id"], share_class="Common", shares=6_000_000, issue_date=date(2024, 1, 1), price_per_share=0.0001),
    dict(stakeholder_id="SH-003", stakeholder_name="Ridgeway Ventures Fund III", stakeholder_type="Investor", employee_id="", share_class="Series A Preferred", shares=6_000_000, issue_date=date(2024, 1, 1), price_per_share=2.50),
    dict(stakeholder_id="SH-004", stakeholder_name="Lattice Point Capital", stakeholder_type="Investor", employee_id="", share_class="Series A Preferred", shares=3_200_000, issue_date=date(2024, 1, 1), price_per_share=2.50),
    dict(stakeholder_id="SH-005", stakeholder_name="Angel syndicate (Bay Health Angels)", stakeholder_type="Investor", employee_id="", share_class="Series A Preferred", shares=800_000, issue_date=date(2024, 1, 1), price_per_share=2.50),
    dict(stakeholder_id="SH-006", stakeholder_name="Harborline Growth Partners", stakeholder_type="Investor", employee_id="", share_class="Series B Preferred", shares=6_500_000, issue_date=date(2024, 6, 17), price_per_share=8.00),
    dict(stakeholder_id="SH-007", stakeholder_name="Ridgeway Ventures Fund III", stakeholder_type="Investor", employee_id="", share_class="Series B Preferred", shares=2_500_000, issue_date=date(2024, 6, 17), price_per_share=8.00),
    dict(stakeholder_id="SH-008", stakeholder_name="Lattice Point Capital", stakeholder_type="Investor", employee_id="", share_class="Series B Preferred", shares=1_000_000, issue_date=date(2024, 6, 17), price_per_share=8.00),
]
POOL_AUTHORIZED = 12_000_000

GRANTS, VEST_SCHED, SBC, EXERCISES = [], [], [], []
EMP = {e["employee_id"]: e for e in EMPLOYEES}
for n_, e in enumerate([e for e in EMPLOYEES if e["option_grant_shares"]], 1):
    gd = e["hire_date"]
    gm = ym(gd)
    S = K = fmv_on(gd)
    a = BSR[gm]
    fv = round(black_scholes_call(S, K, a["expected_term_years"], a["risk_free_rate"], a["expected_volatility"]), 4)
    sh = e["option_grant_shares"]
    is_rsu = gd >= date(2025, 1, 1) and sh >= 60_000
    if is_rsu:              # RSU: fair value = 409A at grant x shares, no strike
        sh, K, fv = int(round(sh / 3, -2)), 0.0, S
    gid = f"ES-{n_:03d}"
    term = e["termination_date"]
    g = dict(grant_id=gid, stakeholder_name=e["employee_name"], employee_id=e["employee_id"], department_id=e["department_id"],
             department=e["department"], grant_date=gd, vesting_commencement_date=gd, shares_granted=sh,
             exercise_price=K, fmv_409a_at_grant=S,
             option_type="RSU" if is_rsu else ("ISO" if sh * K <= 100_000 else "ISO/NSO split"),
             vesting_schedule="4 years, 1-year cliff (25%), then " + ("quarterly" if is_rsu else "monthly 1/48"), expiration_date=date(gd.year + 10, gd.month, min(gd.day, 28)),
             bs_volatility=a["expected_volatility"], bs_risk_free_rate=a["risk_free_rate"], bs_expected_term=a["expected_term_years"],
             fair_value_per_option=fv, total_grant_date_fair_value=r2(fv * sh))
    # vesting by month (48 months)
    vested_cum = 0
    for m in range(1, 49):
        vd = date(gd.year + (gd.month - 1 + m) // 12, (gd.month - 1 + m) % 12 + 1, min(gd.day, 28))
        amt = (sh * 12 // 48) if m == 12 else (sh // 48 if m > 12 else 0)
        if m == 48:
            amt = sh - vested_cum
        if amt:
            vested_cum += amt
            VEST_SCHED.append(dict(grant_id=gid, employee_id=e["employee_id"], employee_name=e["employee_name"],
                                   vest_date=vd, shares_vesting=amt, cumulative_vested=vested_cum,
                                   status="Cancelled - terminated" if term and vd >= term else ("Vested" if vd <= END else "Scheduled")))
    vested_at = lambda d: sum(v["shares_vesting"] for v in VEST_SCHED if v["grant_id"] == gid and v["vest_date"] <= d)
    vested_term = vested_at(term) if term else None
    # ASC 718 expense: straight-line over 48 months from the grant month, forfeitures recognized as they occur
    total_fv = g["total_grant_date_fair_value"]
    monthly = total_fv / 48
    cum = 0.0
    for i in range(midx(gd), N_MONTHS):
        p = ym(mdate(i))
        if term and midx(term) == i:
            reversal = r2(vested_term * fv - cum)
            SBC.append(dict(month=p, grant_id=gid, employee_id=e["employee_id"], employee_name=e["employee_name"],
                            department_id=e["department_id"], department=e["department"], expense=reversal,
                            entry_type="Forfeiture true-up on termination"))
            cum += reversal
            break
        amt = r2(min(monthly, total_fv - cum))
        if amt <= 0:
            break
        SBC.append(dict(month=p, grant_id=gid, employee_id=e["employee_id"], employee_name=e["employee_name"],
                        department_id=e["department_id"], department=e["department"], expense=amt, entry_type="Straight-line expense"))
        cum += amt
    exercised = 0
    if is_rsu:
        pass
    elif term and vested_term and rng.random() < 0.6 and term + timedelta(days=60) <= END:
        exercised = vested_term
        EXERCISES.append(dict(exercise_date=term + timedelta(days=int(rng.integers(20, 80))), grant_id=gid,
                              employee_id=e["employee_id"], employee_name=e["employee_name"], shares_exercised=exercised,
                              exercise_price=K, cash_received=r2(exercised * K), reason="Post-termination exercise"))
    elif not term and vested_at(END) and rng.random() < 0.12:
        exercised = int(vested_at(END) * rng.uniform(0.3, 1.0))
        d_ = min(END - timedelta(days=int(rng.integers(5, 120))), END)
        if vested_at(d_) >= exercised and exercised:
            EXERCISES.append(dict(exercise_date=d_, grant_id=gid, employee_id=e["employee_id"], employee_name=e["employee_name"],
                                  shares_exercised=exercised, exercise_price=K, cash_received=r2(exercised * K), reason="Early-employee exercise"))
        else:
            exercised = 0
    vested_end = vested_term if term else vested_at(END)
    g.update(status=("Cancelled / exercised" if term else "Outstanding"), termination_date=term,
             vested_shares_at_period_end=vested_end, unvested_shares_at_period_end=0 if term else sh - vested_end,
             cancelled_shares=(sh - vested_end + (vested_end - exercised if term else 0)) if term else 0,
             exercised_shares=exercised,
             outstanding_options_at_period_end=0 if term else sh - exercised)
    GRANTS.append(g)

# O38: one termination this year where the forfeiture was never processed in the GL
_o38 = max([s_ for s_ in SBC if s_["entry_type"].startswith("Forfeiture") and shp("2025-03") <= s_["month"] <= shp("2025-09")],
           key=lambda x: -x["expense"])
o38_emp = _o38["employee_id"]
gl_sbc = [dict(s_) for s_ in SBC if not (s_["employee_id"] == o38_emp and s_["entry_type"].startswith("Forfeiture"))]
_g = next(g for g in GRANTS if g["employee_id"] == o38_emp)
_cum = sum(s_["expense"] for s_ in gl_sbc if s_["employee_id"] == o38_emp)
for i in range(midx(date.fromisoformat(_o38["month"] + "-01")), N_MONTHS):
    amt = r2(min(_g["total_grant_date_fair_value"] / 48, _g["total_grant_date_fair_value"] - _cum))
    gl_sbc.append(dict(_o38, month=ym(mdate(i)), expense=amt, entry_type="Straight-line expense"))
    _cum += amt
o38_amt = r2(sum(s_["expense"] for s_ in gl_sbc if s_["employee_id"] == o38_emp and s_["month"] >= FY)
             - sum(s_["expense"] for s_ in SBC if s_["employee_id"] == o38_emp and s_["month"] >= FY))
key("O38", "Stock-Based Compensation / APIC", "6070 / 3000", _o38["month"], "Forfeiture not recorded",
    f"{EMP[o38_emp]['employee_name']} ({EMP[o38_emp]['title']}, {EMP[o38_emp]['department']}) terminated "
    f"{EMP[o38_emp]['termination_date']}; Carta cancelled the unvested options and reversed expense, but the GL never "
    f"recorded the forfeiture and kept booking monthly expense through Oct-2026. SBC overstated by ${o38_amt:,.2f}.",
    o38_amt, "equity_sbc_expense.csv (Carta ASC 718 report) vs GL 6070 by employee/department")

# O57: GL books SBC from an internal cost table; one RSU grant in the table used the prior 409A price
_rsus = [g for g in GRANTS if g["option_type"] == "RSU"]
if _rsus:
    _r = max(_rsus, key=lambda g: g["total_grant_date_fair_value"])
    _prior = [v for v in VALUATIONS_409A if v["effective_from"] <= _r["grant_date"]]
    _old = _prior[-2]["fmv_per_common_share"] if len(_prior) > 1 else _prior[-1]["fmv_per_common_share"]
    for s_ in gl_sbc:
        if s_["grant_id"] == _r["grant_id"]:
            s_["expense"] = r2(s_["expense"] * _old / _r["fmv_409a_at_grant"])
    o57_amt = r2(sum(s_["expense"] for s_ in SBC if s_["grant_id"] == _r["grant_id"] and s_["month"] >= FY)
                 - sum(s_["expense"] for s_ in gl_sbc if s_["grant_id"] == _r["grant_id"] and s_["month"] >= FY))
    key("O57", "Stock-Based Compensation", "6070 / 3000", "2026-10", "Cost table uses wrong 409A for RSU",
        f"RSU grant {_r['grant_id']} ({_r['stakeholder_name']}, {_r['shares_granted']:,} RSUs granted {_r['grant_date']}) is "
        f"valued in the internal SBC cost table at the prior 409A (${_old}) instead of the grant-date 409A "
        f"(${_r['fmv_409a_at_grant']}). GL SBC understated by ${o57_amt:,.2f} vs Carta.", o57_amt,
        "equity_sbc_cost_table.csv vs equity_option_grants.csv / equity_sbc_expense.csv (Carta)")
else:
    o57_amt = 0.0
SBC_COST_TABLE = [dict(s_) for s_ in gl_sbc]
sdf = pd.DataFrame(gl_sbc)
for i in range(N_MONTHS):
    p = ym(mdate(i))
    m = sdf[sdf.month == p].groupby("department_id").expense.sum().round(2)
    m = m[m != 0]
    if len(m):
        post(mend(i), "Manual", [("6070", v, "Carta", d) for d, v in m.items()] + [("3000", -r2(m.sum()), "Carta")],
             f"Stock-based compensation per Carta ASC 718 report {p}", ref=f"SBC-{p}", created_by="s.kim", approved_by="a.garcia")
for x in EXERCISES:
    post(x["exercise_date"], "Manual", [("1000", x["cash_received"], x["employee_name"]), ("3000", -x["cash_received"], x["employee_name"])],
         f"Option exercise {x['grant_id']} {x['shares_exercised']:,} sh @ ${x['exercise_price']}", ref=f"EX-{x['grant_id']}",
         created_by="a.garcia", approved_by="cfo.l.wong", bank={"desc": f"INCOMING WIRE OPTION EXERCISE {x['grant_id']}", "lag": 0})

# ----------------------------------------------------------------------------- prepaids
PREPAID = []

def prepaid(item, vendor, start_i, total, months, exp, gl_amort=None, skip=()):
    b = ap_bill(vendor, mdate(start_i) - timedelta(days=10), total, "1400", item, f"{ym(mdate(start_i))}..{ym(mdate(start_i + months - 1))}")
    base = r2(total / months)
    for k in range(months):
        i = start_i + k
        amt = base if k < months - 1 else r2(total - base * (months - 1))
        PREPAID.append(dict(item=item, vendor=vendor, bill_id=b["bill_id"], term_start=mdate(start_i),
                            term_end=mend(start_i + months - 1), total_cost=total, period=ym(mdate(i)),
                            scheduled_amortization=amt, expense_account=exp))
        if i <= LAST and i not in skip:
            g = gl_amort if gl_amort is not None else amt
            post(mend(i), "Recurring", [(exp, g, vendor), ("1400", -g, vendor)], f"Amortize prepaid {item} {ym(mdate(i))}",
                 ref=f"PPD-{vendor[:4].upper()}-{ym(mdate(i))}", created_by="s.kim", approved_by="a.garcia")

for y in (0, 12, 24):
    prepaid(f"Salesforce Sales Cloud FY{24 + y // 12}", "Salesforce", 2 + y, 48_000.00, 12, "6300")
    prepaid(f"Slack Business+ FY{24 + y // 12}", "Slack", 4 + y, 18_000.00, 12, "6300")
    prepaid(f"General liability insurance FY{24 + y // 12}", "Hartwell Business Insurance", 0 + y, 12_000.00, 12, "6400")
prepaid("NetSuite ERP license 2024-25", "Oracle NetSuite", 6, 54_000.00, 12, "6300")
prepaid("NetSuite ERP license 2025-26", "Oracle NetSuite", 18, 60_000.00, 12, "6300", skip=(19 + SH,))     # O11
prepaid("NetSuite ERP license 2026-27", "Oracle NetSuite", 30, 66_000.00, 12, "6300")
prepaid("D&O insurance policy 2024-25", "Hartwell Business Insurance", 7, 38_000.00, 12, "6400")
prepaid("D&O insurance policy 2025-26", "Hartwell Business Insurance", 19, 41_000.00, 12, "6400", gl_amort=3_300.00)   # O12
prepaid("D&O insurance policy 2026-27", "Hartwell Business Insurance", 31, 44_500.00, 12, "6400")
# Datadog 2026: usage-based commitment drawn down by actual usage (prepayment). GL amortizes it straight-line (O44).
VENDOR_DRAWDOWN = []
ap_bill("Datadog", date(2026, 1, 22), 36_000.00, "1450", "2026 committed-usage plan (drawn down by usage)", "CY2026",
        inv_no="DD-COMMIT-2026")
_dd_left = 36_000.00
_dd_months = list(range(25, N_MONTHS))
for i in _dd_months:
    use = r2(erng.uniform(2_300, 4_400))
    VENDOR_DRAWDOWN.append(dict(vendor="Datadog", usage_month=ym(mdate(i)), beginning_commit=r2(_dd_left), usage=use,
                                ending_commit=r2(_dd_left - use)))
    _dd_left = r2(_dd_left - use)
    post(mend(i), "Recurring", [("6300", 3_000.00, "Datadog"), ("1450", -3_000.00, "Datadog")],
         f"Amortize Datadog prepayment {ym(mdate(i))}", ref=f"PPD-DATA-{ym(mdate(i))}", created_by="s.kim", approved_by="a.garcia")
_o44 = r2((36_000 - 3_000 * len(_dd_months)) - _dd_left)
key("O44", "Prepayments", "1450 / 6300", "2026-10", "Usage prepayment amortized straight-line",
    f"Datadog 2026 commitment is consumed by usage, but the GL amortizes $3,000/month straight-line. Per the vendor "
    f"drawdown report the remaining commitment is ${_dd_left:,.2f} vs ${36_000 - 3_000 * len(_dd_months):,.2f} in the GL "
    f"(difference ${_o44:,.2f}). Book expense from the drawdown report instead.", abs(_o44), "vendor_drawdown_reports.csv vs GL 1450")

# SkyDial telephony credits (prepaid usage, COGS for the contact-center product); Sep statement never received (O45)
SKYDIAL_STMT = []
_bal = 0.0
for i in range(12, N_MONTHS):
    top = 15_000.00 if (i - 12) % 3 == 0 else 0.0
    if top:
        ap_bill("SkyDial Communications", mdate(i) + timedelta(days=4), top, "1450", "Prepaid telephony credits top-up", ym(mdate(i)),
                inv_no=f"SKY-TOP-{ym(mdate(i))}")
    use = r2(erng.uniform(3_600, 5_200))
    beg = _bal
    _bal = r2(_bal + top - use)
    if i != 20 + SH:
        SKYDIAL_STMT.append(dict(vendor="SkyDial Communications", statement_month=ym(mdate(i)), beginning_balance=r2(beg),
                                 top_up=top, usage=use, ending_balance=_bal))
        post(mend(i), "Recurring", [("5007", use, "SkyDial Communications"), ("1450", -use, "SkyDial Communications")],
             f"SkyDial usage per vendor statement {ym(mdate(i))}", ref=f"SKY-USE-{ym(mdate(i))}", created_by="s.kim",
             approved_by="a.garcia")
    else:
        _o45 = use
key("O45", "Prepayments", "1450 / 5007", "2026-07", "Vendor statement gap - missing usage",
    f"SkyDial never sent its Jul-2026 statement, so Jul usage (${_o45:,.2f}) was never booked. The Aug statement's "
    "beginning balance does not equal the Jun ending balance; trace the gap and book the missing usage.", _o45,
    "vendor_statements_skydial.csv roll-forward vs GL 1450")

# CoreWeave: reserved GPU capacity is a fixed-term prepaid (should amortize), but was booked as a prepayment (O42);
# an on-demand burst invoice for Oct-Nov was put in prepaid and never expensed (O43)
cw = ap_bill("CoreWeave", date(2026, 4, 25), 240_000.00, "1450", "Reserved GPU capacity May-2026 to Apr-2027 (12 months)",
             "2026-05..2027-04", inv_no="CW-RES-2026")
for k_ in range(12):
    PREPAID.append(dict(item="CoreWeave reserved GPU capacity", vendor="CoreWeave", bill_id=cw["bill_id"],
                        term_start=date(2026, 5, 1), term_end=date(2027, 4, 30), total_cost=240_000.00,
                        period=ym(mdate(18 + SH + k_)), scheduled_amortization=20_000.00, expense_account="5005"))
cw2 = ap_bill("CoreWeave", date(2026, 8, 3), 36_000.00, "1400", "On-demand burst GPU, service 8/1-9/30/2026", "2026-08..2026-09",
              inv_no="CW-OD-2608")
for k_ in range(2):
    PREPAID.append(dict(item="CoreWeave on-demand burst GPU", vendor="CoreWeave", bill_id=cw2["bill_id"],
                        term_start=date(2026, 8, 1), term_end=date(2026, 9, 30), total_cost=36_000.00,
                        period=ym(mdate(21 + SH + k_)), scheduled_amortization=18_000.00, expense_account="5005"))
key("O42", "Prepayments / Prepaid / COGS", "1450 / 1400 / 5005", "2026-05", "Prepaid booked as prepayment, never amortized",
    "CoreWeave reserved GPU capacity ($240,000, May-26 to Apr-27) is a fixed-term service, not a usage drawdown. It sits "
    "in 1450 Prepayments with no amortization. Reclass to 1400 and amortize $20,000/month to COGS - $120,000 of "
    "May-Oct cost of revenue is missing.", 240_000, "prepaid_schedule.csv vs GL 1450 / 1400; vendor_deposits.csv")
key("O43", "Prepaid Expenses / COGS", "1400 / 5005", "2026-09", "Service period ended - balance remains",
    "CoreWeave on-demand burst invoice ($36,000, service 8/1-9/30/2026) was booked to prepaid and never expensed. "
    "The service end date is before month-end, so the full amount belongs in Aug-Sep cost of revenue.", 36_000,
    "prepaid_schedule.csv (term_end <= period end) vs GL 1400")
key("O11", "Prepaid Expenses", "1400 / 6300", "2026-06", "Missed amortization",
    "Jun-2026 amortization of NetSuite license ($5,000) not recorded; NetSuite 2025-26 term ended 6/30/2026 but $5,000 "
    "remains in prepaid.", 5_000, "prepaid_schedule.csv vs GL 1400")
key("O12", "Prepaid Expenses", "1400 / 6400", "2026-07", "Wrong amortization amount / residual",
    "D&O policy ($41,000, Aug-25 to Jul-26) amortized at $3,300/month instead of $3,416.67. $1,400 residual left in "
    "prepaid after the policy expired.", 1_400, "prepaid_schedule.csv vs GL 1400")

# ----------------------------------------------------------------------------- partner revenue share (edge cases)
# Five partner agreements, each with its own fee rule. Accounting's fee calculation (partner_fee_calculation.csv)
# drives the 5090 / 2150 accruals; planted mistakes in that calculation are O58, O59, O65-O71.
PTR_ELEMENTS = ["Subscription", "Amended Subscription", "Pilot Subscription"]
MERIDIAN_SIGNED = date(2024, 7, 1)
PARTNERS = [
    dict(partner_id="PTR-01", partner_name="Meridian EHR Systems", partner_type="EHR marketplace partner",
         agreement_status="Executed", effective_date="2024-07-01", sunset_date="2026-12-31",
         fee_basis="SaaS subscription revenue recognized in the quarter",
         rate="10% through 2025; phases down by quarter in 2026 (see Rate Schedule) to 2% in Q4-2026, then ends",
         payment_trigger="Revenue recognized", reporting="Quarterly statement from Curiosity",
         eligibility="Existing customers only: first contract start before the 2024-07-01 agreement date. "
                     "Customers added after the agreement date are excluded. Customer must run Meridian EHR."),
    dict(partner_id="PTR-02", partner_name="Bluegrass Health Network", partner_type="Health-system referral partner",
         agreement_status="Executed", effective_date="2024-01-01", sunset_date="",
         fee_basis="SaaS subscription revenue of referred customers, once recognized AND paid by the customer",
         rate="3% flat", payment_trigger="Revenue recognized and customer paid (cumulative cash received >= "
                                         "cumulative revenue recognized); unpaid revenue waits for the cash",
         reporting="Quarterly statement from Curiosity",
         eligibility="Customer must run Meridian EHR (others excluded). New logos: pilots eligible, direct customers "
                     "eligible, pilot conversions not eligible (revenue after the conversion is excluded)."),
    dict(partner_id="PTR-03", partner_name="Lone Star University Health", partner_type="Academic partner",
         agreement_status="Executed", effective_date="2024-01-01", sunset_date="",
         fee_basis="SaaS subscription revenue recognized", rate="5% flat", payment_trigger="Revenue recognized",
         reporting="Quarterly statement from Curiosity",
         eligibility="Only customers on the signed include list (Include List tab)."),
    dict(partner_id="PTR-04", partner_name="Summit Health Records", partner_type="EHR integration partner",
         agreement_status="Executed", effective_date="2024-01-01", sunset_date="",
         fee_basis="SaaS subscription revenue recognized for customers on Summit Health Records", rate="4% flat",
         payment_trigger="Revenue recognized",
         reporting="Curiosity runs the revenue dashboard for Summit-EHR customers and reports recognized revenue in "
                   "the Summit partner portal each quarter; Summit bills off the portal submission",
         eligibility="Customer must run Summit Health Records."),
    dict(partner_id="PTR-05", partner_name="Northfield Clinic", partner_type="Clinical network partner",
         agreement_status="In negotiation - not executed", effective_date="", sunset_date="",
         fee_basis="Proposed: SaaS subscription revenue of referred customers", rate="Proposed 3% (not agreed)",
         payment_trigger="None until the agreement is executed", reporting="n/a",
         eligibility="No fee is owed until the agreement is signed."),
]
PNAME = {p["partner_id"]: p["partner_name"] for p in PARTNERS}

# Meridian phase-out schedule (by calendar quarter)
RATE_SCHED = [("PTR-01", f"{y}-Q{q}", 0.10) for y, q in ((2024, 3), (2024, 4), (2025, 1), (2025, 2), (2025, 3), (2025, 4))] + \
             [("PTR-01", "2026-Q1", 0.08), ("PTR-01", "2026-Q2", 0.06), ("PTR-01", "2026-Q3", 0.04), ("PTR-01", "2026-Q4", 0.02)]
RATE_SCHED += [(pid, f"{y}-Q{q}", r) for pid, r in (("PTR-02", 0.03), ("PTR-03", 0.05), ("PTR-04", 0.04))
               for y in (2024, 2025, 2026) for q in (1, 2, 3, 4)]
RATE_BY = {(p, q): r for p, q, r in RATE_SCHED}

def qtr(period):
    return f"{period[:4]}-Q{(int(period[5:7]) - 1) // 3 + 1}"

_first = {c["customer_id"]: c["first_contract_start"] for c in CUSTOMERS}
_conv = {c["customer_id"] for c in CUSTOMERS if c.get("acquisition_channel") == "Pilot - converted"}

ATTR = []
_inc = 0
for c in CUSTOMERS:
    r_ = erng.random()
    ptr = ""
    if c["ehr_system"] == "Meridian EHR":
        ptr = "PTR-01" if r_ < 0.55 else "PTR-02" if r_ < 0.8 else ""
    elif c["ehr_system"] == "Summit Health Records":
        ptr = "PTR-04" if r_ < 0.6 else ""
    elif c["ehr_system"] == "Other EHR" and r_ < 0.06:
        ptr = "PTR-02"                       # referred by Bluegrass but not on Meridian EHR -> excluded by contract
    elif c["segment"].startswith(("Legal", "Sales")) and r_ < 0.03 and _inc < 12:
        ptr, _inc = "PTR-03", _inc + 1
    ATTR.append(dict(customer_id=c["customer_id"], customer_name=c["customer_name"], ehr_system=c["ehr_system"],
                     acquisition_channel=c.get("acquisition_channel", ""), first_contract_start=c["first_contract_start"],
                     partner_id=ptr))
ATTR_BY = {a["customer_id"]: a for a in ATTR}

# O66: a Bluegrass referral that stopped paying (one of the O47 aged customers, re-tagged as a Meridian-EHR referral)
_o66c = SLOW_PAYER
ATTR_BY[_o66c]["partner_id"] = "PTR-02"
# PTR-05: Northfield referrals (agreement never executed)
_rs = pd.DataFrame(REVSCHED)
_rs = _rs[_rs.element.isin(PTR_ELEMENTS) & (_rs.period <= CUR)]
_has_rev = set(_rs[_rs.period >= FY + "-01"].customer_id)
_q4rev = set(_rs[_rs.period >= "2026-08"].customer_id)
_o71c = [a["customer_id"] for a in ATTR if not a["partner_id"] and a["ehr_system"] == "Other EHR"
         and a["customer_id"] in _q4rev][:4]
for c_ in _o71c:
    ATTR_BY[c_]["partner_id"] = "PTR-05"

# Lone Star include list. O68: one attributed customer is not on the list; O69: one listed customer is left out.
_ls = [a["customer_id"] for a in ATTR if a["partner_id"] == "PTR-03" and a["customer_id"] in _has_rev]
_ls_rev = _rs[_rs.period >= FY + "-01"].groupby("customer_id").amount.sum()
_o68c = _ls[0]
_o69c = max(_ls[1:], key=lambda c_: _ls_rev.get(c_, 0))
INCLUDE_LIST = [dict(partner_id="PTR-03", customer_id=c_, customer_name=CUST_BY_ID[c_], added_to_list="2024-01-01",
                     signed_by_partner=True) for c_ in _ls if c_ != _o68c]
for a in ATTR:
    a["on_partner_include_list"] = a["customer_id"] in {x["customer_id"] for x in INCLUDE_LIST}

# planted Meridian / Bluegrass errors
_o58c = [a["customer_id"] for a in ATTR if a["partner_id"] == "PTR-01" and a["first_contract_start"] >= MERIDIAN_SIGNED
         and a["customer_id"] in _has_rev][:3]                       # added after agreement date
_o59c = [a["customer_id"] for a in ATTR if a["partner_id"] == "PTR-02" and a["ehr_system"] == "Other EHR"
         and a["customer_id"] in _has_rev][:2]                       # not on Meridian EHR
_o67c = [a["customer_id"] for a in ATTR if a["partner_id"] == "PTR-02" and a["ehr_system"] == "Meridian EHR"
         and a["customer_id"] in _conv and a["customer_id"] in _has_rev][:2]   # pilot conversions
# O70: Summit dashboard filter dropped one customer from the Q2/Q3-2026 portal submissions
_o70c = next(a["customer_id"] for a in ATTR if a["partner_id"] == "PTR-04" and a["customer_id"] in
             set(_rs[_rs.period >= "2026-04"].customer_id))

def _correct_ok(cid, pid, el):
    a = ATTR_BY[cid]
    if pid == "PTR-01":
        return a["ehr_system"] == "Meridian EHR" and a["first_contract_start"] < MERIDIAN_SIGNED
    if pid == "PTR-02":
        return a["ehr_system"] == "Meridian EHR" and (cid not in _conv or el == "Pilot Subscription")
    if pid == "PTR-03":
        return a["on_partner_include_list"]
    if pid == "PTR-04":
        return a["ehr_system"] == "Summit Health Records"
    return False

# cash received to date by customer (for the Bluegrass paid trigger)
_rcp = pd.DataFrame(RECEIPTS)
_rcp["period"] = pd.to_datetime(_rcp.receipt_date).dt.strftime("%Y-%m")
_cash_m = _rcp.groupby(["customer_id", "period"]).amount.sum()

PFEE, PFEE_OK = [], []        # booked calculation, and what the agreements actually allow
_periods = [ym(mdate(i)) for i in range(N_MONTHS)]
for (cid, ), g in _rs.groupby(["customer_id"]):
    a = ATTR_BY.get(cid)
    if not a or not a["partner_id"]:
        continue
    pid = a["partner_id"]
    if pid == "PTR-02":                     # monthly, customer level, recognized AND paid
        cum_rev = cum_cash = cum_base = 0.0
        cum_rev_ok = cum_base_ok = 0.0
        for p in _periods:
            gp = g[g.period == p]
            cum_cash += float(_cash_m.get((cid, p), 0.0))
            ok_rev = sum(r.amount for r in gp.itertuples() if _correct_ok(cid, pid, r.element))
            book_rev = gp.amount.sum() if cid in _o59c + _o67c else ok_rev
            cum_rev += book_rev
            cum_rev_ok += ok_rev
            earned = min(cum_rev, cum_cash) if cid != _o66c else cum_rev       # O66 ignores the paid trigger
            base = r2(earned - cum_base); cum_base = r2(earned)
            earned_ok = min(cum_rev_ok, cum_cash)
            base_ok = r2(earned_ok - cum_base_ok); cum_base_ok = r2(earned_ok)
            els = "|".join(sorted(gp.element.unique()))
            if abs(base) > 0.004 or abs(book_rev) > 0.004:
                PFEE.append(dict(period=p, quarter=qtr(p), partner_id=pid, customer_id=cid, customer_name=a["customer_name"],
                                 revenue_elements=els, revenue_recognized=r2(book_rev),
                                 cum_revenue_recognized=r2(cum_rev), cum_cash_received=r2(cum_cash),
                                 fee_base=base, fee_rate=0.03, partner_fee=r2(base * 0.03)))
            if abs(base_ok) > 0.004:
                PFEE_OK.append(dict(period=p, partner_id=pid, customer_id=cid, partner_fee=r2(base_ok * 0.03)))
        continue
    for p, gp in g.groupby("period"):
        q = qtr(p)
        if pid == "PTR-01" and q < "2024-Q3":
            continue                         # agreement starts 2024-07-01
        for r in gp.itertuples():
            ok = _correct_ok(cid, pid, r.element)
            rate_ok = RATE_BY.get((pid, q), 0.0)
            booked = ok or cid in _o58c or cid == _o68c or (cid in _o71c and p >= "2026-08")
            if cid == _o69c or (cid == _o70c and p >= "2026-04"):
                booked = False
            rate = 0.08 if (pid == "PTR-01" and q == "2026-Q2") else 0.03 if pid == "PTR-05" else rate_ok   # O65
            if booked:
                PFEE.append(dict(period=p, quarter=q, partner_id=pid, customer_id=cid, customer_name=a["customer_name"],
                                 revenue_elements=r.element, revenue_recognized=r2(r.amount), cum_revenue_recognized=None,
                                 cum_cash_received=None, fee_base=r2(r.amount), fee_rate=rate,
                                 partner_fee=r2(r.amount * rate)))
            if ok:
                PFEE_OK.append(dict(period=p, partner_id=pid, customer_id=cid, partner_fee=r2(r.amount * rate_ok)))
_pf = pd.DataFrame(PFEE)
_pk = pd.DataFrame(PFEE_OK)

def _fy(df, mask=None):
    d = df[df.period.str.startswith(FY)]
    return float(d[mask(d)].partner_fee.sum()) if mask else float(d.partner_fee.sum())

_e = {
    "O58": _fy(_pf, lambda d: d.customer_id.isin(_o58c)),
    "O59": _fy(_pf, lambda d: d.customer_id.isin(_o59c)),
    "O65": _fy(_pf, lambda d: (d.partner_id == "PTR-01") & (d.quarter == "2026-Q2") & ~d.customer_id.isin(_o58c))
           - _fy(_pk, lambda d: (d.partner_id == "PTR-01") & d.period.between("2026-04", "2026-06")),
    "O66": _fy(_pf, lambda d: d.customer_id == _o66c) - _fy(_pk, lambda d: d.customer_id == _o66c),
    "O67": _fy(_pf, lambda d: d.customer_id.isin(_o67c)) - _fy(_pk, lambda d: d.customer_id.isin(_o67c)),
    "O68": _fy(_pf, lambda d: d.customer_id == _o68c),
    "O69": _fy(_pk, lambda d: d.customer_id == _o69c),
    "O70": _fy(_pk, lambda d: (d.customer_id == _o70c) & (d.period >= "2026-04")),
    "O71": _fy(_pf, lambda d: d.partner_id == "PTR-05"),
}

# Summit portal submissions (built from the booked calculation, so they carry the O70 omission)
PORTAL = []
for q in [f"{y}-Q{n}" for y in (2024, 2025, 2026) for n in (1, 2, 3, 4)][:11]:    # through 2026-Q3
    d = _pf[(_pf.partner_id == "PTR-04") & (_pf.quarter == q)]
    y, n = int(q[:4]), int(q[-1])
    qend = mend((y - 2024) * 12 + n * 3 - 1)
    PORTAL.append(dict(partner_id="PTR-04", quarter=q, customers_reported=int(d.customer_id.nunique()),
                       revenue_reported=r2(d.revenue_recognized.sum()), fee_rate=0.04, fee_due=r2(d.partner_fee.sum()),
                       submitted_on=qend + timedelta(days=20), submitted_by="s.kim",
                       dashboard_filter="ehr_system = 'Summit Health Records' AND partner = PTR-04"
                       + (" AND customer_status = 'Active at quarter start'" if q >= "2026-Q2" else ""),
                       status="Submitted"))

for i in range(N_MONTHS):
    p = ym(mdate(i))
    m = _pf[_pf.period == p].groupby("partner_id").partner_fee.sum().round(2)
    m = m[m.abs() > 0.004]
    if len(m):
        post(mend(i), "Accrual", [("5090", v, PNAME[k]) for k, v in m.items()] + [("2150", -r2(m.sum()), "Partners")],
             f"Partner revenue share accrual {p}", ref=f"PFEE-{p}", created_by="s.kim", approved_by="a.garcia")
    if i % 3 == 2 and i < LAST:     # each partner bills the quarter the month after
        qp = [ym(mdate(j)) for j in range(i - 2, i + 1)]
        q = _pf[_pf.period.isin(qp) & (_pf.partner_id != "PTR-05")].groupby("partner_id").partner_fee.sum().round(2)
        for k, v in q.items():
            if abs(v) > 0.004:
                ap_bill(PNAME[k], mend(i) + timedelta(days=15), v, "2150", f"Revenue share statement {qp[0]}..{qp[-1]}",
                        f"{qp[0]}..{qp[-1]}", inv_no=f"{k}-{qp[-1]}")

_n = lambda cs: ", ".join(CUST_BY_ID[c] for c in cs)
key("O58", "Accrued Partner Fees / COGS", "2150 / 5090", "2026-10", "Partner fee on customers added after the agreement date",
    f"Meridian EHR fees were calculated on {len(_o58c)} customers whose first contract started after the 2024-07-01 "
    f"agreement date ({_n(_o58c)}). Only customers existing at the agreement date are eligible. "
    f"FY2026 YTD overstatement: ${_e['O58']:,.2f}.", _e["O58"],
    "partner_fee_calculation.csv vs partner_agreements.csv + customer_partner_attribution.csv (first_contract_start)")
key("O59", "Accrued Partner Fees / COGS", "2150 / 5090", "2026-10", "Partner fee on excluded customers (not on Meridian EHR)",
    f"Bluegrass Health Network fees include {len(_o59c)} referred customers that do not run Meridian EHR "
    f"({_n(_o59c)}); excluded by the agreement. FY2026 YTD overstatement: ${_e['O59']:,.2f}.", _e["O59"],
    "partner_fee_calculation.csv vs customer_partner_attribution.csv (ehr_system)")
key("O65", "Accrued Partner Fees / COGS", "2150 / 5090", "2026-06", "Phase-out rate not applied",
    "Meridian EHR Q2-2026 fees were calculated at 8% (the Q1 rate). The phase-out schedule steps down to 6% in Q2. "
    f"FY2026 YTD overstatement: ${_e['O65']:,.2f}.", _e["O65"], "partner_fee_calculation.csv (fee_rate) vs partner_rate_schedule.csv")
key("O66", "Accrued Partner Fees / COGS", "2150 / 5090", "2026-10", "Fee accrued before the customer paid",
    f"Bluegrass fee for {CUST_BY_ID[_o66c]} was accrued on all recognized revenue. The customer pays its 2026 invoices "
    "about 170 days late (its May-2026 invoices are still open at period-end and show in AR aging), "
    "and Bluegrass only earns 3% once revenue is recognized AND paid (cum_cash_received < cum_revenue_recognized). "
    f"FY2026 YTD overstatement: ${_e['O66']:,.2f}.", _e["O66"],
    "partner_fee_calculation.csv (cum_cash_received vs cum_revenue_recognized) + ar_receipts.csv")
key("O67", "Accrued Partner Fees / COGS", "2150 / 5090", "2026-10", "Partner fee on pilot conversions",
    f"Bluegrass fees include post-conversion subscription revenue for {len(_o67c)} pilot-conversion customers "
    f"({_n(_o67c)}). New-logo rule: pilots yes, direct yes, pilot conversions no. "
    f"FY2026 YTD overstatement: ${_e['O67']:,.2f}.", _e["O67"],
    "partner_fee_calculation.csv (revenue_elements) vs customer_partner_attribution.csv (acquisition_channel)")
key("O68", "Accrued Partner Fees / COGS", "2150 / 5090", "2026-10", "Fee on customer not on the include list",
    f"Lone Star University Health fees include {CUST_BY_ID[_o68c]}, which is not on the signed include list. "
    f"FY2026 YTD overstatement: ${_e['O68']:,.2f}.", _e["O68"], "partner_fee_calculation.csv vs partner_include_list.csv")
key("O69", "Accrued Partner Fees / COGS", "2150 / 5090", "2026-10", "Include-list customer missing from the calculation",
    f"{CUST_BY_ID[_o69c]} is on the Lone Star include list and had 2026 subscription revenue, but no fee was calculated. "
    f"FY2026 YTD understatement: ${_e['O69']:,.2f}.", _e["O69"],
    "partner_include_list.csv vs partner_fee_calculation.csv + revenue_schedule.csv")
key("O70", "Accrued Partner Fees / COGS", "2150 / 5090", "2026-10", "Portal report missing a customer",
    f"The Summit revenue dashboard filter added in Q2-2026 ('Active at quarter start') dropped {CUST_BY_ID[_o70c]}. "
    "Q2 and Q3 portal submissions and the Apr-Oct accruals understate revenue. "
    f"FY2026 YTD understatement: ${_e['O70']:,.2f}.", _e["O70"],
    "partner_portal_submissions.csv vs revenue_schedule.csv for Summit-EHR customers")
key("O71", "Accrued Partner Fees / COGS", "2150 / 5090", "2026-10", "Fee accrued with no executed agreement",
    f"Aug-Oct 2026 accruals include 3% fees for Northfield Clinic on {len(_o71c)} referred customers. The agreement is still "
    f"in negotiation, so nothing is owed. FY2026 YTD overstatement: ${_e['O71']:,.2f}.", _e["O71"],
    "partner_fee_calculation.csv vs partner_agreements.csv (agreement_status)")

# ----------------------------------------------------------------------------- HQ lease (ASC 842 operating lease)
LEASE_R = 0.07 / 12
LEASE_PAY = [r2(28_000 * 1.03 ** (m // 12)) for m in range(60)]
def _pv(pays):
    return sum(v / (1 + LEASE_R) ** k for k, v in enumerate(pays))
LEASE_PV = r2(_pv(LEASE_PAY))
LEASE_SL = r2(sum(LEASE_PAY) / 60)
post(date(2024, 1, 1), "Manual", [("1850", LEASE_PV, "Mission Bay Office Leasing"), ("2400", -LEASE_PV, "Mission Bay Office Leasing")],
     "Commence HQ operating lease - initial ROU asset / lease liability (ASC 842)", ref="LEASE-001-COMM", created_by="a.garcia",
     approved_by="cfo.l.wong")
LEASE_SCHED = []
_liab, _rou = LEASE_PV, LEASE_PV
for m in range(60):
    pay = LEASE_PAY[m]
    _liab = r2(_liab - pay)
    intr = r2(_liab * LEASE_R)
    _liab = r2(_liab + intr)
    rou_am = r2(LEASE_SL - intr)
    _rou = r2(_rou - rou_am)
    nc = r2(_pv(LEASE_PAY[m + 13:]) / (1 + LEASE_R) ** 12) if m + 13 < 60 else 0.0
    LEASE_SCHED.append(dict(lease_id="LEASE-001", month=ym(mdate(m)), payment=pay, interest_accretion=intr,
                            straight_line_lease_cost=LEASE_SL, rou_amortization=rou_am, lease_liability_end=_liab,
                            rou_asset_end=_rou, noncurrent_liability_end=nc, current_liability_end=r2(_liab - nc)))
    if m <= LAST:
        ap_bill("Mission Bay Office Leasing", mdate(m), pay, "2400", f"Office rent {ym(mdate(m))}", ym(mdate(m)),
                terms=5, pay_date=mdate(m) + timedelta(days=4), inv_no=f"MBOL-{ym(mdate(m))}")
        post(mend(m), "Recurring", [("6500", LEASE_SL, "Mission Bay Office Leasing"), ("2400", -intr, "Mission Bay Office Leasing"),
                                   ("1850", -rou_am, "Mission Bay Office Leasing")],
             f"ASC 842 lease cost {ym(mdate(m))}", ref=f"LEASE-001-{ym(mdate(m))}", created_by="s.kim", approved_by="a.garcia")
_nc24 = LEASE_SCHED[11]["noncurrent_liability_end"]
_nc25 = LEASE_SCHED[23]["noncurrent_liability_end"]
_nc26 = LEASE_SCHED[LAST]["noncurrent_liability_end"]
post(date(2024, 12, 31), "Manual", [("2400", _nc24, "Mission Bay Office Leasing"), ("2700", -_nc24, "Mission Bay Office Leasing")],
     "Reclass noncurrent lease liability 12/31/2024", ref="LEASE-001-RC24", created_by="s.kim", approved_by="a.garcia")
post(date(2025, 12, 31), "Manual", [("2700", r2(_nc24 - _nc25), "Mission Bay Office Leasing"), ("2400", -r2(_nc24 - _nc25), "Mission Bay Office Leasing")],
     "Reclass lease liability noncurrent -> current 12/31/2025", ref="LEASE-001-RC25", created_by="s.kim", approved_by="a.garcia")
key("O60", "Operating Lease Liability", "2400 / 2700", CUR, "Current / noncurrent split not updated",
    f"The current / noncurrent split of the lease liability has not been updated since 12/31/2025 (policy: every quarter-end). "
    f"2700 still shows the 12/31/2025 noncurrent amount (${_nc25:,.2f}); per the lease schedule at 10/31/2026 it should be "
    f"${_nc26:,.2f}. Reclass ${_nc25 - _nc26:,.2f} from noncurrent to current.", _nc25 - _nc26, "lease_schedule.csv vs GL 2400 / 2700")

# ----------------------------------------------------------------------------- rent (now via lease), marketing, bank fees
for i in range(N_MONTHS):
    for _ in range(int(rng.integers(1, 5))):
        v = str(rng.choice(["Pixelridge Digital Ads Agency", "Brightpath Event Productions", "Signal & Story PR Agency", "Adwise Search Marketing Agency"]))
        ap_bill(v, mdate(i) + timedelta(days=int(rng.integers(0, 27))), r2(rng.uniform(2_000, 22_000)), "6700",
                "Marketing services", ym(mdate(i)))
    post(mend(i), "Bank", [("6800", 150.00, "First Harbor Bank"), ("1000", -150.00, "First Harbor Bank")],
         f"Bank analysis fee {ym(mdate(i))}", ref=f"BF-{ym(mdate(i))}", created_by="s.kim",
         bank={"desc": "ACCOUNT ANALYSIS FEE", "lag": 0})
VENDOR_CATS = [  # category, name types, account, departments, median bill
    ("Computer & IT Equipment", ["Computer Supply", "Laptop Outlet", "IT Hardware Depot", "Electronics Wholesale", "Monitor & Peripherals"], "6770", ["340", "110", "120"], 900),
    ("Events & Conferences", ["Event Productions", "Conference Center", "Trade Show Services", "Event Rentals", "Expo Booth Builders"], "6700", ["220", "210"], 6000),
    ("Catering & Meals", ["Catering Co.", "Deli & Catering", "Office Coffee Service", "Bakery", "Lunch Delivery"], "6750", ["335", "210", "230"], 700),
    ("Travel & Lodging", ["Travel Agency", "Airport Shuttle", "Hotel & Suites", "Car Rental", "Business Travel Services"], "6750", ["210", "230", "350", "220"], 1500),
    ("Recruiting & Staffing", ["Recruiting Partners", "Tech Staffing", "Executive Search", "Background Check Services", "Job Board"], "6760", ["330"], 4000),
    ("Training & Education", ["Training Institute", "Coding Bootcamp", "Leadership Coaching", "CPE Seminars", "Language School"], "6760", ["330", "315", "110"], 1200),
    ("Office Supplies & Printing", ["Office Supply", "Print & Copy Center", "Stationery Co.", "Sign & Banner Shop"], "6770", ["335"], 400),
    ("Facilities & Maintenance", ["Janitorial Services", "Plumbing & Repair", "Security Guard Services", "Pest Control", "HVAC Services", "Electricians", "Moving & Storage"], "6780", ["335"], 1200),
    ("Utilities & Telecom", ["Internet & Fiber", "Mobile Wireless", "Electric Utility", "Water Utility"], "6780", ["335", "340"], 1500),
    ("Shipping & Logistics", ["Courier Services", "Freight Lines", "Shipping & Logistics", "Packaging Supply", "Customs Brokers"], "5070", ["360"], 1800),
    ("Marketing Services", ["Video Production", "Branding Studio", "SEO Agency", "Swag & Promo Products", "Photography Studio", "Content Writers"], "6700", ["220"], 3000),
    ("Professional Services", ["CPA Firm", "Tax Advisors", "Valuation Advisors", "HR Consulting", "Translation Services", "Notary Services", "Insurance Brokers"], "6200", ["315", "310", "330"], 3500),
    ("Software Subscriptions", ["Design Software", "Project Management Software", "Password Manager", "Survey Software", "E-signature Software", "Video Conferencing", "Expense Software"], "6300", ["340", "130", "131", "210", "330"], 800),
]
VENDOR_MASTER = []
named = sorted({b["vendor"] for b in BILLS} | {"ADP Payroll Services", "IRS & CA Franchise Tax Board", "First Harbor Bank",
                                            "Brightpath Event Productions", "Apple Business Store",
                                            "Dell Technologies Servers", "Steelcase Office Furniture"})
NAMED_CAT = {"Anthropic": "Cloud & AI Compute", "OpenAI": "Cloud & AI Compute", "Google Cloud": "Cloud & AI Compute",
             "Amazon Web Services": "Cloud & AI Compute", "Baseten": "Cloud & AI Compute", "ADP Payroll Services": "Payroll",
             "IRS & CA Franchise Tax Board": "Taxes", "First Harbor Bank": "Banking"}
for v in named:
    VENDOR_MASTER.append(dict(vendor_name=v, category=NAMED_CAT.get(v, "Key Supplier")))
tail = []
while len(named) + len(tail) < 500:
    ci = int(rng.integers(len(VENDOR_CATS)))
    cat, types, acct, depts, med = VENDOR_CATS[ci]
    nm = f"{rng.choice(PLACES)} {rng.choice(types)}"
    if nm not in named and nm not in [t[0] for t in tail]:
        tail.append((nm, ci))
for nm, ci in tail:
    cat, types, acct, depts, med = VENDOR_CATS[ci]
    VENDOR_MASTER.append(dict(vendor_name=nm, category=cat))
    for _ in range(1 + int(rng.geometric(0.45)) - 1 + (1 if rng.random() < 0.5 else 0)):
        d = mdate(int(rng.integers(0, N_MONTHS))) + timedelta(days=int(rng.integers(0, 27)))
        amt = r2(min(med * rng.lognormal(0, 0.6), med * 6))
        dept = str(rng.choice(depts))
        bill = ap_bill(nm, d, amt, acct, cat.lower(), ym(d), dept=dept)
VENDOR_MASTER = sorted(VENDOR_MASTER, key=lambda x: x["vendor_name"])
# recurring monthly vendors; the current-month bills never arrived and were not accrued (O54)
RECURRING = []
_util = [v["vendor_name"] for v in VENDOR_MASTER if v["category"] == "Utilities & Telecom"][:2]
for v, amt in zip(_util, [2_450.00, 3_180.00]):
    RECURRING.append(dict(vendor=v, expected_monthly_amount=amt, gl_account="6780", department="Workplace & Facilities",
                          billing_day=5, notes="Recurring monthly service - accrue if bill not received by close"))
    for i in range(LAST):
        ap_bill(v, mend(i) + timedelta(days=5), r2(amt * erng.uniform(0.97, 1.03)), "6780", f"Monthly service {ym(mdate(i))}",
                ym(mdate(i)), dept="335", inv_no=f"{v[:3].upper()}-{ym(mdate(i))}")
key("O54", "Accrued Expenses / AP", "2000 / 6780", "2026-10", "Missing bill - no accrual",
    f"Recurring vendors {', '.join(_util)} bill every month, but no Oct-2026 bill was received and nothing was accrued. "
    f"Accrue ~${sum(r['expected_monthly_amount'] for r in RECURRING):,.2f}.",
    sum(r["expected_monthly_amount"] for r in RECURRING), "recurring_vendor_expectations.csv vs ap_bills.csv (service_period 2026-10)")
for n, v in enumerate(VENDOR_MASTER, 1):
    v["vendor_id"] = f"V{n:04d}"
    v["payment_terms"] = "Net 30"

o22 = ap_bill("Brightpath Event Productions", date(2026, 10, 20), 62_000.00, "6700", "Oct-2026 AI Summit sponsorship (event held 10/10)",
              CUR, gl_date=date(2026, 11, 5), pay=False)
key("O22", "Accounts Payable / Marketing", "2000 / 6700", "2026-10", "Cutoff - unrecorded liability",
    "Brightpath Event Productions invoice dated 10/20/2026 for a 10/10 event ($62,000) posted with GL date 11/5/2026. Oct expense "
    "and AP understated; should be accrued.", 62_000, "ap_bills.csv (bill_date Oct-2026 vs gl_posting_date Nov-2026)")
BANK.append(dict(date=END, description="TREASURY MGMT SERVICES ANNUAL FEE", amount=-1_250.00, reference=""))
key("O1", "Cash", "1000 / 6800", "2026-10", "Bank item not in GL",
    "Bank charged a $1,250 annual treasury management fee on 10/31/2026 that was not recorded in the GL.", 1_250,
    "bank_statement.csv vs GL 1000")

# ----------------------------------------------------------------------------- inventory outliers
inv_purchase(sd(2025, 12, 29), "HW-MIC", 600, bill=False)
key("O10", "Inventory", "1300 / 2000", "2026-10", "Received not invoiced",
    f"600 Mic Arrays (${600 * SKUS['HW-MIC'][1]:,.0f}) received 10/29/2026 and in perpetual inventory, but no supplier "
    "bill or GRNI accrual was recorded. Inventory and liabilities understated in GL.", 600 * SKUS["HW-MIC"][1],
    "inventory_movements.csv vs GL 1300")
INV_COUNT = []
for sku, (nm, cost, _) in SKUS.items():
    perp = on_hand[sku]
    phys = perp - 37 if sku == "HW-KIT" else perp
    INV_COUNT.append(dict(count_date=END, sku=sku, description=nm, perpetual_qty=perp, physical_count_qty=phys,
                          unit_cost=cost, counted_by="Warehouse - Oakland 3PL"))
key("O9", "Inventory", "1300 / 5050", "2026-10", "Count shrinkage not booked",
    f"Period-end physical count shows 37 fewer Edge Recorder Kits than perpetual records (${37 * SKUS['HW-KIT'][1]:,.0f} at "
    f"${SKUS['HW-KIT'][1]:,.0f}). Shrinkage not written off.", 37 * SKUS["HW-KIT"][1], "inventory_count_2026-10-31.csv")

# ----------------------------------------------------------------------------- fixed assets
FA = []
def add_asset(d, desc, cls, vendor, cost, life):
    aid = f"{'SRV' if 'Server' in desc else 'FUR' if cls == 'Furniture & Fixtures' else 'CMP'}-{len(FA) + 1:04d}"
    FA.append(dict(asset_id=aid, description=desc, asset_class=cls, vendor=vendor, in_service_date=d, cost=cost,
                   useful_life_months=life, monthly_depreciation=r2(cost / life), disposal_date=None,
                   gl_account="1710" if cls == "Furniture & Fixtures" else "1700"))
    ap_bill(vendor, d, cost, FA[-1]["gl_account"], desc)
    return FA[-1]

add_asset(date(2024, 1, 15), "Office furniture - Mission Bay HQ", "Furniture & Fixtures", "Steelcase Office Furniture", 60_000.00, 84)
for i in range(N_MONTHS):
    n = int(rng.poisson(2.2)) + (6 if i == 0 else 0)
    if n:
        add_asset(mdate(i) + timedelta(days=int(rng.integers(3, 20))), f"MacBook Pro laptops x{n}", "Computer Equipment",
                  "Apple Business Store", r2(2_800 * n), 36)
    if i % 4 == 1:
        add_asset(mdate(i) + timedelta(days=12), "GPU Server - Dell PowerEdge", "Computer Equipment",
                  "Dell Technologies Servers", 45_000.00, 60)
add_asset(sd(2025, 5, 20), "Conference room furniture", "Furniture & Fixtures", "Steelcase Office Furniture", 25_000.00, 84)
dock = add_asset(sd(2025, 4, 9), "USB-C docking stations x5", "Computer Equipment", "Apple Business Store", 1_150.00, 36)
key("O19", "Fixed Assets", "1700", "2026-02", "Capitalization policy violation",
    f"Docking stations {dock['asset_id']} ($1,150) capitalized; below the $2,500 capitalization threshold - should be "
    "expensed.", 1_150, "fixed_asset_register.csv (cost < $2,500)")
srv = next(a for a in FA if "Server" in a["description"])
srv["disposal_date"] = sd(2025, 6, 30)
srv["disposal_proceeds"] = 0.0

# O41: a vendor rebate (credit) from the capex proposal was set up as a negative-cost asset
reb = add_asset(sd(2025, 3, 18), "Dell rebate - GPU servers (vendor credit memo)", "Computer Equipment", "Dell Technologies Servers",
                -4_500.00, 60)
key("O41", "Fixed Assets", "1700 / 1750", "2026-01", "Credit line capitalized as an asset",
    f"A $4,500 Dell vendor rebate in the capex proposal was not filtered out and was set up as asset {reb['asset_id']} with a "
    "negative cost (and negative depreciation). Credit the related servers' cost basis instead.", 4_500,
    "fixed_asset_register.csv (cost < 0); fixed_asset_additions_proposal.csv")

# ----------------------------------------------------------------------------- Ramp card program (edge cases)
RAMP_TX = []
_cat_acct = {"Travel & Lodging": "6750", "Catering & Meals": "6750", "Software Subscriptions": "6300", "Office Supplies & Printing": "6770"}
_merch = {c: [v["vendor_name"] for v in VENDOR_MASTER if v["category"] == c] for c in _cat_acct}
_card_depts = ["210", "230", "350", "220", "110", "120", "330", "315"]
for i in range(N_MONTHS):
    for _ in range(int(erng.integers(25, 45))):
        d = mdate(i) + timedelta(days=int(erng.integers(0, 28)))
        holders = [e for e in EMPLOYEES if e["department_id"] in _card_depts and e["hire_date"] <= d and
                   (e["termination_date"] is None or e["termination_date"] > d)]
        if not holders:
            continue
        h = holders[int(erng.integers(len(holders)))]
        cat = str(erng.choice(list(_cat_acct)))
        amt = r2(min(float(erng.lognormal(np.log(220), 0.8)), 4_000))
        RAMP_TX.append(dict(txn_date=d, cardholder=h["employee_name"], employee_id=h["employee_id"], department_id=h["department_id"],
                            merchant=str(erng.choice(_merch[cat])), category=cat, gl_account=_cat_acct[cat], amount=amt,
                            fund_id=f"FUND-{h['department_id']}-{cat.split()[0].upper()}", sync_status="Synced"))
# planted fund-program cases
_vp = next(e for e in EMPLOYEES if e["department_id"] in ("210", "220"))
_eng = next(e for e in EMPLOYEES if e["department_id"] in ("110", "120"))
_events = [v["vendor_name"] for v in VENDOR_MASTER if v["category"] == "Events & Conferences"][:3]
for d, v, a in zip([sd(2025, 10, 8), sd(2025, 10, 22), sd(2025, 11, 5), sd(2025, 11, 19), sd(2025, 12, 3), sd(2025, 12, 10)],
                   _events * 2, [12_400.0, 9_800.0, 11_600.0, 10_300.0, 8_900.0, 11_200.0]):
    RAMP_TX.append(dict(txn_date=d, cardholder=_vp["employee_name"], employee_id=_vp["employee_id"], department_id="220",
                        merchant=v, category="Events & Conferences", gl_account="6700", amount=a, fund_id="FUND-950", sync_status="Synced"))
_trials = [v["vendor_name"] for v in VENDOR_MASTER if v["category"] == "Software Subscriptions"][3:7]
for v, a in zip(_trials, [9_800.0, 12_400.0, 11_300.0, 13_000.0]):
    RAMP_TX.append(dict(txn_date=sd(2025, 11, 14), cardholder=_eng["employee_name"], employee_id=_eng["employee_id"],
                        department_id=_eng["department_id"], merchant=v, category="Software Subscriptions", gl_account="6300",
                        amount=a, fund_id="FUND-951", sync_status="Synced"))
# O40: laptop bought on a Ramp card and capitalized; refund in Ramp never synced, asset still depreciating
_it = next(e for e in EMPLOYEES if e["department_id"] == "340")
RAMP_TX.append(dict(txn_date=sd(2025, 4, 10), cardholder=_it["employee_name"], employee_id=_it["employee_id"], department_id="340",
                    merchant="Apple Business Store", category="Computer & IT Equipment", gl_account="1700", amount=2_950.00,
                    fund_id="FUND-340-IT", sync_status="Synced"))
RAMP_TX.append(dict(txn_date=sd(2025, 5, 6), cardholder=_it["employee_name"], employee_id=_it["employee_id"], department_id="340",
                    merchant="Apple Business Store", category="Computer & IT Equipment", gl_account="1700", amount=-2_950.00,
                    fund_id="FUND-340-IT", sync_status="Not synced - refund"))
FA.append(dict(asset_id=f"CMP-{len(FA) + 1:04d}", description="MacBook Pro 16 (Ramp card purchase)", asset_class="Computer Equipment",
               vendor="Apple Business Store (Ramp card)", in_service_date=sd(2025, 4, 10), cost=2_950.00, useful_life_months=36,
               monthly_depreciation=r2(2_950 / 36), disposal_date=None, gl_account="1700"))
key("O40", "Fixed Assets / Ramp Card Payable", "1700 / 2010", "2026-03", "Refund not synced - asset still on register",
    f"A $2,950 laptop bought on a Ramp card (asset {FA[-1]['asset_id']}) was returned and refunded on 3/6/2026, but the Ramp "
    "refund never synced to the GL. The asset is still on the register being depreciated and 2010 Ramp Card Payable has "
    "a $2,950 credit that the Ramp statement does not.", 2_950, "ramp_transactions.csv (sync_status) vs GL 2010; fixed_asset_register.csv")
_rt = pd.DataFrame(RAMP_TX)
_rt["week_end"] = _rt.txn_date.map(lambda d: min(d + timedelta(days=(4 - d.weekday()) % 7), mend(midx(d))))
for wk, g in _rt[_rt.sync_status == "Synced"].groupby("week_end"):
    ents = []
    for (a, dpt), v in g.groupby(["gl_account", "department_id"]).amount.sum().round(2).items():
        ents.append((a, v, "Ramp", None if a[0] == "1" else dpt))
    tot = r2(sum(e[1] for e in ents))
    post(wk, "Ramp", ents + [("2010", -tot, "Ramp")], f"Ramp card transactions sync week ending {wk}", ref=f"RAMP-{wk:%Y%m%d}",
         created_by="ramp.integration")
RAMP_STMT = []
_rt["month"] = _rt.txn_date.map(ym)
for i in range(N_MONTHS):
    p = ym(mdate(i))
    g = _rt[_rt.month == p]
    tot = r2(g.amount.sum())
    pay_d = mdate(i + 1) + timedelta(days=4)
    RAMP_STMT.append(dict(statement_month=p, charges=r2(g[g.amount > 0].amount.sum()), credits=r2(g[g.amount < 0].amount.sum()),
                          statement_balance=tot, autopay_date=pay_d))
    if pay_d <= END:
        post(pay_d, "Bank", [("2010", tot, "Ramp"), ("1000", -tot, "Ramp")], f"Ramp statement autopay {p}", ref=f"RAMPPAY-{p}",
             created_by="m.chen", approved_by="a.garcia", bank={"desc": f"RAMP AUTOPAY {p}", "lag": 0})

# funds (Ramp spend programs) and purchase orders
FUNDS = []
for fid, g in _rt.groupby("fund_id"):
    FUNDS.append(dict(fund_id=fid, fund_name=fid, owner=g.cardholder.mode().iat[0], department_id=g.department_id.mode().iat[0],
                      program="Ramp fund", spend_limit=r2(max(5_000, round(g.amount.sum() * 1.2, -3))), spend_to_date=r2(g.amount.sum()),
                      distinct_merchants=g.merchant.nunique(), approved_by="s.kim", requires_po_review="No"))
for f in FUNDS:
    if f["fund_id"] == "FUND-950":
        f.update(fund_name="Q4 field marketing events", spend_limit=68_000.00,
                 notes="Single fund request above the $50K PO threshold")
    if f["fund_id"] == "FUND-951":
        f.update(fund_name="AI tool trials - Engineering", spend_limit=50_000.00,
                 notes="One fund request covering four separate vendor trials / annual subscriptions")
key("O50", "AP / Spend controls", "2010 / 6700", "2026-08", "Fund used instead of PO (> $50K)",
    "FUND-950 'Q4 field marketing events' was approved as a $68,000 Ramp fund. Spend above $50K must go through the PO "
    "process (budget owner, legal and security review). Move it under a PO and review the approval.", 64_200,
    "ramp_funds.csv (spend_limit > 50,000) / ramp_transactions.csv")
key("O51", "AP / Spend controls", "2010 / 6300", "2026-09", "Multiple vendor trials combined in one fund",
    f"FUND-951 combines four separate software vendors ({', '.join(_trials)}) totalling $46,500 in one fund request. Each "
    "is a new vendor relationship that needs a PO with security review.", 46_500,
    "ramp_funds.csv (distinct_merchants) / ramp_transactions.csv")

PURCHASE_ORDERS = []
_b25 = pd.DataFrame(BILLS)
_b25 = _b25[(_b25.gl_posting_date >= FY_START) & (_b25.gl_posting_date <= END)]
_cats = {v["vendor_name"]: v["category"] for v in VENDOR_MASTER}
_po_vendors = _b25[_b25.vendor.map(lambda v: _cats.get(v) in ("Marketing Services", "Professional Services", "Recruiting & Staffing",
                                                             "Events & Conferences", "Key Supplier") and v not in
                                    ("Mission Bay Office Leasing", "Anthropic", "OpenAI", "Google Cloud", "Amazon Web Services",
                                     "Baseten", "Shenzhen Audio Device Manufacturing", "CoreWeave"))]
_spend = _po_vendors.groupby("vendor").amount.sum()
_spend = _spend[_spend >= 20_000].sort_values(ascending=False)
_over = next((v for v in _spend.index if "Agency" in v), _spend.index[0])
for n_, (v, sp) in enumerate(_spend.items(), 1):
    po = f"PO-26{n_:03d}"
    amt = float(round(sp * (0.75 if v == _over else erng.uniform(1.05, 1.3)), -3))
    PURCHASE_ORDERS.append(dict(po_number=po, vendor=v, category=_cats.get(v, ""), description=f"FY{FY} services - {v}",
                                po_amount=amt, created_date=date(2026, 1, 6), status="Open - approved",
                                approval_stage="Approved", days_in_stage=0, billed_to_date=r2(sp), remaining=r2(amt - sp)))
    for b in BILLS:
        if b["vendor"] == v and FY_START <= b["gl_posting_date"] <= END:
            b["po_number"] = po
_ov = next(p_ for p_ in PURCHASE_ORDERS if p_["vendor"] == _over)
key("O53", "AP / PO controls", "2000", "2026-10", "Overbilled PO (renewal / extension)",
    f"{_over} billed ${_ov['billed_to_date']:,.2f} against {_ov['po_number']} for ${_ov['po_amount']:,.2f}; the renewal / "
    f"extension work was billed ${-_ov['remaining']:,.2f} above the PO with no change order.", -_ov["remaining"],
    "purchase_orders.csv (remaining < 0) / ap_bills.csv po_number")
_sec = [v["vendor_name"] for v in VENDOR_MASTER if v["category"] == "Software Subscriptions"][8:11]
for n_, (v, d, stg) in enumerate(zip(_sec + ["Pixelridge Digital Ads Agency", "Northbeam Accounting Systems Consulting"],
                                     [sd(2025, 9, 15), sd(2025, 10, 2), sd(2025, 11, 4), date(2026, 1, 6), date(2026, 1, 6)],
                                     ["Pending security review", "Pending security review", "Pending finance approval",
                                      "Approved", "Approved"]), 1):
    PURCHASE_ORDERS.append(dict(po_number=f"PO-26{900 + n_}", vendor=v, category=_cats.get(v, ""),
                                description="New SaaS vendor" if "Pending" in stg else "Standby services (no work started)",
                                po_amount=float(erng.choice([24_000, 36_000, 48_000])), created_date=d,
                                status="Pending" if "Pending" in stg else "Open - approved", approval_stage=stg,
                                days_in_stage=(END - d).days if "Pending" in stg else 0, billed_to_date=0.0,
                                remaining=None))
for p_ in PURCHASE_ORDERS:
    if p_["remaining"] is None:
        p_["remaining"] = p_["po_amount"]
key("O52", "AP / PO controls", "2000", "2026-10", "Aged / stuck purchase orders",
    "Three POs have been stuck in security or finance approval for 57-108 days, and two POs approved in January 2026 have "
    "had no billing all year. Chase approvals and close or re-scope the stale POs.", 0,
    "purchase_orders.csv (approval_stage, days_in_stage, billed_to_date)")
FA_PROPOSAL = [dict(source="AP", vendor=a["vendor"], date=a["in_service_date"], description=a["description"], amount=a["cost"],
                    proposed_class=a["asset_class"], capitalized="Yes") for a in FA if a["in_service_date"].year == END.year]
FA_PROPOSAL.append(dict(source="Ramp", vendor="Apple Business Store", date=sd(2025, 5, 6),
                        description="Refund - MacBook Pro 16 returned", amount=-2_950.00, proposed_class="Computer Equipment",
                        capitalized="No - refund not synced"))

for i in range(N_MONTHS):
    me = mend(i)
    dep = {}
    for a in FA:
        start = midx(a["in_service_date"])
        if start <= i < start + a["useful_life_months"]:
            dep[a["gl_account"]] = dep.get(a["gl_account"], 0) + a["monthly_depreciation"]
    tot = r2(sum(dep.values()))
    if tot:
        post(me, "Recurring", [("6600", tot, ""), ("1750", -tot, "")], f"Monthly depreciation {ym(me)}",
             ref=f"DEP-{ym(me)}", created_by="s.kim", approved_by="a.garcia")
srv_ad = r2(srv["monthly_depreciation"] * (midx(srv["disposal_date"]) - midx(srv["in_service_date"]) + 1))
key("O20", "Fixed Assets / Accumulated Depreciation", "1700 / 1750 / 6600", "2026-04", "Disposal not recorded",
    f"Server {srv['asset_id']} (cost $45,000) disposed 4/30/2026 per register, but disposal never booked: cost and "
    f"accumulated depreciation still in GL and depreciation continued May-Oct (${srv['monthly_depreciation'] * 6:,.2f}). "
    f"Loss on disposal of ${45_000 - srv_ad:,.2f} not recognized.", 45_000, "fixed_asset_register.csv (disposal_date) vs GL 1700/1750")

# ----------------------------------------------------------------------------- loan receivable
LOAN = []
principal, rate, n = 400_000.00, 0.06, 36
pmt = r2(principal * (rate / 12) / (1 - (1 + rate / 12) ** -n))
post(date(2024, 7, 1), "Manual", [("1600", principal, "Kestrel Labs"), ("1000", -principal, "Kestrel Labs")],
     "Loan to Kestrel Labs (partner) - 36 mo, 6%", ref="LN-0001", created_by="a.garcia", approved_by="cfo.l.wong",
     bank={"desc": "OUTGOING WIRE KESTREL LABS LOAN", "lag": 0})
bal = principal
for k in range(1, n + 1):
    d = date(2024 + (6 + k) // 12, (6 + k) % 12 + 1, 1)
    interest = r2(bal * rate / 12)
    prin = r2(pmt - interest)
    bal = r2(bal - prin)
    LOAN.append(dict(loan_id="LN-0001", borrower="Kestrel Labs", payment_no=k, due_date=d, payment=pmt, interest=interest,
                     principal=prin, ending_principal=bal))
    if d <= END:
        if d == sd(2025, 10, 1):
            post(d, "CashReceipts", [("1000", pmt, "Kestrel Labs"), ("1100", -pmt, "Kestrel Labs")],
                 "Payment received - Kestrel Labs (unapplied)", ref=f"LN-0001-P{k:02d}", created_by="r.patel",
                 bank={"desc": "ACH CREDIT KESTREL LABS", "lag": 0})
            key("O18", "Loan Receivable / Accounts Receivable", "1600 / 1100 / 4100", "2026-08", "Misposting",
                f"Aug-2026 Kestrel Labs loan payment (${pmt:,.2f}: principal ${prin:,.2f}, interest ${interest:,.2f}) "
                "posted to Accounts Receivable as unapplied cash instead of Loan Receivable/Interest Income. Loan GL "
                "exceeds amortization schedule; AR GL has an unexplained credit.", pmt,
                "loan_amortization_schedule.csv vs GL 1600; GL 1100 party 'Kestrel Labs'")
        else:
            post(d, "CashReceipts", [("1000", pmt, "Kestrel Labs"), ("1600", -prin, "Kestrel Labs"), ("4100", -interest, "Kestrel Labs")],
                 f"Loan payment {k} - Kestrel Labs", ref=f"LN-0001-P{k:02d}", created_by="r.patel",
                 bank={"desc": "ACH CREDIT KESTREL LABS", "lag": 0})

# ----------------------------------------------------------------------------- investments
INV_STMT = []
tbills = []
d0, face = date(2024, 2, 1), 3_000_000.00
while d0 <= END:
    r = 0.052 if d0.year == 2024 else 0.043
    cost = r2(face * (1 - r * 182 / 360))
    mat = d0 + timedelta(days=182)
    tbills.append(dict(id=f"TB-{d0:%Y%m}", buy=d0, mat=mat, face=face, cost=cost, rate=r))
    d0 = mat
for tb in tbills:
    post(tb["buy"], "Investments", [("1500", tb["cost"], "Treasury"), ("1000", -tb["cost"], "Treasury")],
         f"Purchase 26-wk T-bill {tb['id']}", ref=tb["id"], created_by="a.garcia", approved_by="cfo.l.wong",
         bank={"desc": f"FED BOOK ENTRY PURCHASE {tb['id']}", "lag": 0})
    disc = tb["face"] - tb["cost"]
    daily = disc / 182
    booked = 0.0
    for i in range(N_MONTHS):
        me = mend(i)
        if tb["buy"] <= me < tb["mat"]:
            target = r2(daily * (me - tb["buy"]).days)
            acc = r2(target - booked)
            if acc and not (i == 22 + SH and tb["buy"].year == 2026):
                post(me, "Investments", [("1500", acc, "Treasury"), ("4100", -acc, "Treasury")],
                     f"T-bill discount accretion {tb['id']} {ym(me)}", ref=f"ACR-{tb['id']}-{ym(me)}", created_by="s.kim",
                     approved_by="a.garcia")
                booked = target
            elif acc:
                key("O15", "Short-term Investments", "1500 / 4100", "2026-09", "Missed accretion",
                    f"Sep-2026 discount accretion on T-bill {tb['id']} (${acc:,.2f}) not recorded. ST investment carrying "
                    "value below broker statement amortized cost; interest income understated.", acc,
                    "investment_statements.csv vs GL 1500")
                booked = target
                tb["o15"] = acc
    if tb["mat"] <= END:
        rest = r2(disc - booked)
        post(tb["mat"], "Investments", [("1500", rest, "Treasury"), ("4100", -rest, "Treasury")],
             f"T-bill accretion to maturity {tb['id']}", ref=f"ACR-{tb['id']}-MAT", created_by="s.kim", approved_by="a.garcia")
        post(tb["mat"], "Investments", [("1000", tb["face"], "Treasury"), ("1500", -tb["face"], "Treasury")],
             f"T-bill maturity {tb['id']}", ref=f"{tb['id']}-MAT", created_by="a.garcia", approved_by="cfo.l.wong",
             bank={"desc": f"FED BOOK ENTRY MATURITY {tb['id']}", "lag": 0})

cd_open, cd_mat = date(2025, 6, 15), date(2027, 6, 15)
post(cd_open, "Investments", [("1800", 2_000_000, "First Harbor Bank"), ("1000", -2_000_000, "First Harbor Bank")],
     "Purchase 24-month CD 4.5%", ref="CD-0001", created_by="a.garcia", approved_by="cfo.l.wong",
     bank={"desc": "TRANSFER TO CD 0001", "lag": 0})
d = date(2025, 7, 15)
while d <= END:
    post(d, "Investments", [("1000", 7_500.00, "First Harbor Bank"), ("4100", -7_500.00, "First Harbor Bank")],
         "CD interest", ref=f"CD-0001-{d:%Y%m}", created_by="s.kim", bank={"desc": "CD INTEREST CREDIT", "lag": 0})
    d = date(d.year + (d.month // 12), d.month % 12 + 1, 15)
post(date(2024, 11, 15), "Investments", [("1800", 500_000, "Lumen Robotics"), ("1000", -500_000, "Lumen Robotics")],
     "Strategic investment - Lumen Robotics Series A preferred", ref="EQI-0001", created_by="a.garcia",
     approved_by="cfo.l.wong", bank={"desc": "OUTGOING WIRE LUMEN ROBOTICS", "lag": 0})
key("O16", "Investments - classification", "1500 / 1800", "2026-10", "Current/non-current classification",
    "$2,000,000 CD matures 6/15/2027 (within 12 months of 10/31/2026) but is still classified as a long-term investment. "
    "Reclass to short-term.", 2_000_000, "investment_statements.csv (maturity_date) vs GL 1800")
key("O17", "Long-term Investments", "1800", "2026-09", "Impairment indicator",
    "Lumen Robotics raised a down round in Sep-2026 implying fair value of $150,000 for our $500,000 stake. No "
    "impairment assessed/recorded (potential $350,000 impairment).", 350_000,
    "investment_statements.csv (fair_value) vs GL 1800")

for i in range(12, N_MONTHS):
    me = mend(i)
    for tb in tbills:
        if tb["buy"] <= me < tb["mat"]:
            amort = r2(tb["cost"] + (tb["face"] - tb["cost"]) / 182 * (me - tb["buy"]).days)
            INV_STMT.append(dict(statement_date=me, custodian="Treasury Direct / First Harbor Securities", holding_id=tb["id"],
                                 description="US Treasury Bill 26-week", purchase_date=tb["buy"], maturity_date=tb["mat"],
                                 face_value=tb["face"], original_cost=tb["cost"], amortized_cost=amort,
                                 fair_value=r2(amort * (1 + rng.uniform(-0.0003, 0.0004)))))
    if me >= cd_open:
      INV_STMT.append(dict(statement_date=me, custodian="First Harbor Bank", holding_id="CD-0001",
                         description="Certificate of Deposit 24-month 4.50%", purchase_date=cd_open, maturity_date=cd_mat,
                         face_value=2_000_000.00, original_cost=2_000_000.00, amortized_cost=2_000_000.00,
                         fair_value=2_000_000.00))
    fv = 150_000.00 if i >= 22 + SH else 500_000.00
    INV_STMT.append(dict(statement_date=me, custodian="Lumen Robotics investor update", holding_id="EQI-0001",
                         description="Lumen Robotics Series A Preferred (no readily determinable FV)",
                         purchase_date=date(2024, 11, 15), maturity_date=None, face_value=None, original_cost=500_000.00,
                         amortized_cost=500_000.00, fair_value=fv))

# ----------------------------------------------------------------------------- income taxes
lines_df = pd.DataFrame(LINES).merge(pd.DataFrame(JES)[["key", "je_date"]], on="key")
lines_df["q"] = lines_df.je_date.map(lambda d: (d.year, (d.month - 1) // 3 + 1))
TAX = []
q_current = {}
for y in (2024, 2025, 2026):
    ytd_pretax, ytd_tax = 0.0, 0.0
    for q in (1, 2, 3, 4):
        if mend((y - 2024) * 12 + q * 3 - 1) > END:
            break
        qd = lines_df[(lines_df.q == (y, q)) & lines_df.account.isin(PL_ACCTS - {"6900", "6910"})]
        pretax = -qd.amount.sum()
        ytd_pretax += pretax
        cur = r2(max(0.0, ytd_pretax) * 0.21 - ytd_tax)
        ytd_tax = r2(ytd_tax + cur)
        book_dep = lines_df[(lines_df.q == (y, q)) & (lines_df.account == "6600")].amount.sum()
        tax_dep = sum(a["cost"] for a in FA if (a["in_service_date"].year, (a["in_service_date"].month - 1) // 3 + 1) == (y, q))
        dfd = r2((tax_dep - book_dep) * 0.21)
        qe = mend((y - 2024) * 12 + q * 3 - 1)
        q_current[(y, q)] = cur
        TAX.append(dict(tax_year=y, quarter=f"Q{q}", quarter_end=qe, pretax_book_income=r2(pretax),
                        ytd_pretax_book_income=r2(ytd_pretax), book_depreciation=r2(book_dep),
                        tax_depreciation_bonus=r2(tax_dep), temporary_difference=r2(tax_dep - book_dep),
                        statutory_rate=0.21, current_tax_expense=cur, deferred_tax_expense=dfd))
        if cur:
            post(qe, "Manual", [("6900", cur, "IRS & CA Franchise Tax Board"), ("2300", -cur, "IRS & CA Franchise Tax Board")], f"Current income tax provision {y} Q{q}",
                 ref=f"TAX-{y}Q{q}", created_by="a.garcia", approved_by="cfo.l.wong")
        if (y, q) == (2026, 3):
            key("O30", "Deferred Income Tax", "2600 / 6910", "2026-10", "Missed entry",
                f"Q3-2026 deferred tax provision (${dfd:,.2f}) per tax_provision workpaper was not booked. DTL in GL does "
                "not agree to workpaper.", abs(dfd), "tax_provision_workpaper.csv vs GL 2600")
        elif dfd:
            post(qe, "Manual", [("6910", dfd, "IRS & CA Franchise Tax Board"), ("2600", -dfd, "IRS & CA Franchise Tax Board")], f"Deferred tax provision {y} Q{q}",
                 ref=f"DTX-{y}Q{q}", created_by="a.garcia", approved_by="cfo.l.wong")

TAX_PAY = []
bal_2024 = r2(sum(q_current[(2024, q)] for q in (1, 2, 3, 4)))
EST_MIN = 25_000.00   # minimum quarterly estimated payment
pays = [(date(2025, 4, 15), r2(bal_2024 + max(q_current[(2025, 1)], EST_MIN)), "2024 balance due + 2025 Q1 estimate"),
        (date(2025, 6, 16), max(q_current[(2025, 1)], EST_MIN), "2025 Q2 estimate"),
        (date(2025, 9, 15), max(q_current[(2025, 2)], EST_MIN), "2025 Q3 estimate"),
        (date(2025, 12, 15), max(q_current[(2025, 3)], EST_MIN), "2025 Q4 estimate")]
_paid25 = sum(a for d_, a, _ in pays if d_.year == 2025)
bal_2025 = r2(max(0.0, sum(q_current[(2025, q)] for q in (1, 2, 3, 4)) - (_paid25 - bal_2024)))
pays += [(date(2026, 4, 15), r2(bal_2025 + max(q_current[(2026, 1)], EST_MIN)), "2025 balance due + 2026 Q1 estimate"),
         (date(2026, 6, 15), max(q_current[(2026, 1)], EST_MIN), "2026 Q2 estimate"),
         (date(2026, 9, 15), max(q_current[(2026, 2)], EST_MIN), "2026 Q3 estimate")]
for d, amt, memo in pays:
    if amt <= 0:
        continue
    acct = "6900" if (d.year, d.month) == (2026, 9) else "2300"
    post(d, "Manual", [(acct, amt, "IRS & CA Franchise Tax Board"), ("1000", -amt, "IRS & CA Franchise Tax Board")], f"Estimated tax payment - {memo}",
         ref=f"TAXPMT-{d:%Y%m%d}", created_by="a.garcia", approved_by="cfo.l.wong",
         bank={"desc": "IRS USATAXPYMT", "lag": 0})
    TAX_PAY.append(dict(payment_date=d, jurisdiction="Federal + CA (combined)", amount=amt, description=memo))
    if (d.year, d.month) == (2026, 9):
        key("O29", "Income Tax Payable", "2300 / 6900", "2026-09", "Misclassification",
            f"9/15/2026 estimated tax payment (${amt:,.2f}) debited to Current Tax Expense instead of Income Tax Payable. "
            "Payable overstated; tax expense overstated.", amt, "tax_payments.csv vs GL 2300")

# ----------------------------------------------------------------------------- finalize ledger
je = pd.DataFrame(JES)
ln = pd.DataFrame(LINES).merge(je, on="key")
ln = ln.sort_values(["je_date", "key", "line_no"]).reset_index(drop=True)
order = ln.drop_duplicates("key")[["key", "je_date"]].reset_index(drop=True)
order["je_id"] = [f"JE-{d:%Y%m}-{i + 1:05d}" for i, d in enumerate(order.je_date)]
ln = ln.merge(order[["key", "je_id"]], on="key")

def _dept(r):
    d = r.department_id
    if d == "NONE":
        return None
    if isinstance(d, str):
        return d
    if r.account[0] in "56" and r.account not in ("6900", "6910"):
        return default_dept(r.account, r.party)
    return None
ln["department_id"] = ln.apply(_dept, axis=1)

rows = []
for r in ln.to_dict("records"):
    if r["account"] in COMPUTE_SPLIT and not isinstance(r["department_id"], str):
        parts = COMPUTE_SPLIT[r["account"]]
        done = 0.0
        for n_, (d, f) in enumerate(parts):
            amt = r2(r["amount"] - done) if n_ == len(parts) - 1 else r2(r["amount"] * f)
            done = r2(done + amt)
            rows.append({**r, "amount": amt, "department_id": d})
    else:
        rows.append(r)
ln = pd.DataFrame(rows)
ln["line_no"] = ln.groupby("key").cumcount() + 1

EXPORT_START = date(2025, 1, 1)    # GL export: FY2025 (prior closed year) + FY2026 YTD
hist = ln[ln.je_date < EXPORT_START]
ob = hist.groupby("account").amount.sum().round(2)
re_amt = ob[ob.index.isin(PL_ACCTS)].sum()
ob = ob[~ob.index.isin(PL_ACCTS)]
ob["3100"] = ob.get("3100", 0) + re_amt
ob = ob[ob.round(2) != 0]
# opening balances by party for subledger accounts (AR, unbilled, AP, accruals, deferred revenue), lump-sum otherwise
SUBLEDGER_ACCTS = {"1100", "1200", "1400", "1450", "1600", "2000", "2010", "2100", "2115", "2120", "2130", "2150", "2200", "2250", "2350"}
hb = hist[hist.account.isin(SUBLEDGER_ACCTS)].groupby(["account", "party"]).amount.sum().round(2)
ob_parts = [(a, p, v) for (a, p), v in hb.items() if v != 0]
ob_parts += [(a, "", v) for a, v in ob.items() if a not in SUBLEDGER_ACCTS]
ob_parts.sort()
ob_rows = [dict(je_id="JE-OB-20241231", line_no=k + 1, je_date=date(2024, 12, 31), account=a, amount=r2(v), party=p,
                source="Opening Balance", memo="FY2025 opening balances (FY2024 P&L closed to retained earnings)",
                reference="OB-2024", created_by="a.garcia", approved_by="cfo.l.wong",
                created_at=datetime(2025, 1, 2, 9, 0)) for k, (a, p, v) in enumerate(ob_parts)]
assert abs(sum(r["amount"] for r in ob_rows)) < 0.01
fy = ln[(ln.je_date >= EXPORT_START) & (ln.je_date <= END)]
out = pd.concat([pd.DataFrame(ob_rows), fy], ignore_index=True)
out["period"] = out.je_date.map(ym)
out.loc[out.je_id == "JE-OB-20241231", "period"] = "2024-12"
out["account_name"] = out.account.map(ACCT_NAME)
out["department"] = out.department_id.map(DEPT_NAME)
out["product_name"] = out.product_id.map({k: v["product_name"] for k, v in PROD.items()})
out["department_category"] = out.department_id.map(DEPT_CAT)
out["debit"] = out.amount.where(out.amount > 0, 0).round(2)
out["credit"] = (-out.amount).where(out.amount < 0, 0).round(2)
out = out[["je_id", "line_no", "je_date", "period", "source", "account", "account_name", "debit", "credit", "department_id",
           "department", "department_category", "product_id", "product_name", "party", "memo", "reference", "created_by", "approved_by", "created_at"]]
assert abs(out.debit.sum() - out.credit.sum()) < 0.01

# trial balance by month
TB = []
running = {a: 0.0 for a, *_ in COA}
for a, v in ob.items():
    running[a] = v
for i in range(12, N_MONTHS):
    p = ym(mdate(i))
    m = out[out.period == p]
    if i == 24:     # close FY2025 P&L into retained earnings
        running["3100"] = r2(running["3100"] + sum(running[a] for a, _, _, st, _ in COA if st == "PL"))
        for a, _, _, st, _ in COA:
            if st == "PL":
                running[a] = 0.0
    for a, nm, typ, st, nb in COA:
        beg = running[a] if not (st == "PL" and i == 12) else 0.0
        if st == "PL" and i == 12:
            running[a] = 0.0
        dr = m[m.account == a].debit.sum()
        cr = m[m.account == a].credit.sum()
        end_ = r2(beg + dr - cr)
        TB.append(dict(period=p, account=a, account_name=nm, account_type=typ, statement=st, normal_balance=nb,
                       beginning_balance=r2(beg), debits=r2(dr), credits=r2(cr), ending_balance=end_))
        running[a] = end_
tb = pd.DataFrame(TB)
assert (tb.groupby("period").ending_balance.sum().abs() < 0.05).all()

# bank statement (Jan-2025 .. mid-Nov-2026)
bk = pd.DataFrame(BANK).sort_values(["date", "amount"], ascending=[True, False]).reset_index(drop=True)
open_bank = r2(bk[bk.date < EXPORT_START].amount.sum())
bs = bk[(bk.date >= EXPORT_START) & (bk.date <= END + timedelta(days=15))].copy()
bs["running_balance"] = (open_bank + bs.amount.cumsum()).round(2)
bs.insert(0, "bank_txn_id", [f"BT-{i + 1:06d}" for i in range(len(bs))])
bs = bs.rename(columns={"date": "posted_date"})
bank_bal = [dict(statement_month="2024-12", ending_balance=open_bank)]
bkd = pd.DataFrame(BANK_DEP).sort_values(["date", "amount"], ascending=[True, False]).reset_index(drop=True)
bkd.insert(0, "bank_txn_id", [f"BD-{i + 1:05d}" for i in range(len(bkd))])
bkd["running_balance"] = bkd.amount.cumsum().round(2)
for i in range(12, N_MONTHS):
    bank_bal.append(dict(statement_month=ym(mdate(i)), ending_balance=r2(bk[bk.date <= mend(i)].amount.sum())))
assert min(b["ending_balance"] for b in bank_bal) > 0

# ----------------------------------------------------------------------------- write files
def w(df, name, folder=DATA):
    pd.DataFrame(df).to_csv(os.path.join(folder, name), index=False)

w(pd.DataFrame(COA, columns=["account", "account_name", "account_type", "statement", "normal_balance"]), "chart_of_accounts.csv")
w(out, "journal_entries.csv")
w(tb, "trial_balance_monthly.csv")
w(bs[["bank_txn_id", "posted_date", "description", "amount", "reference", "running_balance"]], "bank_statement.csv")
w(bank_bal, "bank_statement_month_end_balances.csv")
w(CUSTOMERS, "customers.csv")
for c in CONTRACTS:
    ot = c["order_type"]
    c["new_logo_flag"] = ot.startswith("Pilot") or ot == "New - Direct"
    c["new_customer_flag"] = ot.startswith("Pilot") or ot in ("New - Direct", "New - Pilot conversion")
w(CONTRACTS, "contracts.csv")
w(PRODUCTS, "products.csv")
w(pd.DataFrame(PLAN.values()), "price_book.csv")
w(USAGE_STMT, "usage_statements.csv")
w(ARR_MOVES, "arr_movements.csv")
w(AMENDMENTS, "contract_amendments.csv")
w(pd.DataFrame(BILLING).sort_values(["contract_id", "invoice_date"]), "billing_schedule.csv")
w(DEPOSITS, "customer_deposits.csv")
w(bkd.rename(columns={"date": "posted_date"}), "bank_statement_customer_deposits.csv")
w(RESEARCH_GRANTS, "research_grants.csv")
w(VENDOR_DRAWDOWN, "vendor_drawdown_reports.csv")
w(SKYDIAL_STMT, "vendor_statements_skydial.csv")
w(pd.DataFrame(RAMP_TX).sort_values("txn_date"), "ramp_transactions.csv")
w(RAMP_STMT, "ramp_statements.csv")
w(FUNDS, "ramp_funds.csv")
w(PURCHASE_ORDERS, "purchase_orders.csv")
w(RECURRING, "recurring_vendor_expectations.csv")
w(BEN_INV, "benefit_provider_invoices.csv")
w(BEN_CENSUS, "benefit_census.csv")
w(WA_FILINGS, "wa_payroll_tax_filings.csv")
w(PARTNERS, "partner_agreements.csv")
w(ATTR, "customer_partner_attribution.csv")
w(PFEE, "partner_fee_calculation.csv")
w([dict(partner_id=p, quarter=q, contract_rate=r) for p, q, r in RATE_SCHED], "partner_rate_schedule.csv")
w(INCLUDE_LIST, "partner_include_list.csv")
w(PORTAL, "partner_portal_submissions.csv")
w([dict(lease_id="LEASE-001", lessor="Mission Bay Office Leasing", premises="HQ - 4th floor, Mission Bay, San Francisco",
        classification="Operating lease (ASC 842)", commencement_date=date(2024, 1, 1), term_months=60,
        base_monthly_rent=28_000.00, annual_escalation=0.03, payment_timing="Monthly in advance",
        incremental_borrowing_rate=0.07, initial_lease_liability=LEASE_PV, initial_rou_asset=LEASE_PV,
        straight_line_monthly_cost=LEASE_SL)], "lease_terms.csv")
w(LEASE_SCHED, "lease_schedule.csv")
w(TAX_RETURNS, "sales_tax_returns.csv")
w(FA_PROPOSAL, "fixed_asset_additions_proposal.csv")
w(SBC_COST_TABLE, "equity_sbc_cost_table.csv")
w(pd.DataFrame(EMPLOYEES), "employees.csv")
w(PAYROLL_EMP, "payroll_register_by_employee.csv")
w(PAYROLL_RATES, "payroll_tax_benefit_rates.csv")
w(pd.DataFrame([dict(department_id=d, title=t, level=l, base_salary_midpoint=b, salary_band_min=r2(b * 0.85),
                     salary_band_max=r2(b * 1.15), new_hire_option_grant=g) for d, ts in TITLES.items() for t, l, b, g in ts]),
  "salary_bands.csv")
w(SHARE_CLASSES, "equity_share_classes.csv")
w(STAKEHOLDERS, "equity_stakeholders.csv")
w(GRANTS, "equity_option_grants.csv")
w(VEST_SCHED, "equity_vesting_schedule.csv")
w(VALUATIONS_409A, "equity_409a_valuations.csv")
w(BS_RATES, "equity_black_scholes_assumptions.csv")
w(SBC, "equity_sbc_expense.csv")
w(EXERCISES, "equity_exercises.csv")
w(pd.DataFrame(TEMPLATES).drop(columns="_hw_kind"), "contract_templates.csv")
w(CLINES, "contract_lines.csv")
w(pd.DataFrame(INV_LINES).sort_values(["invoice_id", "line_no"]), "ar_invoice_lines.csv")
w(SHIPMENTS, "hardware_shipments.csv")
w(pd.DataFrame(VENDOR_MASTER)[["vendor_id", "vendor_name", "category", "payment_terms"]], "vendors.csv")
arcols = ["invoice_id", "customer_id", "customer_name", "doc_type", "invoice_date", "payment_terms", "due_date", "amount", "contract_id",
          "service_start", "service_end"]
w(pd.DataFrame(INVOICES)[arcols].sort_values(["invoice_date", "invoice_id"]), "ar_invoices.csv")
w(RECEIPTS, "ar_receipts.csv")
w(rs, "revenue_schedule.csv")
w(UNBILLED, "unbilled_schedule.csv")
w(pd.DataFrame(BILLS), "ap_bills.csv")
w(COMPUTE_USAGE, "compute_usage.csv")
w(GCP_STMT, "gcp_commitment_statement.csv")
w(VENDOR_DEPOSITS, "vendor_deposits.csv")
w(LEGAL_EST, "legal_fee_estimates.csv")
w(TIMESHEETS, "consulting_timesheets.csv")
w(PAYROLL, "payroll_register.csv")
w(PREPAID, "prepaid_schedule.csv")
w(pd.DataFrame(FA), "fixed_asset_register.csv")
w(LOAN, "loan_amortization_schedule.csv")
w(INV_STMT, "investment_statements.csv")
w(pd.DataFrame(INV_MOVES).sort_values("date"), "inventory_movements.csv")
w(INV_COUNT, "inventory_count_2026-10-31.csv")
w(TAX, "tax_provision_workpaper.csv")
w(TAX_PAY, "tax_payments.csv")
w(pd.DataFrame([dict(department_id=d, department_name=n, department_category=c, parent_category=c,
                     netsuite_fullname=f"{c} : {n}") for d, n, c, _ in DEPTS]), "departments.csv")
kdf = pd.DataFrame(KEYROWS)
kdf["n"] = kdf.outlier_id.str[1:].astype(int)
w(kdf.sort_values("n").drop(columns="n"), "answer_key.csv", KEY)

print(f"JE lines Jan-2025..{CUR}: {len(out):,}  | JEs: {out.je_id.nunique():,}")
print(f"Outliers planted: {len(kdf)}")
dec = tb[tb.period == CUR].set_index("account").ending_balance
for y_, p_ in (("2025", "2025-12"), (FY + " YTD", CUR)):
    pl = tb[(tb.statement == "PL") & (tb.period == p_)].set_index("account").ending_balance
    print(f"FY{y_} revenue:", f"{-pl[pl.index.str.startswith('40')].sum():,.0f}", " net income:", f"{-pl.sum():,.0f}")
print(f"{CUR} cash GL:", f"{dec['1000']:,.2f}", " bank:", f"{bank_bal[-1]['ending_balance']:,.2f}")

# ----------------------------------------------------------------------------- NetSuite-style export
NS = os.path.join(OUTDIR, "netsuite")
os.makedirs(NS, exist_ok=True)
NS_TYPE = {"1000": "Bank", "1010": "Bank", "1850": "OthAsset", "2010": "CredCard", "2700": "LongTermLiab",
           "4090": "Income", "1100": "AcctRec", "1200": "UnbilledRec", "1700": "FixedAsset", "1710": "FixedAsset",
           "1750": "FixedAsset", "1800": "OthAsset", "2000": "AcctPay", "2200": "DeferRevenue", "2600": "LongTermLiab",
           "3000": "Equity", "3100": "Equity", "4100": "OthIncome", "6900": "OthExpense", "6910": "OthExpense"}

def ns_type(a):
    if a in NS_TYPE:
        return NS_TYPE[a]
    return {"1": "OthCurrAsset", "2": "OthCurrLiab", "4": "Income", "5": "COGS", "6": "Expense"}[a[0]]

acct_id = {a: 100 + n for n, (a, *_) in enumerate(COA)}
ns_account = pd.DataFrame([dict(id=acct_id[a], acctnumber=a, accountsearchdisplayname=nm, fullname=f"{a} {nm}",
                                accttype=ns_type(a), isinactive="F") for a, nm, *_ in COA])
dept_id = {d: 10 + n for n, (d, *_) in enumerate(DEPTS)}
cats = sorted({c for _, _, c, _ in DEPTS})
cat_id = {c: 1 + n for n, c in enumerate(cats)}
ns_department = pd.DataFrame(
    [dict(id=cat_id[c], name=c, fullname=c, parent=None, isinactive="F") for c in cats] +
    [dict(id=dept_id[d], name=n, fullname=f"{c} : {n}", parent=cat_id[c], isinactive="F") for d, n, c, _ in DEPTS])

periods = [dict(id=1, periodname="FY 2025", startdate=date(2025, 1, 1), enddate=date(2025, 12, 31), isyear="T", isquarter="F",
                isposting="F", parent=None, closed="T"),
           dict(id=2, periodname="FY 2026", startdate=date(2026, 1, 1), enddate=date(2026, 12, 31), isyear="T", isquarter="F",
                isposting="F", parent=None, closed="F")]
for q in range(8):
    if mdate(12 + 3 * q) > END:
        break
    periods.append(dict(id=10 + q, periodname=f"Q{q % 4 + 1} {2025 + q // 4}", startdate=mdate(12 + 3 * q), enddate=mend(14 + 3 * q),
                        isyear="F", isquarter="T", isposting="F", parent=1 + q // 4, closed="T" if mend(14 + 3 * q) < END else "F"))
periods.append(dict(id=100, periodname="Dec 2024", startdate=date(2024, 12, 1), enddate=date(2024, 12, 31), isyear="F",
                    isquarter="F", isposting="T", parent=None, closed="T"))
for i in range(12, N_MONTHS):
    periods.append(dict(id=101 + i - 12, periodname=mdate(i).strftime("%b %Y"), startdate=mdate(i), enddate=mend(i),
                        isyear="F", isquarter="F", isposting="T", parent=10 + (i - 12) // 3, closed="T" if i < LAST else "F"))
ns_period = pd.DataFrame(periods)
period_id = {"2024-12": 100, **{ym(mdate(i)): 101 + i - 12 for i in range(12, N_MONTHS)}}

# entities: customers, vendors, employees (users)
cust = pd.DataFrame(CUSTOMERS)
cust_id = {n: 1000 + k for k, n in enumerate(cust.customer_name)}
master = [v["vendor_name"] for v in VENDOR_MASTER]
other_parties = sorted(set(out.party.dropna()) - set(cust_id) - set(master) - {""})   # Treasury, investees, borrower...
vend_cat = {v["vendor_name"]: v["category"] for v in VENDOR_MASTER}
vend_id = {n: 5000 + k for k, n in enumerate(master + other_parties)}
users = sorted(set(out.created_by.dropna()) | set(out.approved_by.dropna()) - {""})
emp_id = {u: 9000 + k for k, u in enumerate(users)}
ns_customer = pd.DataFrame([dict(id=cust_id[r.customer_name], entityid=r.customer_id, companyname=r.customer_name,
                                 terms="Net 30", subsidiary=1) for r in cust.itertuples()])
vend_code = {v["vendor_name"]: v["vendor_id"] for v in VENDOR_MASTER}
ns_vendor = pd.DataFrame([dict(id=v, entityid=vend_code.get(n, f"OTH-{v}"), companyname=n,
                               category=vend_cat.get(n, "Other counterparty"), subsidiary=1) for n, v in vend_id.items()])
ns_employee = pd.DataFrame([dict(id=v, entityid=u, isinactive="F") for u, v in emp_id.items()])
ent_id = {**cust_id, **vend_id}
ns_entity = pd.DataFrame([dict(id=v, entityid=n, type="Customer" if v < 5000 else "Vendor") for n, v in ent_id.items()] +
                         [dict(id=v, entityid=u, type="Employee") for u, v in emp_id.items()])
class_id = {p["product_id"]: n + 1 for n, p in enumerate(PRODUCTS)}
ns_classification = pd.DataFrame([dict(id=class_id[p["product_id"]], name=p["product_name"],
                                       fullname=f"{p['product_type']} : {p['product_name']}", isinactive="F")
                                  for p in PRODUCTS])
ns_subsidiary = pd.DataFrame([dict(id=1, name="Curiosity AI, Inc.", country="US", currency="USD", fiscalcalendar="Calendar")])

TTYPE = {"Billing": "CustInvc", "Inventory": "ItemShip", "CashReceipts": "CustPymt", "AP": "VendBill",
         "AP Payment": "VendPymt"}
CONTROL = {"CustInvc": "1100", "CustPymt": "1100", "VendBill": "2000", "VendPymt": "2000"}
tx_rows, tl_rows, tal_rows = [], [], []
for n, (jid, g) in enumerate(out.groupby("je_id", sort=False)):
    h = g.iloc[0]
    t = TTYPE.get(h.source, "Journal")
    if t == "CustPymt" and str(h.reference).startswith("LN-"):
        t = "Deposit"
    tid = 200000 + n
    party = next((p for p in g.party if isinstance(p, str) and p), None)
    tx_rows.append(dict(id=tid, tranid=jid if t == "Journal" else h.reference, type=t, trandate=h.je_date,
                        postingperiod=period_id[h.period], entity=ent_id.get(party) if t != "Journal" else None,
                        memo=h.memo, subsidiary=1, currency="USD", createdby=emp_id.get(h.created_by),
                        custbody_approved_by=emp_id.get(h.approved_by) if isinstance(h.approved_by, str) and h.approved_by else None,
                        createddate=h.created_at, custbody_source_system=h.source, externalid=jid))
    for k, r in enumerate(g.itertuples()):
        amt = r2(r.debit - r.credit)
        tl_rows.append(dict(transaction=tid, id=k, linesequencenumber=k,
                            mainline="T" if CONTROL.get(t) == r.account else "F",
                            entity=ent_id.get(r.party) if isinstance(r.party, str) else None,
                            department=dept_id.get(r.department_id) if isinstance(r.department_id, str) else None,
                            **{"class": class_id.get(r.product_id) if isinstance(r.product_id, str) else None},
                            subsidiary=1, memo=r.memo, netamount=amt))
        tal_rows.append(dict(transaction=tid, transactionline=k, accountingbook=1, account=acct_id[r.account],
                             debit=r.debit if r.debit else None, credit=r.credit if r.credit else None, amount=amt,
                             netamount=amt, posting="T"))
for name, df in [("account", ns_account), ("department", ns_department), ("classification", ns_classification), ("accountingperiod", ns_period),
                 ("subsidiary", ns_subsidiary), ("entity", ns_entity), ("customer", ns_customer), ("vendor", ns_vendor),
                 ("employee", ns_employee), ("transaction", pd.DataFrame(tx_rows)),
                 ("transactionline", pd.DataFrame(tl_rows)), ("transactionaccountingline", pd.DataFrame(tal_rows))]:
    for c in ("entity", "custbody_approved_by", "department", "class", "parent", "createdby"):
        if c in df.columns:
            df[c] = df[c].astype("Int64")
    df.to_csv(os.path.join(NS, f"{name}.csv"), index=False)
print(f"NetSuite export: {len(tx_rows):,} transactions, {len(tal_rows):,} accounting lines")
