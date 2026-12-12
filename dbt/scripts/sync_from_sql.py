#!/usr/bin/env python3
"""Keep dbt in step with the rest of the repo.

1. models/sources/_sources.yml  <- load/sources.py (one dbt source per source-system schema)
2. tests/control_checks/*.sql   <- sql/09_control_checks.sql (one singular test per check, dates driven by var('close_date'))

Run after you add a table to load/sources.py or a check to sql/09_control_checks.sql:
    python dbt/scripts/sync_from_sql.py
"""
import os
import re
import shutil
import sys

DBT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
ROOT = os.path.dirname(DBT)
sys.path.insert(0, os.path.join(ROOT, "load"))
from sources import SOURCES  # noqa: E402

# ---------------------------------------------------------------- sources
lines = ["version: 2", "", "sources:"]
for schema, spec in SOURCES.items():
    lines += [f"  - name: {schema}", f"    schema: {schema}", f"    description: \"{spec['_desc']}\"", "    tables:"]
    lines += [f"      - name: {t}" for t in spec["tables"]]
# international subsidiaries (entities/*.csv, loaded by load/load.py into schema 'entities'; table names overlap NetSuite's,
# so they are not in load/sources.py)
lines += ["  - name: entities", "    schema: entities",
          "    description: \"International subsidiaries (Canada, India, Europe): local books kept by outside accounting providers, FX rates\"",
          "    tables:"] + [f"      - name: {t}" for t in ("entities", "fx_rates", "chart_of_accounts_local", "trial_balance_monthly",
                                                          "ic_schedule", "ic_fixed_assets")]
open(os.path.join(DBT, "models", "sources", "_sources.yml"), "w").write("\n".join(lines) + "\n")

# ---------------------------------------------------------------- control checks -> singular tests
DATE_SUBS = [  # literal in sql/09 (written for the Oct-2026 close) -> close-date-driven jinja
    (r"DATE '2026-10-31'", "DATE '{{ close_date() }}'"),
    (r"DATE '2027-10-31'", "DATE '{{ date_plus_months(12) }}'"),
    (r"DATE '2026-01-01'", "DATE '{{ fy_start() }}'"),
    (r"'2026-10'", "'{{ close_period() }}'"),
    (r"'2026-01'", "'{{ fy_start_period() }}'"),
    (r"'2026-08'", "'{{ period_minus(2) }}'"),
    (r"'2026-07'", "'{{ period_minus(3) }}'"),
    (r"LIKE '2026%'", "LIKE '{{ fy_year() }}%'"),
]
# extra literals used by sql/10_added_controls.sql (prior month, prior fiscal year, 12 months back)
DATE_SUBS_10 = [
    (r"DATE '2026-10-01'", "DATE '{{ close_period() }}-01'"),
    (r"DATE '2026-09-30'", "DATE '{{ date_plus_months(-1) }}'"),
    (r"DATE '2025-10-31'", "DATE '{{ date_plus_months(-12) }}'"),
    (r"DATE '2025-12-31'", "DATE '{{ prior_fy_end() }}'"),
    (r"DATE '2025-01-01'", "DATE '{{ prior_fy_start() }}'"),
    (r"'2025-12'", "'{{ prior_fy_end_period() }}'"),
    (r"'2025-01'", "'{{ prior_fy_start_period() }}'"),
    (r"TIMESTAMP '2026-01-15 00:00:00'", "TIMESTAMP '{{ fy_year() }}-01-15 00:00:00'"),
    (r"-2026-09'", "-{{ period_minus(1) }}'"),
    (r"'2026-09'", "'{{ period_minus(1) }}'"),
]
out_dir = os.path.join(DBT, "tests", "control_checks")
shutil.rmtree(out_dir, ignore_errors=True)
os.makedirs(out_dir)
last_id, seen, n = None, {}, 0
statements = []
for sql_file, extra in (("09_control_checks.sql", []), ("10_added_controls.sql", DATE_SUBS_10)):
    path = os.path.join(ROOT, "sql", sql_file)
    if os.path.exists(path):
        statements += [(stmt, sql_file, extra) for stmt in open(path).read().split(";")]
for stmt, sql_file, extra in statements:
    lines_ = stmt.splitlines()
    head = next((l for l in lines_ if re.match(r"--\s*[A-Z]{1,2}-\d\d", l)), None)
    code = "\n".join(l for l in lines_ if not l.strip().startswith("--")).strip()
    if not code:
        continue
    if head:
        cid = re.match(r"--\s*([A-Z]{1,2}-\d\d)", head).group(1)
        title = re.sub(r"^--\s*[A-Z]{1,2}-\d\d\s*", "", head).strip()
        last_id = cid
    else:
        cid, title = last_id, "(continued)"
    seen[cid] = seen.get(cid, 0) + 1
    suffix = "" if seen[cid] == 1 else f"_{seen[cid]}"
    for a, b in extra + DATE_SUBS:
        code = code.replace(a, b)
    code = re.sub(r"\b(raw_netsuite|netsuite_reports|raw_\w+|close_support|entities)\.(\w+)\b",
                  lambda m: "{{ source('%s', '%s') }}" % (m.group(1), m.group(2)), code)
    area = cid.split("-")[0].lower()
    fname = f"cc_{cid.lower().replace('-', '_')}{suffix}.sql"
    body = (f"-- {cid}{suffix.replace('_', ' part ')}  {title}\n"
            f"-- Returns one row per exception. Generated from sql/{sql_file} by dbt/scripts/sync_from_sql.py\n"
            f"{{{{ config(tags=['control_check', '{area}']) }}}}\n\n{code}\n")
    open(os.path.join(out_dir, fname), "w").write(body)
    n += 1
print(f"sources: {sum(len(s['tables']) for s in SOURCES.values())} tables in {len(SOURCES)} schemas | control-check tests: {n}")
