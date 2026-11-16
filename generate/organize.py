#!/usr/bin/env python3
"""File the generator's raw output (generate/_out) into data/<schema>/<table>.csv, one folder per source system."""
import os
import shutil
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(ROOT, "load"))
from sources import SOURCES  # noqa: E402

OUT = os.path.join(ROOT, "generate", "_out")
missing, placed = [], 0
for schema, spec in SOURCES.items():
    os.makedirs(os.path.join(ROOT, "data", schema), exist_ok=True)
    src_dir = os.path.join(OUT, spec.get("_dir", "data"))
    for t in spec["tables"]:
        fname = t.replace("inventory_count_2026_10_31", "inventory_count_2026-10-31") + ".csv"
        src = os.path.join(src_dir, fname)
        dst = os.path.join(ROOT, "data", schema, t + ".csv")
        if os.path.exists(src):
            shutil.copyfile(src, dst)
            placed += 1
        elif not os.path.exists(dst):          # maintained by hand (e.g. control_checks_catalog) - must already exist
            missing.append(f"{schema}.{t}")
generated = {f for d in ("data", "netsuite") if os.path.isdir(os.path.join(OUT, d)) for f in os.listdir(os.path.join(OUT, d))}
known = {t.replace("inventory_count_2026_10_31", "inventory_count_2026-10-31") + ".csv" for s in SOURCES.values() for t in s["tables"]}
unmapped = sorted(generated - known)
print(f"placed {placed} tables into data/<schema>/")
if missing or unmapped:
    sys.exit(f"missing: {missing}  unmapped generator files: {unmapped}")
