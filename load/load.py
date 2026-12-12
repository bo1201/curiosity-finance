#!/usr/bin/env python3
"""Load data/<schema>/<table>.csv into a warehouse, one schema per source system (see load/sources.py).

  python load/load.py                      # local DuckDB file: warehouse/curiosity.duckdb
  python load/load.py --target motherduck  # MotherDuck database md:curiosity   (needs MOTHERDUCK_TOKEN)
  python load/load.py --target snowflake   # Snowflake (needs SNOWFLAKE_ACCOUNT / _USER / _PASSWORD / _ROLE / _WAREHOUSE / _DATABASE)

Every run drops and reloads the tables, so it is safe to re-run after regenerating the data.
"""
import argparse
import os
import re
import sys
import time

import pandas as pd

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
sys.path.insert(0, HERE)
from sources import SOURCES, TEXT_COLUMNS  # noqa: E402

DATE_RE = re.compile(r"^\d{4}-\d{2}-\d{2}$")
TS_RE = re.compile(r"^\d{4}-\d{2}-\d{2}[ T]\d{2}:\d{2}(:\d{2})?$")


def tables():
    for schema, spec in SOURCES.items():
        for t in spec["tables"]:
            yield schema, t, os.path.join(ROOT, "data", schema, t + ".csv")


def read(path):
    """Read a CSV with stable types: account-like columns as text, ISO dates as dates, timestamps as timestamps."""
    df = pd.read_csv(path, dtype={c: str for c in TEXT_COLUMNS}, keep_default_na=True)
    for c in df.columns:
        if c not in TEXT_COLUMNS and (df[c].dtype == object or pd.api.types.is_string_dtype(df[c])):
            s = df[c].dropna().astype(str)
            if len(s) and s.map(lambda v: bool(DATE_RE.match(v))).all():
                df[c] = pd.to_datetime(df[c]).dt.date
            elif len(s) and s.map(lambda v: bool(TS_RE.match(v))).all():
                df[c] = pd.to_datetime(df[c])
    return df


EDGE = os.path.join(ROOT, "edge_cases")
ENTITIES = os.path.join(ROOT, "entities")
US_IC = os.path.join(ENTITIES, "us_parent")          # the US parent's intercompany activity (generated with the subsidiaries)
LAYERS = [US_IC, EDGE]
ENTITY_TABLES = ["entities", "fx_rates", "chart_of_accounts_local", "trial_balance_monthly", "ic_schedule", "ic_fixed_assets"]   # what each provider delivers


def layer_rows(t):
    """Rows for table t from every layer on top of the base data (US intercompany, edge cases)."""
    frames = [read(os.path.join(d, t + ".csv")) for d in LAYERS if os.path.exists(os.path.join(d, t + ".csv"))]
    return pd.concat(frames, ignore_index=True) if frames else None


def adjust_tb(tb, je):
    """Roll edge-case journal lines into the trial balance: the line's period (debits / credits / ending) and later
    periods (beginning / ending) - balance sheet accounts for every later period, P&L accounts within the fiscal year."""
    tb = tb.copy()
    for _, l in je.iterrows():
        d, c = float(l.debit or 0), float(l.credit or 0)
        acct, per = str(l.account), str(l.period)
        rows = tb.account == acct
        if not rows.any():
            if acct not in NEW_ACCOUNTS:
                continue
            name, typ, stmt, normal = NEW_ACCOUNTS[acct]
            add = pd.DataFrame([{"period": p, "account": acct, "account_name": name, "account_type": typ, "statement": stmt,
                                 "normal_balance": normal, "beginning_balance": 0.0, "debits": 0.0, "credits": 0.0,
                                 "ending_balance": 0.0} for p in sorted(tb.period.unique())])
            tb = pd.concat([tb, add.reindex(columns=tb.columns)], ignore_index=True)
            rows = tb.account == acct
        tb.loc[rows & (tb.period == per), "debits"] += d
        tb.loc[rows & (tb.period == per), "credits"] += c
        tb.loc[rows & (tb.period == per), "ending_balance"] += d - c
        later = rows & (tb.period > per)
        if tb.loc[rows, "statement"].iloc[0] == "PL":
            # P&L is year to date; in later fiscal years it sits in retained earnings (year-end close)
            re_later = (tb.account == "3100") & (tb.period.str[:4] > per[:4])
            tb.loc[re_later, "beginning_balance"] += d - c
            tb.loc[re_later, "ending_balance"] += d - c
            later &= tb.period.str[:4] == per[:4]
        tb.loc[later, "beginning_balance"] += d - c
        tb.loc[later, "ending_balance"] += d - c
    return tb


NEW_ACCOUNTS = {}
_coa = os.path.join(US_IC, "chart_of_accounts.csv")
if os.path.exists(_coa):
    for _, r in pd.read_csv(_coa, dtype=str).iterrows():
        NEW_ACCOUNTS[r.account] = (r.account_name, r.account_type, r.statement, r.normal_balance)


def with_edge_cases(t, df):
    """Append the layers (entities/us_parent, edge_cases) to table t and keep the trial balance and month-end bank
    balances in step with the GL and bank activity they add."""
    extra = layer_rows(t)
    if extra is not None:
        df = pd.concat([df, extra.reindex(columns=df.columns)], ignore_index=True)
    je = layer_rows("journal_entries")
    if t == "trial_balance_monthly" and je is not None:
        df = adjust_tb(df, je)
    bank = layer_rows("bank_statement")
    if t == "bank_statement_month_end_balances" and bank is not None:
        # added bank activity rolls into every later month-end balance
        df = df.copy()
        for _, b in bank.iterrows():
            df.loc[df.statement_month >= str(b.posted_date)[:7], "ending_balance"] += float(b.amount)
    return df


