"""Proposed adjusting journal entries for the close.

Every reconciling item and every control-check exception gets a decision:
    entry     a proposed adjusting entry (lines, offset account, explanation)
    covered   the same error shows up in another account; one entry fixes both (points to it)
    none      no GL entry, with the reason (timing, rounding, process exception, investigate first)

Item amounts follow the recon convention: X = effect on (GL - support) for the reconciled account. The correcting entry
moves the reconciled account by -X (debit when X < 0) and the offset by +X.
"""
from __future__ import annotations

import re

NEW_ACCOUNTS = {
    "1105": "Allowance for Doubtful Accounts (new)",
    "6950": "Bad Debt Expense (new)",
    "6860": "Impairment Loss on Investments (new)",
    "1150": "Stock Subscription Receivable (new)",
}
PAIR_ACCOUNTS = {("1000", "2000"), ("1100", "2250"), ("1100", "2200"), ("1500", "1800"), ("2400", "2700")}
COMPUTE_COGS = {"Baseten": "5000", "Anthropic": "5010", "OpenAI": "5020", "Google Cloud": "5030", "Amazon Web Services": "5040",
                "CoreWeave": "5005", "SkyDial Communications": "5007"}
PREPAYMENT_EXPENSE = {"Google Cloud": "5030", "SkyDial Communications": "5007", "Datadog": "6300", "Baseten": "5000"}


