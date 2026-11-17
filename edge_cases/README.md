# Edge cases layer

Extra close issues for the Oct-2026 close, applied **at load time** by `load/load.py` on top of the generated data.
The base CSVs (and therefore `answer_key/` and `verify_ties.py`) are untouched.

* Each `<table>.csv` here is appended to that table in the warehouse.
* Every journal entry is balanced, and `trial_balance_monthly` is adjusted for each line (the line's period, plus
  later periods for balance sheet accounts and later periods of the same fiscal year for P&L accounts), so the GL
  and the trial balance stay consistent.

| Edge case | Data | Caught by |
|---|---|---|
| October rent invoice entered twice (same vendor invoice MBOL-2026-10) | `ap_bills`, JE-EC-0001 | AP-01, L-04 |
| Manual JE posted directly to retained earnings - self-approved, after hours, round amount | JE-EC-0002 | RE-01, RE-02, AC-02 |
| Entry dated 12/31/2025 created 2/12/2026, after the FY2025 close | JE-EC-0003 | RE-03 |
| September consulting accrual (Vista HR) never reversed | JE-EC-0004 | AC-08, AC-06 |
| Sales tax on a hardware invoice credited to deferred revenue instead of 2350 | `ar_invoices`, `ar_invoice_lines`, JE-EC-0005 | T-03, 2350 / 2200 reconciliations |
| Option exercise in Carta not recorded in the GL | `equity_exercises` | E-03, 3000 reconciliation |

### Equity - financing rounds (Carta cap table vs the equity book)

| Date | Event | Carta | GL | Reconciling item |
|---|---|---|---|---|
| 2025-04-10 | Series B-2 extension - Lattice Point, 1,250,000 sh @ $8.00 ($10M) | yes | yes (wire `EQ-B2-2025`) | none - ties |
| 2026-07-14 | Secondary transfer - 300,000 Series A, Ridgeway -> Harborline | yes (net zero) | no | note - no company GL impact |
| 2026-08-20 | Founder repurchase - Gabriel Rossi, 200,000 common @ $4.50 ($900K) | yes | paid, expensed to 6200 | repurchase not recorded in equity (E-06) |
| 2026-09-15 | Series C first close - Northline + Harborline, 5,000,000 sh @ $14.00 ($70M) | yes | yes (wire `EQ-C1-2026`) | none - ties |
| 2026-09-30 | Series C legal fees $850K netted against APIC | gross | yes (`BILL-EC-0002`) | issuance costs netted in the GL - correct, no entry |
| 2026-10-28 | Series C second close - Ridgeway, 1,000,000 sh @ $14.00 ($14M); cash 11/3 | yes | no | shares issued, not recorded - subscription receivable (E-05) |

Equity cash activity is also on the bank statement (`bank_statement.csv`), and the loader rolls it into the month-end
bank balances, so the cash reconciliation still ties.