def entity_tables():
    """The subsidiaries' books (entities/*.csv) load into schema 'entities'."""
    for t in ENTITY_TABLES:
        yield "entities", t, os.path.join(ENTITIES, t + ".csv")


def load_duckdb(target):
    import duckdb
    import pyarrow as pa
    if target == "motherduck":
        if not os.environ.get("MOTHERDUCK_TOKEN"):
            sys.exit("Set MOTHERDUCK_TOKEN (MotherDuck > Settings > Access tokens).")
        db = os.environ.get("MOTHERDUCK_DATABASE", "curiosity")
        boot = duckdb.connect("md:")
        boot.execute(f"CREATE DATABASE IF NOT EXISTS {db}")
        boot.close()
        con = duckdb.connect(f"md:{db}")
    else:
        os.makedirs(os.path.join(ROOT, "warehouse"), exist_ok=True)
        con = duckdb.connect(os.environ.get("DUCKDB_PATH", os.path.join(ROOT, "warehouse", "curiosity.duckdb")))
    for schema, t, path in tables():
        con.execute(f"CREATE SCHEMA IF NOT EXISTS {schema}")
        df = with_edge_cases(t, read(path))
        arrow_tbl = pa.Table.from_pandas(df, preserve_index=False)   # python dates -> DATE, timestamps -> TIMESTAMP
        con.register("df_view", arrow_tbl)
        con.execute(f"CREATE OR REPLACE TABLE {schema}.{t} AS SELECT * FROM df_view")
        con.unregister("df_view")
        print(f"{schema + '.' + t:<55} {len(df):>8,} rows")
    con.execute("CREATE SCHEMA IF NOT EXISTS entities")
    for schema, t, path in entity_tables():
        df = pd.read_csv(path, dtype={c: str for c in ("local_account", "global_account", "tb_due")})
        for c in ("document_date", "incorporated", "acquisition_date"):
            if c in df.columns:
                df[c] = pd.to_datetime(df[c]).dt.date
        con.register("df_view", pa.Table.from_pandas(df, preserve_index=False))
        con.execute(f"CREATE OR REPLACE TABLE {schema}.{t} AS SELECT * FROM df_view")
        con.unregister("df_view")
        print(f"{schema + '.' + t:<55} {len(df):>8,} rows")
    con.close()


def load_snowflake():
    import snowflake.connector
    from snowflake.connector.pandas_tools import write_pandas
    need = ["SNOWFLAKE_ACCOUNT", "SNOWFLAKE_USER", "SNOWFLAKE_PASSWORD"]
    if any(not os.environ.get(v) for v in need):
        sys.exit(f"Set {', '.join(need)} (and optionally SNOWFLAKE_ROLE / _WAREHOUSE / _DATABASE).")
    db = os.environ.get("SNOWFLAKE_DATABASE", "CURIOSITY")
    wh = os.environ.get("SNOWFLAKE_WAREHOUSE", "COMPUTE_WH")
    con = snowflake.connector.connect(account=os.environ["SNOWFLAKE_ACCOUNT"], user=os.environ["SNOWFLAKE_USER"],
                                      password=os.environ["SNOWFLAKE_PASSWORD"],
                                      role=os.environ.get("SNOWFLAKE_ROLE", "ACCOUNTADMIN"), warehouse=wh)
    cur = con.cursor()
    cur.execute(f"CREATE DATABASE IF NOT EXISTS {db}")
    cur.execute(f"USE DATABASE {db}")
    for schema, t, path in tables():
        cur.execute(f"CREATE SCHEMA IF NOT EXISTS {schema.upper()}")
        df = with_edge_cases(t, read(path))
        df.columns = [c.upper() for c in df.columns]
        cur.execute(f"DROP TABLE IF EXISTS {schema.upper()}.{t.upper()}")
        ok, _, n, _ = write_pandas(con, df, t.upper(), database=db, schema=schema.upper(), auto_create_table=True,
                                   quote_identifiers=False, use_logical_type=True)
        print(f"{schema + '.' + t:<55} {n:>8,} rows")
    cur.execute("CREATE SCHEMA IF NOT EXISTS ENTITIES")
    for schema, t, path in entity_tables():
        df = pd.read_csv(path, dtype={c: str for c in ("local_account", "global_account", "tb_due")})
        for c in ("document_date", "incorporated", "acquisition_date"):
            if c in df.columns:
                df[c] = pd.to_datetime(df[c]).dt.date
        df.columns = [c.upper() for c in df.columns]
        cur.execute(f"DROP TABLE IF EXISTS ENTITIES.{t.upper()}")
        ok, _, n, _ = write_pandas(con, df, t.upper(), database=db, schema="ENTITIES", auto_create_table=True,
                                   quote_identifiers=False, use_logical_type=True)
        print(f"{schema + '.' + t:<55} {n:>8,} rows")
    con.close()


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("--target", choices=["duckdb", "motherduck", "snowflake"], default="duckdb")
    a = ap.parse_args()
    t0 = time.time()
    load_snowflake() if a.target == "snowflake" else load_duckdb(a.target)
    print(f"done in {time.time() - t0:.0f}s")