class Plan:
    """Decisions for every reconciling item across all reconciliations (so cross-account pairs are booked once)."""

    def __init__(self, con, recons):
        self.con = con
        items = []
        for model, tab in recons:
            for a, t, k, ref, d, amt in con.sql(f"""select account, item_type, key, reference, description, amount
                                                    from recon.{model} where section = 'ITEM' order by account, abs(amount) desc""").fetchall():
                items.append(dict(account=a, item_type=t, key=k, reference=ref, description=d, amount=float(amt), tab=tab))
        self.items = items
        self.borrowers = {b for (b,) in con.sql("select distinct borrower from close_support.loan_amortization_schedule").fetchall()}
        self.prepaid_exp = dict(con.sql("select vendor, any_value(cast(expense_account as varchar)) from netsuite_reports.prepaid_schedule group by 1").fetchall())
        self.decisions = {}           # id(item) -> decision dict
        self.counter = {}
        self._decide()

    # ------------------------------------------------------------------ helpers
    def _new_id(self, account):
        self.counter[account] = self.counter.get(account, 0) + 1
        return f"AJE-{account}-{self.counter[account]:02d}"

    def _find(self, account, pred):
        return [i for i in self.items if i["account"] == account and pred(i)]

    def key(self, item):
        return (item["account"], item["item_type"], str(item["key"]), round(item["amount"], 2))

    def _set(self, item, **d):
        self.decisions[self.key(item)] = d

    def get(self, item):
        return self.decisions.get(self.key(item))

    # ------------------------------------------------------------------ rules
    def _decide(self):
        done = set()
        # 1. cross-account pairs with opposite amounts (one entry, owner = lower account number)
        for it in self.items:
            if self.key(it) in self.decisions:
                continue
            for other in self.items:
                pair = (it["account"], other["account"])
                if pair in PAIR_ACCOUNTS and abs(it["amount"] + other["amount"]) < 0.01 and self.key(other) not in self.decisions:
                    aje = self._new_id(it["account"])
                    memo = self._pair_memo(it, other)
                    self._set(it, kind="entry", aje=aje, offset=other["account"], memo=memo, lines=None)
                    self._set(other, kind="covered", aje=aje, owner=it["tab"], memo=memo)
                    break
        # 2. same-vendor prepaid / prepayment misclassification (CoreWeave reserved capacity in 1450 instead of 1400)
        for it in self._find("1400", lambda i: True):
            twin = self._find("1450", lambda i: str(i["key"]) == str(it["key"]) and i["amount"] > 0)
            if twin and self.key(it) not in self.decisions:
                t = twin[0]
                x14, x1450 = it["amount"], t["amount"]           # GL - support in 1400 / 1450
                exp_acct = self.prepaid_exp.get(it["key"], "6300")
                lines = [("1400", -x14), ("1450", -x1450), (exp_acct, x14 + x1450)]
                aje = self._new_id("1400")
                memo = (f"{it['key']}: reclass capacity booked to prepayments into prepaid expenses and catch up amortization "
                        f"(including service periods already ended)")
                self._set(it, kind="entry", aje=aje, lines=lines, memo=memo)
                self._set(t, kind="covered", aje=aje, owner=it["tab"], memo=memo)
        # 3. loan payment posted to AR (Kestrel Labs): AR, loan principal and interest
        for it in self._find("1100", lambda i: str(i["key"]) in self.borrowers):
            loan = self._find("1600", lambda i: i["item_type"].startswith("Payment not applied"))
            if loan and self.key(it) not in self.decisions:
                principal = loan[0]["amount"]
                lines = [("1100", -it["amount"]), ("1600", -principal), ("4100", it["amount"] + principal)]
                aje = self._new_id("1100")
                memo = f"Loan payment from {it['key']} posted to AR - reclass to loan principal and interest income"
                self._set(it, kind="entry", aje=aje, lines=lines, memo=memo)
                for l in loan:
                    self._set(l, kind="covered", aje=aje, owner=it["tab"], memo=memo)
        # 4. fixed asset disposal not booked (cost and accumulated depreciation)
        for it in self._find("1700", lambda i: i["item_type"].startswith("Disposal")):
            acc = self._find("1750", lambda i: str(i["key"]) == str(it["key"]))
            if self.key(it) in self.decisions:
                continue
            x_cost, x_acc = it["amount"], (acc[0]["amount"] if acc else 0.0)
            lines = [("1700", -x_cost), ("1750", -x_acc), ("6850", x_cost + x_acc)]
            aje = self._new_id("1700")
            memo = f"Record disposal of {it['key']} per the register (remove cost and accumulated depreciation, loss on disposal)"
            self._set(it, kind="entry", aje=aje, lines=lines, memo=memo)
            for a in acc:
                self._set(a, kind="covered", aje=aje, owner=it["tab"], memo=memo)
        # 5. SBC true-up to Carta: one entry for all months
        sbc = self._find("3000", lambda i: i["item_type"].startswith("SBC booked"))
        if sbc:
            aje = self._new_id("3000")
            for s in sbc:
                self._set(s, kind="entry", aje=aje, offset="6070", group=True,
                          memo="True-up stock-based compensation to the Carta ASC 718 report (all months)")
        # 6. everything else, one rule per account / item
        for it in self.items:
            if self.key(it) not in self.decisions:
                self._set(it, **self._single(it))

    def _pair_memo(self, it, other):
        a, b = it["account"], other["account"]
        if (a, b) == ("1000", "2000"):
            return f"Correct payment {it['key']} posted to the GL at the wrong amount (vendor {other['key']}) - per bank"
        if (a, b) == ("1100", "2250"):
            return f"Customer deposit for {it['key']} applied twice - reverse the duplicate application"
        if (a, b) == ("1100", "2200"):
            return f"{it['key']}: customer credit booked to AR - reverse against deferred revenue"
        if (a, b) == ("1500", "1800"):
            return f"Reclass {it['key']} to short-term investments (matures within 12 months)"
        if (a, b) == ("2400", "2700"):
            return "Reclass lease liability between noncurrent and current per the ASC 842 schedule"
        return f"Correct {it['key']} between {a} and {b}"

    def _single(self, it):
        a, t, k, x = it["account"], it["item_type"], str(it["key"]), it["amount"]
        e = lambda offset, memo: dict(kind="entry", aje=self._new_id(a), offset=offset, memo=memo)  # noqa: E731
        if t.startswith("Timing"):
            return dict(kind="none", memo="Timing item - clears the bank after the close; no entry")
        if abs(x) < 1:
            return dict(kind="none", memo="Rounding - immaterial; no entry")
        if a == "1000":
            if t.startswith("Opening difference"):
                return dict(kind="none", memo="Unreconciled 12/31/2024 opening difference - investigate before proposing an entry")
            if k.startswith("WATAX"):
                return e("6010", f"Record WA payroll tax ({k}) paid by the bank but not synced to the GL")
            if k.startswith("PAY-"):
                return e("2000", f"Payment {k} cleared the bank but is not in the GL - record it and pursue the duplicate payment with the vendor")
            return e("6800", "Record bank charges per the bank statement")
        if a == "1010":
            same = [o for o in self.items if o["account"] == "1010" and abs(o["amount"] + x) < 0.01 and o is not it]
            if same:
                return dict(kind="none", memo="Bank / GL reference mismatch - offsets to zero; no entry")
        if a == "1100":
            return e("4000", f"{k}: correct AR to the subledger (confirm revenue stream)")
        if a == "1200":
            return e("4010", f"{k}: reverse usage revenue accrued without usage support")
        if a == "2200":
            if k == "(no party)":
                return dict(kind="none", memo="Deferred revenue with no customer - investigate the opening balance before any entry")
            if abs(abs(x) - 900) < 0.01 and x < 0:
                return e("2350", f"{k}: sales tax on invoice INV-EC-0001 credited to deferred revenue - reclass to sales tax payable")
            return e("4000", f"{k}: true-up deferred revenue to the contract waterfall (revenue recognition)")
        if a == "1300":
            if t.startswith("Count variance"):
                return e("5050", f"Record inventory shrink per the physical count ({k})")
            return e("2000", "Record inventory receipts in the perpetual records missing from the GL (accrue the receipt)")
        if a == "1400":
            return e(self.prepaid_exp.get(k, "6300"), f"{k}: book amortization per the prepaid schedule")
        if a == "1450":
            if x < 0:
                return e(PREPAYMENT_EXPENSE.get(k, "6300"), f"{k}: record the refundable deposit expensed in error")
            return e(PREPAYMENT_EXPENSE.get(k, "6300"), f"{k}: book usage drawn down per the vendor statement")
        if a == "2010":
            return e("1700", f"Record Ramp refund ({k}) not synced to NetSuite - reduce asset cost")
        if a == "2100":
            return e("6100", f"{k}: accrue legal fees to the firm's month-end estimate")
        if a == "2110":
            return e("6000", "True-up wage accrual to the payroll register")
        if a == "2120":
            return e("6200", f"{k}: reverse the stale / unsupported consulting accrual")
        if a == "2130":
            return e(COMPUTE_COGS.get(k, "5000"), f"{k}: true-up compute accrual to month-end usage less bills posted")
        if a == "2300":
            return e("6900", f"Reclass income tax payment {k} from tax expense to income tax payable")
        if a == "2600":
            return e("6910", f"Record the {k} deferred tax provision")
        if a in ("1900", "1910", "1950", "2900"):
            if t.startswith("Recorded by the subsidiary"):
                return e("6250", f"{k}: accrue the R&D services invoice the subsidiary booked at month-end (Dr 6250 / Cr 2900)")
            if t.startswith("Recorded by the US parent"):
                return dict(kind="none", memo=f"{k}: settlement wired before the close, received by the subsidiary after it - "
                                              "cash in transit; reclassed in the consolidation, no entry in the US books")
            if t.startswith("Subsidiary coded"):
                return dict(kind="none", memo=f"{k}: correction belongs in the subsidiary's books - reclass trade creditors to the "
                                              "intercompany payable (Consolidation workbook, Proposed JEs)")
            if t.startswith("USD balance not remeasured"):
                return dict(kind="none", memo="Subsidiary to remeasure its USD intercompany balance at the closing rate "
                                              "(Consolidation workbook, Proposed JEs)")
        if a == "3000":
            if t.startswith("Shares issued in Carta"):
                return e("1150", f"Record Series C second close ({k}) issued in Carta - cash received after the close: stock subscription "
                                 "receivable (collected before issuance of the financial statements)")
            if t.startswith("Share repurchase"):
                return e("6200", f"Record the share repurchase ({k}) in equity - reverse the payment expensed to consulting")
            if t.startswith("Equity issuance costs"):
                return dict(kind="none", memo="Correct accounting - issuance costs reduce proceeds in equity (SAB Topic 5A); Carta shows gross. No entry")
            if t.startswith("Option exercise"):
                return e("1000", f"Record option exercise proceeds ({k}) recorded in Carta")
            if t.startswith("Opening equity"):
                return dict(kind="none", memo="Opening balance difference vs Carta (pre-2025) - investigate before proposing an entry")
        return dict(kind="none", memo="Investigate - no entry proposed until the cause is confirmed")


