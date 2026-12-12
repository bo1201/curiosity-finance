# curiosity-finance

A practice finance data stack for **Curiosity AI, Inc.**, a fictional AI company that runs on NetSuite.
It has 500 employees, $142M revenue in FY2026 to date, and is closing **October 2026**.
The data is set up the way a real accounting team works with it: NetSuite and the other finance systems
land in a warehouse, a dbt project builds the reconciliations and runs the close control checks, and GitHub
Actions runs the close on every push.

```
 Source systems (data/<schema>/*.csv)            Warehouse                          dbt (dbt/)
 ───────────────────────────────────────        ─────────────────────────          ──────────────────────────────
 raw_netsuite       NetSuite replica  ──┐                                          marts   gl_detail, trial_balance_close,
 netsuite_reports   GL, TB, AR, AP,     │       DuckDB (local file)                        gl_balance_by_party
                    schedules           │  ──▶  MotherDuck (hosted DuckDB)   ──▶   recon   recon_1000_cash (worked example),
 raw_salesforce     contracts, ARR      │       Snowflake                                  recon_status (close board)
 raw_ramp / raw_payroll / raw_carta     │       one schema per source              tests   56 control checks → exceptions in
 raw_bank / raw_vendor_portals          │                                                  control_check_results.*
 raw_partners / raw_product             │
 close_support      lease, tax, counts ─┘                                          GitHub Actions: close.yml on every push
```

Supporting documents (contracts, Carta export, partner agreements, the close folder) live in Google Drive under
**Curiosity AI, Inc. (practice company) → Finance Data Room**.

## Quick start (VS Code)

```bash
git clone <your repo> && cd curiosity-finance
python -m venv .venv && source .venv/bin/activate      # Windows: .venv\Scripts\activate
pip install -r requirements.txt

python load/load.py                    # CSVs -> warehouse/curiosity.duckdb, one schema per source system
cd dbt && dbt build --profiles-dir .   # models + 56 control checks (warnings = exceptions found)
cd .. && python ci/control_check_report.py     # close report: exceptions by check
```

Or with `make`: `make install`, then `make all`.

Open the recommended VS Code extensions when prompted (`.vscode/extensions.json`): Python, dbt Power User,
SQLTools with the DuckDB driver (a connection to `warehouse/curiosity.duckdb` is already configured), and GitHub Actions.

Query anything:

```sql
select * from recon.recon_1000_cash;                       -- worked example: GL vs bank with reconciling items
select * from recon.recon_status;                          -- close board, one row per balance sheet account
select * from control_check_results.cc_a_01;               -- AR aging exceptions (> 90 / > 120 days)
select * from raw_netsuite.transactionaccountingline limit 10;
```

Or run the starter SQL: `python run_sql.py sql/09_control_checks.sql`.

## What's in the repo

```
data/<schema>/*.csv        87 tables, filed by source system (see load/sources.py for the map)
load/sources.py            table -> schema map (single source of truth for the loaders and dbt)
load/load.py               load to --target duckdb | motherduck | snowflake
dbt/                       dbt project: sources, marts, recon models, control-check tests, close-date macros
  scripts/sync_from_sql.py regenerates dbt sources + tests from load/sources.py and sql/09_control_checks.sql
sql/                       starter queries 01-09 (schema-qualified, run on DuckDB or Snowflake)
ci/control_check_report.py close report (also posted to the GitHub Actions run summary)
.github/workflows/         close.yml (every push) and deploy.yml (manual: MotherDuck or Snowflake)
generate/                  the deterministic data generator, Google Drive package builder, close-folder builder
answer_key/                SPOILERS - planted problems, reference reconciliations, verify_ties.py
docs/DATASET.md            the company, products, contracts, policies, data dictionary
```

## The close

* **Periods:** books run Jan-2024 to Oct-2026. FY2025 is closed. FY2026 is open, and **10/31/2026 is the close
  you are reconciling**.
* **The close date is a dbt variable.** `dbt build --vars "{close_date: '2026-09-30'}"` rolls every model and
  control check back to September, with no SQL edits.
* **The work:** for each balance sheet account, build a `recon_<account>` model like `recon_1000_cash`. Each one
  shows the GL balance, the balance per the source, the reconciling items, and an unexplained difference that
  should be 0. Then add the account to `recon_status`.
* **The control checks** (`dbt/tests/control_checks/`, catalog in `close_support.control_checks_catalog`) each return
  exception rows. They are set to `warn`, so a build with exceptions still passes. Finding them is the job.
* **68 problems are planted** across every balance sheet area. The answers are in `answer_key/`; don't look until
  you've done your reconciliations.

## Reconciliations (built)

Every balance sheet account has a `recon_<account>` model in `dbt/models/recon/`, all with the same shape
(macro `recon_output`): **SOURCE** rows = the independent support (bank, subledger, vendor statement, schedule ...),
**ITEM** rows = reconciling items (effect on GL − source), **NOTE** rows = findings that don't change the balance.
For each account: GL balance − source − items = unexplained difference (investigate over $1,000).

