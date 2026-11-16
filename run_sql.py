#!/usr/bin/env python3
"""Run a .sql file against the warehouse and print every result set.

  python run_sql.py sql/09_control_checks.sql                 # local warehouse/curiosity.duckdb
  python run_sql.py sql/09_control_checks.sql --target motherduck
"""
import argparse
import os
import re

import duckdb

ROOT = os.path.dirname(os.path.abspath(__file__))
ap = argparse.ArgumentParser()
ap.add_argument("file")
ap.add_argument("--target", choices=["duckdb", "motherduck"], default="duckdb")
a = ap.parse_args()
db = f"md:{os.environ.get('MOTHERDUCK_DATABASE', 'curiosity')}" if a.target == "motherduck" else \
    os.environ.get("DUCKDB_PATH", os.path.join(ROOT, "warehouse", "curiosity.duckdb"))
con = duckdb.connect(db, read_only=a.target == "duckdb")
text = open(a.file).read()
for stmt in [s for s in text.split(";") if s.strip()]:
    title = next((l.strip("- ").strip() for l in stmt.splitlines() if l.startswith("--")), "")
    code = "\n".join(l for l in stmt.splitlines() if not l.strip().startswith("--")).strip()
    if not code:
        continue
    df = con.sql(code).df()
    print(f"\n=== {title}  ({len(df)} rows)")
    print(df.to_string(index=False, max_rows=40) if len(df) else "(no exceptions)")
