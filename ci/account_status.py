#!/usr/bin/env python3
"""Markdown status for one reconciliation (or the P&L / all accounts) - posted to each GitHub Actions job summary.

    python ci/account_status.py --only "1100 AR"
"""
import argparse
import os
import sys

import duckdb

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from build_close_workbook import BS, FULL, GROUPS, PL, RECONS, ROOT  # noqa: E402


def money(x):
    return f"{x:,.2f}" if x is not None else ""


ap = argparse.ArgumentParser()
ap.add_argument("--only", default=FULL)
ap.add_argument("--db", default=os.path.join(ROOT, "warehouse", "curiosity.duckdb"))
a = ap.parse_args()
con = duckdb.connect(a.db, read_only=True)
out = [f"## {a.only}", ""]

if a.only == PL:
    flux = con.sql("select account, account_name, current_month, prior_month, mom_change from recon.pl_flux where flux_flag <> '' order by account").fetchall()
    tie = con.sql("select account, account_name, gl_activity, source_activity, difference from recon.pl_tieout where status = 'Investigate' order by account").fetchall()
    out += [f"**{len(flux)}** accounts to explain (flux over 25% and $25K) · **{len(tie)}** tie-outs to investigate", "",
            "| Tie-out | GL | Source | Difference |", "|---|---:|---:|---:|"]
    out += [f"| {r[0]} {r[1]} | {money(r[2])} | {money(r[3])} | {money(r[4])} |" for r in tie]
else:
    models = [m for m, tab in RECONS if a.only in (FULL, BS, tab) or tab in GROUPS.get(a.only, [])]
    accts = sorted({r[0] for m in models for r in con.sql(f"select distinct account from recon.{m}").fetchall()})
    rows = con.sql(f"""select account, account_name, gl_balance, balance_per_source, reconciling_items, unexplained, status
                       from recon.recon_status where account in ({','.join("'" + x + "'" for x in accts)}) order by account""").fetchall()
    out += ["| Account | GL | Source | Reconciling items | Unexplained | Status |", "|---|---:|---:|---:|---:|---|"]
    out += [f"| {r[0]} {r[1]} | {money(r[2])} | {money(r[3])} | {money(r[4])} | {money(r[5])} | {r[6]} |" for r in rows]
    if a.only not in (FULL, BS):
        items = []
        for m in models:
            items += con.sql(f"select account, item_type, key, amount from recon.{m} where section = 'ITEM' order by abs(amount) desc limit 15").fetchall()
        if items:
            out += ["", "**Reconciling items**", "", "| Account | Item | Key | Amount |", "|---|---|---|---:|"]
            out += [f"| {r[0]} | {r[1]} | {r[2]} | {money(r[3])} |" for r in items]
print("\n".join(out) + "\n")
