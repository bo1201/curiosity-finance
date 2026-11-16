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
        df = read(path)
        arrow_tbl = pa.Table.from_pandas(df, preserve_index=False)   # python dates -> DATE, timestamps -> TIMESTAMP
        con.register("df_view", arrow_tbl)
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
        df = read(path)
        df.columns = [c.upper() for c in df.columns]
        cur.execute(f"DROP TABLE IF EXISTS {schema.upper()}.{t.upper()}")
        ok, _, n, _ = write_pandas(con, df, t.upper(), database=db, schema=schema.upper(), auto_create_table=True,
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