# ------------------------------------------------------------------ control-check exceptions

COVERED = {"A-05", "A-06", "C-01", "C-02", "C-07", "U-01", "U-02", "I-02", "I-03", "I-01", "P-01", "P-02", "P-03", "P-04",
           "P-05", "P-06", "IV-03", "IV-04", "IV-01", "LN-01", "LN-02", "LN-03", "F-02", "F-03", "F-04", "F-05", "F-06", "F-07",
           "L-01", "L-02", "L-03", "AC-01", "AC-03", "AC-04", "AC-05", "AC-06", "AC-07", "AC-08", "X-01", "X-02", "X-03",
           "TX-02", "TX-03", "E-01", "E-02", "E-03", "E-04", "E-05", "E-06", "C-04", "R-05", "T-03", "AP-02", "AP-03", "AP-08", "RE-01", "PB-02", "AP-07",
           "IC-01", "IC-02", "IC-03"}
NO_ENTRY = {
    "IC-04": "Investment agrees to subsidiary share capital at the historical rate; investigate any difference before an entry",
    "IC-05": "Outside provider deliverable - obtain the trial balance / intercompany schedule from the provider; no GL entry",
    "IC-06": "Provider to correct the intercompany schedule so it agrees to its trial balance; no GL entry",
    "IC-07": "Agree the fixed-asset register to the seller's invoice before computing the unrealized-profit elimination; no GL entry",
    "C-05": "Timing items - confirm they clear in the following month; no entry",
    "U-03": "Bill the customer for the usage; no GL entry (already accrued in unbilled)",
    "R-03": "Confirm the billing schedule and collectability of the contract asset; no entry unless impaired",
    "R-04": "Close out the ended contract's residual balance - review the contract waterfall",
    "AP-04": "PO approval control - document the disposition; no GL entry",
    "AP-05": "PO / spend control - document the disposition; no GL entry",
    "AP-06": "Card spend control - document the disposition; no GL entry",
    "AP-09": "Vendor coding - reclass in the next bill posting; document the disposition",
    "T-01": "File an amended return - the liability is already in the GL per billing",
    "T-02": "Obtain the exemption certificate or bill the tax; document the disposition",
    "PB-01": "Request a credit from the carrier for terminated employees; no entry until the credit is received",
    "PB-03": "Payroll tax filing control - document the disposition",
    "TX-04": "Agree book depreciation used in the provision to the GL; update the workpaper",
    "AC-02": "Manual journal entry review - document review and approval of each entry",
    "RE-03": "Post-close entry to a closed year - document the approval; record any correction in the current period",
    "L-04": "Rent above the straight-line cost - see the duplicate rent invoice (AP-01)",
    "E-01": "Forfeiture / 409A valuation in the SBC cost table - corrected through the SBC true-up",
    "R-02": "Revenue recognition pattern - corrected through the deferred revenue true-up",
}