| Model | What it shows |
|---|---|
| `recon_status` | Close board: every balance sheet account - GL, source, difference, reconciling items, unexplained, status |
| `recon_<account>` (27 models) | Support detail and reconciling items per account (cash, AR aging, unbilled, contract waterfall, inventory count, prepaids, prepayments, investments, loan, fixed assets, lease, AP, Ramp, every accrual, deposits, taxes, equity, retained earnings) |
| `pl_flux` | Every P&L account: month vs prior month, same month last year, 3-month average, YTD; flags moves > 25% and > $25K |
| `pl_tieout` | Close-month GL activity vs the independent source (revenue schedule, usage dashboards, Carta, lease, register ...) |
| `pl_by_department` | Close-month and YTD activity per P&L account and department (unmapped department ids flagged) |

`python ci/build_close_workbook.py` (or `make workbook`) turns them into a formula-driven workbook: Close Summary linked
to one tab per reconciliation, Trial Balance, P&L Flux, P&L Tie-out and Control Checks.

**One click in GitHub Actions** (each asks only for the month-end; blank = last month-end):

| Action | What it does | Saved to Google Drive: Curiosity AI / Account Recon / YYYY-MM / |
|---|---|---|
| **Close - Balance Sheet** | dbt build + control checks, every account recon as its own job (its own sheet), then **one Balance Sheet tab assembled from those recon runs**: assets / liabilities / equity, one line per account with GL, per recon, difference, reconciling items, unexplained, status and a link to the account's recon sheet | one sheet per account + `Balance Sheet - Consolidated YYYY-MM` |
| **Close - P&L** | income statement with flux (statement layout), P&L by department (month and YTD, departments by id grouped R&D / S&M / G&A, tied to the TB), tie-out to source | `P&L - Consolidated YYYY-MM` |
| **Recon &lt;account&gt;** (e.g. *Recon 1100 AR*) | that account's reconciliation only | `<account> - Reconciliation YYYY-MM` |
| **Close - Consolidation** | US parent + Canada (CAD), India (INR) and Europe (EUR) subsidiaries: each entity's trial balance translated to USD (ASC 830), intercompany reconciliation by entity pair, eliminations incl. unrealized profit on systems sold to Europe, consolidated balance sheet and income statement with control checks and proposed JEs | `Consolidation - Entities & Intercompany YYYY-MM` |
| **Recon 1900-2900 Intercompany** | US intercompany accounts (due from / to affiliates, IC loan, investment in subsidiaries) vs each counterparty's books in USD | `1900-2900 Intercompany - Reconciliation YYYY-MM` |
| **Recon 2100-2150 Accruals** | all accruals in one workbook: Accruals Summary + each accrual's face, calculation and control checks | `2100-2150 Accruals - Reconciliation YYYY-MM` |
| **Publish - Data Room & Recon Templates** | company data room and blank recon templates | `Curiosity AI / Curiosity AI /` and `Curiosity AI / Recon Template / YYYY-MM /` |

Drive layout: one project folder **Curiosity AI** with *Account Recon* (by month; account sheets sort by account number, then the B/S and P&L consolidated workbooks), *Curiosity AI* (data room) and *Recon Template*.
The workflow files are generated: edit `RECONS` in `ci/build_close_workbook.py`, then run `python ci/make_workflows.py`.
Drive upload needs the `GDRIVE_CLIENT_ID`, `GDRIVE_CLIENT_SECRET`, `GDRIVE_REFRESH_TOKEN` secrets; without them each
workbook is a run artifact. Locally: `python ci/build_close_workbook.py --only "Balance Sheet"` (or `"P&L"`, `"1100 AR"`).

## Added controls and edge cases

* `sql/10_added_controls.sql` adds 31 control checks (catalog: `close_support.control_checks_catalog`) so every balance
  sheet account has **at least 3 account-specific checks** on its reconciliation face; `dbt/scripts/sync_from_sql.py`
  turns `sql/09` and `sql/10` into dbt tests (close-date driven).
* `edge_cases/` is an extra layer of Oct-2026 close issues applied at load time (duplicate vendor invoice, direct
  posting to retained earnings, post-close entry to a closed year, unreversed accrual, sales tax misposted, unrecorded
  option exercise). The base data, the answer key and `verify_ties.py` are untouched; the loader keeps the trial
  balance in step with the GL. See `edge_cases/README.md`.

## International entities and consolidation

Three subsidiaries, added in 2025 (`entities/`, generated by `entities/generate_entities.py`, loaded into schema `entities`):

