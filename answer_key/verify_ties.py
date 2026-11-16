#!/usr/bin/env python3
"""Integrity test for the dataset: every planted problem must show up as exactly its answer-key amount in the
reference reconciliations (answer_key/solution_checks.py), and every other difference must be zero. Prints ALL TIE."""
import os
import re
import subprocess
import sys

import pandas as pd

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
os.chdir(ROOT)
sys.path.insert(0, os.path.join(ROOT, "load"))
from paths import csv  # noqa: E402

out = subprocess.run([sys.executable, "answer_key/solution_checks.py"], capture_output=True, text=True)
if out.returncode:
    print(out.stderr); sys.exit(1)
rows = {}
for line in out.stdout.splitlines()[1:]:
    nums = re.findall(r"-?\d+\.\d+", line)
    if len(nums) >= 3:
        rows[line.split()[0]] = float(nums[2])
k = pd.read_csv("answer_key/answer_key.csv").set_index("outlier_id").amount
dd = pd.read_csv(csv("vendor_drawdown_reports"))
o44 = (36_000 - 3_000 * len(dd)) - dd.ending_commit.iloc[-1]
tr = pd.read_csv(csv("sales_tax_returns"))
tw = pd.read_csv(csv("tax_provision_workpaper"))
o30 = float(tw[(tw.tax_year == 2026) & (tw.quarter == "Q3")].deferred_tax_expense.iloc[0])
exp = {"1000": -k.O2 + 1250 + k.O39, "1010": 0, "1100": 15000 - k.O18 - k.O64, "1200": k.O8, "2250": -k.O64,
       "1300": -k.O10, "1400": k.O11 + k.O12 + k.O43 - 120_000, "1450": k.O13 - 75000 + 240_000 + o44 + k.O45,
       "1500": -k.O15, "1700+1710": 45000, "1850": 0, "2400": -k.O60, "2700": k.O60, "2000": -k.O2, "2010": k.O40,
       "2100": -k.O23, "2110": 0, "2115": -k.O56, "2120": k.O25 + k.O34, "2200": -(k.O28 + k.O36 + k.O37), "1250": 0,
       "2350": k.O62, "2300": k.O29, "2600": -o30, "4000": k.O28, "4020": k.O37, "4030": k.O36, "4040": 0,
       "4010": k.O8, "6070": k.O38 - k.O57, "5090": k.O58 + k.O59 + k.O65 + k.O66 + k.O67 + k.O68 + k.O71 - k.O69 - k.O70, "1800": 0}
bad = 0
for a, e in exp.items():
    g = rows.get(a)
    ok = g is not None and abs(g - e) < 0.10
    bad += not ok
    if not ok:
        print("MISMATCH", a, "got", g, "expected", round(e, 2))
print("2130 got", rows.get("2130"), "(O27 - O26 + estimate variance)")
print("ALL TIE" if not bad else f"{bad} mismatches")
sys.exit(1 if bad else 0)
