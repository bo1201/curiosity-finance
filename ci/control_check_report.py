#!/usr/bin/env python3
"""Turn dbt's run_results.json into a close report: one line per control check with its exception count.

Writes Markdown to stdout and, inside GitHub Actions, to the job summary ($GITHUB_STEP_SUMMARY).
Exit code is 0 unless a model or test errored (exceptions found by a control check are expected - they are the work).
"""
import csv
import json
import os
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
rr = json.load(open(os.path.join(ROOT, "dbt", "target", "run_results.json")))
catalog = {r["check_id"]: r for r in csv.DictReader(open(os.path.join(ROOT, "data", "close_support", "control_checks_catalog.csv")))}

checks, errors, models = [], [], 0
for r in rr["results"]:
    uid = r["unique_id"]
    if r["status"] == "error":
        errors.append((uid, (r.get("message") or "")[:200]))
    if uid.startswith("model."):
        models += 1
    if uid.startswith("test.") and ".cc_" in uid:
        name = uid.split(".")[-1]                       # cc_ap_01 / cc_i_01_2
        parts = name[3:].split("_")
        cid = f"{parts[0].upper()}-{parts[1]}"
        checks.append((cid, name, int(r.get("failures") or 0), r["status"]))

agg = {}
for cid, name, n, st in checks:
    agg.setdefault(cid, [0, st])[0] += n
close = os.environ.get("CLOSE_DATE", "2026-10-31")
lines = [f"## Close control checks - {close}", "",
         f"{sum(1 for v in agg.values() if v[0])} of {len(agg)} checks have exceptions · {models} models built · "
         f"{len(errors)} errors", "",
         "| Check | Account | Control | Exceptions |", "|---|---|---|---:|"]
for cid in sorted(agg, key=lambda c: (c.split("-")[0], int(c.split("-")[1]))):
    c = catalog.get(cid, {})
    n = agg[cid][0]
    lines.append(f"| {cid} | {c.get('account', '')} | {c.get('control', '')} | {'**' + str(n) + '**' if n else '0'} |")
lines += ["", "Exception rows are stored in the `control_check_results` schema (one table per check, e.g. "
          "`select * from control_check_results.cc_a_01`)."]
if errors:
    lines += ["", "### Errors", *[f"- `{u}`: {m}" for u, m in errors]]
md = "\n".join(lines)
print(md)
if os.environ.get("GITHUB_STEP_SUMMARY"):
    open(os.environ["GITHUB_STEP_SUMMARY"], "a").write(md + "\n")
sys.exit(1 if errors else 0)