| Entity | Currency | Role | Intercompany with the parent |
|---|---|---|---|
| US00 Curiosity AI, Inc. | USD | Parent: IP owner; systems, cloud inference, SaaS (NetSuite) | - |
| CA01 Curiosity AI Canada Ltd. (Toronto) | CAD | Core software R&D | Cost plus 10%, invoiced monthly in USD, settled quarterly; USD 1.5M capital |
| IN01 Curiosity AI India Pvt. Ltd. (Bengaluru) | INR | Engineering R&D and finance shared services | Cost plus 15%, same terms; USD 1M capital |
| EU01 Curiosity AI Europe SAS (Paris) | EUR | EMEA sales and support + Paris inference datacenter | Platform fee (55% of EMEA revenue); USD 8M loan at 5%; four inference systems bought from the parent at a 30% margin; USD 8M capital |

Each subsidiary's books are kept by an outside provider (TB due BD3).

**Process (what each side provides).** The US entity runs NetSuite; each provider sends only (1) its **local trial
balance** in functional currency, (2) a matching **intercompany schedule by trading partner** (document amount in USD,
amount booked locally, local account) and (3) its **register of assets bought from an affiliate**. The close then:
exports the US trial balance and intercompany detail by trading partner from NetSuite (`us_ic_detail_by_partner`) →
ties each schedule to its TB (IC-06) → translates each TB to USD → reconciles both sides by pair → posts the
eliminations, including the unrealized profit on the systems, in the group consolidation workbook (not in any entity's
books). The providers' own ledgers are never loaded (`entities/provider_books/` is kept for transparency only).

The US side posts to accounts 1900 / 1910 / 1950 / 2900 / 4110 / 4500 / 4510 / 5056 / 6250 (`entities/us_parent/`,
appended to the US GL, trial balance and bank statement at load).

`dbt/models/consolidation/`: `consol_entity_tb` (local TB mapped to the global chart and translated: balance sheet at
the closing rate, P&L at monthly average rates, equity at historical, CTA as the plug), `us_ic_detail_by_partner`,
`consol_ic_reconciliation` (US vs counterparty by pair, with reconciling items), `consol_unrealized_profit` (systems
markup and the depreciation on it), `consol_eliminations` (differences to 1999 intercompany suspense, cash in transit
reclassed, unrealized profit) and `consol_tb`. Control checks IC-01 to IC-07.

Planted Oct-2026 intercompany breaks: India's October invoice not booked by the US (timing), Canada's Q3 settlement
wired 10/30 and received 11/2 (cash in transit), Europe did not remeasure its USD balances at the October closing rate
(FX), and Europe booked loan interest to trade creditors (miscoding). The workbook's Proposed JEs clear all four.

## GitHub Actions

| Workflow | When | What |
|---|---|---|
| `close.yml` | every push / PR, or manually with a close date | load DuckDB → `verify_ties.py` (data integrity) → `dbt build` → close report on the run page → artifact with every check's exceptions as CSV plus the warehouse file |
| `close-balance-sheet.yml` / `close-pnl.yml` / `close-consolidation.yml` / `recon-*.yml` | manual (Run workflow, month-end) | B/S close, P&L close, or one account → workbook → Google Drive (Curiosity AI / Account Recon / YYYY-MM) |
| `deploy.yml` | manual (Actions → deploy → Run workflow) | load **MotherDuck** or **Snowflake** and run `dbt build` there |

Secrets for `deploy.yml` (Settings → Secrets and variables → Actions):

| Target | Secrets |
|---|---|
| MotherDuck | `MOTHERDUCK_TOKEN` (MotherDuck → Settings → Access tokens) |
| Snowflake | `SNOWFLAKE_ACCOUNT` (e.g. `abc12345.us-east-1`), `SNOWFLAKE_USER`, `SNOWFLAKE_PASSWORD`; optional `SNOWFLAKE_ROLE`, `SNOWFLAKE_WAREHOUSE` |

Make the repository **private** if you don't want the answer key public.

## MotherDuck

The free tier doesn't expire, and it's the same DuckDB engine in the cloud:

```bash
export MOTHERDUCK_TOKEN=...            # or put it in .env
python load/load.py --target motherduck
cd dbt && dbt build --profiles-dir . --target motherduck
python ../run_sql.py ../sql/09_control_checks.sql --target motherduck
```

If MotherDuck reports an unsupported DuckDB version, pin `duckdb` in `requirements.txt` to the version MotherDuck lists.

## Snowflake

```bash
pip install -r requirements-snowflake.txt
export SNOWFLAKE_ACCOUNT=... SNOWFLAKE_USER=... SNOWFLAKE_PASSWORD=...
python load/load.py --target snowflake         # creates database CURIOSITY with the same schemas
cd dbt && dbt build --profiles-dir . --target snowflake
```

A trial lasts 30 days with $400 of credits. Use an X-Small warehouse with auto-suspend at 60 seconds.

## Regenerating the data

`make regenerate` reruns the seeded generator (identical output each time), files the CSVs by source system, and
re-syncs the dbt sources and tests. Run `python answer_key/verify_ties.py` afterwards; it should print `ALL TIE`.