def check_entries(cid, cols, rows, con):
    """Entries a control check needs on its own (not already covered by a reconciling item).
    Returns ([entry], {row index: decision}) - entry: dict(memo, lines=[(account, signed amount)])."""
    idx = {c: i for i, c in enumerate(cols or [])}
    val = lambda r, c: r[idx[c]] if c in idx and r[idx[c]] is not None else 0  # noqa: E731
    entries, per_row = [], {}

    def one(memo, lines, row_ids):
        entries.append(dict(memo=memo, lines=lines))
        for i in row_ids:
            per_row[i] = dict(kind="entry", entry=len(entries) - 1)

    if cid == "A-01":
        amt = sum(float(val(r, "past_due_over_120") or 0) for r in rows)
        one("Specific reserve for receivables over 120 days past due (collectability review; 100% proposed)",
            [("6950", amt), ("1105", -amt)], range(len(rows)))
    elif cid == "A-02":
        amt = -sum(float(val(r, "ar_balance") or 0) for r in rows)
        one("Reclass customer credit balances (grants / overpayments) out of AR to customer liabilities",
            [("1100", amt), ("2250", -amt)], range(len(rows)))
    elif cid == "A-03":
        amt = sum(float(val(r, "amount") or 0) for r in rows)
        one("Void invoices billed after the customer churned", [("2200", amt), ("1100", -amt)], range(len(rows)))
    elif cid == "A-04":
        for i, r in enumerate(rows):
            if str(val(r, "gl_account_booked")) != "4090":
                amt = float(val(r, "amount") or 0)
                one(f"Reclass research grant {val(r, 'grant_id')} to contra revenue (ASC 606-10-32-25)",
                    [("4090", amt), (str(val(r, "gl_account_booked")), -amt)], [i])
    elif cid == "R-01":
        price = {"HW-KIT": 1200.0, "HW-MIC": 300.0}
        amt = sum(float(val(r, "quantity") or 0) * price.get(str(val(r, "sku")), 0) for r in rows)
        one("Hardware revenue cutoff - reverse revenue for orders that ship after the close", [("4020", amt), ("2200", -amt)], range(len(rows)))
    elif cid == "IV-02":
        for i, r in enumerate(rows):
            desc = str(val(r, "description"))
            if "Preferred" in desc or "equity" in desc.lower():
                amt = -float(val(r, "shortfall") or 0)
                one(f"Impairment of {val(r, 'holding_id')} to fair value (no readily determinable fair value)", [("6860", amt), ("1800", -amt)], [i])
            else:
                per_row[i] = dict(kind="none", memo="Held to maturity - temporary decline; no entry")
    elif cid == "AP-01":
        for i, r in enumerate(rows):
            inv = str(val(r, "vendor_invoice_no"))
            bill = con.sql(f"select amount, gl_account from netsuite_reports.ap_bills where vendor_invoice_no = '{inv}' order by bill_id desc limit 1").fetchall()
            if bill:
                amt, gl = float(bill[0][0]), str(bill[0][1])
                one(f"Reverse duplicate bill for {val(r, 'vendor')} invoice {inv}", [("2000", amt), (gl, -amt)], [i])
    elif cid == "C-06":
        for i, r in enumerate(rows):
            amt = float(val(r, "amount") or 0)
            one(f"Sweep customer deposit {val(r, 'reference')} to the operating account (make the bank transfer and record it) - "
                f"unswept since {val(r, 'posted_date')}", [("1000", amt), ("1010", -amt)], [i])
    elif cid == "C-03":
        for i, r in enumerate(rows):
            cust, amt = str(val(r, "customer_name")), float(val(r, "amount") or 0)
            open_ar = con.sql(f"select coalesce(sum(amount), 0) from recon.recon_1100_accounts_receivable where section = 'SOURCE' and key = '{cust.replace(chr(39), chr(39) * 2)}'").fetchall()[0][0]
            if open_ar > 0.005:
                app = min(amt, float(open_ar))
                one(f"Apply {cust}'s deposit {val(r, 'deposit_id')} to its open invoices", [("2250", app), ("1100", -app)], [i])
            else:
                per_row[i] = dict(kind="none", memo=f"No open invoice for {cust} - confirm the order with the customer; if none, refund "
                                                    f"(Dr 2250 / Cr 1000 {amt:,.2f} when paid)")
    elif cid == "RE-02":
        for i, r in enumerate(rows):
            amt = float(val(r, "amount") or 0)
            one(f"Reverse direct posting to retained earnings ({val(r, 'je_id')}) - record through the P&L", [("6300", amt), ("3100", -amt)], [i])
    for i in range(len(rows)):
        if i not in per_row:
            if cid in COVERED:
                per_row[i] = dict(kind="covered", memo="Corrected by the reconciling-item entries (see Proposed JEs)")
            else:
                per_row[i] = dict(kind="none", memo=NO_ENTRY.get(cid, "Process exception - document the disposition; no GL entry"))
    return entries, per_row
