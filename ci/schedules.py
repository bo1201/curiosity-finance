"""Supporting schedules by the nature of each balance sheet account (the second tab of every account recon).

Each builder writes its schedule on `ws` and returns
    totals: {account: cell}            balance per schedule, in GL sign (debit +, credit -) - the face links to it
    diffs:  {(account, key): cell}     GL less schedule for a vendor / customer, where the schedule compares by party
Calculations are formulas; the typed-in values are the source data (bank, subledger, vendor statements, schedules).
"""
from __future__ import annotations

import re
from datetime import date, timedelta

from openpyxl.formatting.rule import FormulaRule
from openpyxl.styles import Alignment, Border, Font, PatternFill, Side

NAVY, LIGHT, INPUT, YELLOW, RED, RED_FONT = "1F4E78", "D9EAF7", "FFF2CC", "FFEB9C", "FFC7CE", "9C0006"
MONEY = '#,##0.00;(#,##0.00);"-"'
QTY = '#,##0;(#,##0);"-"'
PCT = '0.0%;-0.0%;"-"'
DATE = "mm/dd/yyyy"
THIN = Side(style="thin", color="B7B7B7")
BOX = Border(left=THIN, right=THIN, top=THIN, bottom=THIN)
TOTAL_BORDER = Border(top=Side(style="thin"), bottom=Side(style="double"))


# ------------------------------------------------------------------ helpers

class Ctx:
    def __init__(self, con, close, CL, rows, gl_by, gl_tb, names):
        self.con, self.close, self.CL, self.rows = con, close, CL, rows   # CL = face close-date cell
        self.close_s, self.period = close.isoformat(), close.isoformat()[:7]
        self.fy_start = date(close.year, 1, 1)
        self.gl_by, self.gl_tb, self.names = gl_by, gl_tb, names

    def q(self, sql):
        return self.con.sql(sql.replace("{CLOSE}", self.close_s).replace("{PERIOD}", self.period)
                            .replace("{FY}", self.fy_start.isoformat())).fetchall()


def title(ws, text, sub, ncols=10):
    ws.merge_cells(start_row=1, start_column=1, end_row=1, end_column=ncols)
    c = ws.cell(row=1, column=1, value=text)
    c.fill, c.font = PatternFill("solid", fgColor=NAVY), Font(bold=True, color="FFFFFF", size=14)
    c.alignment = Alignment(horizontal="left", vertical="center", indent=1)
    ws.row_dimensions[1].height = 28
    ws.cell(row=2, column=1, value=sub).font = Font(italic=True, color="595959")


def section(ws, r, text):
    ws.cell(row=r, column=1, value=text).font = Font(bold=True, size=12, color=NAVY)


def header(ws, r, labels, widths=None):
    for i, lab in enumerate(labels, start=1):
        c = ws.cell(row=r, column=i, value=lab)
        c.fill, c.font, c.border = PatternFill("solid", fgColor=LIGHT), Font(bold=True), BOX
        c.alignment = Alignment(horizontal="center", vertical="center", wrap_text=True)
    ws.row_dimensions[r].height = 32
    for i, w in enumerate(widths or [], start=1):
        ws.column_dimensions[chr(64 + i) if i <= 26 else "A" + chr(64 + i - 26)].width = w


def put(ws, r, col, v, fmt=None, bold=False, indent=0):
    c = ws[f"{col}{r}"]
    c.value = v
    if fmt:
        c.number_format = fmt
    if bold:
        c.font = Font(bold=True)
    if indent:
        c.alignment = Alignment(indent=indent)
    return c


def total(ws, r, label, cols, first, last, label_col="A"):
    put(ws, r, label_col, label, bold=True)
    for col in cols:
        c = put(ws, r, col, f"=SUM({col}{first}:{col}{last})" if last >= first else 0, MONEY, bold=True)
        c.border = TOTAL_BORDER


def gl_sign_total(ws, r, label, ref, sign=-1):
    """Balance per schedule restated in GL sign (liabilities: credit = negative)."""
    put(ws, r, "A", label, bold=True)
    c = put(ws, r, "F", f"={'-' if sign < 0 else ''}{ref}", MONEY, bold=True)
    c.border = TOTAL_BORDER
    return f"F{r}"


def boxes(ws, r1, r2, ncols):
    for r in range(r1, r2 + 1):
        for c in range(1, ncols + 1):
            ws.cell(row=r, column=c).border = BOX


def months(a, b):
    """Months from a to b inclusive, full-month convention (Excel / Sheets formula text)."""
    return f"((YEAR({b})-YEAR({a}))*12+MONTH({b})-MONTH({a})+1)"


def v(x):
    if hasattr(x, "item"):
        x = x.item()
    if x is None or x != x:
        return None
    return x.date() if hasattr(x, "date") and callable(x.date) and not isinstance(x, date) else x


def party_rows(ws, r, ctx, a, keys, cols_for_key, gl_col, diff_col, sum_cols, sheet, ncols, diff_sign=1):
    """Customer / vendor grouping: bold party row with sums of its lines, Per GL (GL sign) and Difference.
    cols_for_key(r, key) writes the party's lines starting at r+1 and returns the last line row."""
    diffs, party_cells = {}, []
    gl = ctx.gl_by.get(a, {})
    for k in keys:
        r += 1
        pr = r
        put(ws, pr, "A", k, bold=True)
        for c in range(1, ncols + 1):
            ws.cell(row=pr, column=c).fill = PatternFill("solid", fgColor=LIGHT)
        last = cols_for_key(pr, k)
        for col in sum_cols:
            put(ws, pr, col, f"=SUM({col}{pr + 1}:{col}{last})" if last > pr else 0, MONEY, bold=True)
        if gl_col:
            put(ws, pr, gl_col, float(gl.get(k, 0.0)), MONEY, bold=True)
            put(ws, pr, diff_col, None)
            diffs[(a, k)] = (pr, diff_col)
        party_cells.append(pr)
        r = last
    return r, party_cells, diffs


# ------------------------------------------------------------------ cash: bank reconciliation

def bank_rec(ws, ctx, accts, sheet):
    title(ws, f"Bank Reconciliation - {ctx.close:%m/%d/%Y}", "Balance per bank and per books, each adjusted to the reconciled balance. "
          "Book adjustments need a journal entry.", 6)
    for c, w in zip("ABCDEF", [58, 26, 20, 20, 18, 18]):
        ws.column_dimensions[c].width = w
    totals, r = {}, 3
    for a in accts:
        src = ctx.rows[(ctx.rows.account == a) & (ctx.rows.section == "SOURCE")]
        items = ctx.rows[(ctx.rows.account == a) & (ctx.rows.section == "ITEM")]
        bank_side = items[items.item_type.str.startswith(("Timing", "In GL, not in", "Opening difference"))]
        book_side = items[~items.index.isin(bank_side.index)]
        r += 1
        section(ws, r, f"Account {a} - {ctx.names.get(a, '')}")
        r += 2
        bank_row = r
        put(ws, r, "A", f"Balance per bank statement {ctx.close:%m/%d/%Y}", bold=True)
        put(ws, r, "F", float(src.amount.sum()), MONEY, bold=True)
        r += 1
        put(ws, r, "A", "Add / (less): deposits in transit, outstanding payments and other items recorded in the GL, not yet by the bank", indent=1)
        b1 = r + 1
        for _, it in bank_side.iterrows():
            r += 1
            put(ws, r, "A", v(it.item_type), indent=2)
            put(ws, r, "B", v(it.reference))
            put(ws, r, "E", float(it.amount), MONEY)
        b2 = r
        r += 1
        put(ws, r, "A", "Total bank-side reconciling items", indent=1)
        put(ws, r, "F", f"=SUM(E{b1}:E{b2})" if b2 >= b1 else 0, MONEY)
        r += 1
        adj_bank = r
        put(ws, r, "A", "Adjusted balance per bank", bold=True)
        put(ws, r, "F", f"=F{bank_row}+F{r - 1}", MONEY, bold=True).border = TOTAL_BORDER
        r += 2
        gl_row = r
        put(ws, r, "A", f"Balance per books (general ledger) {ctx.close:%m/%d/%Y}", bold=True)
        put(ws, r, "F", float(ctx.gl_tb.get(a) or 0), MONEY, bold=True)
        r += 1
        put(ws, r, "A", "Add / (less): bank activity not recorded in the GL (book adjustments)", indent=1)
        k1 = r + 1
        for _, it in book_side.iterrows():
            r += 1
            put(ws, r, "A", v(it.item_type), indent=2)
            put(ws, r, "B", v(it.reference))
            put(ws, r, "E", -float(it.amount), MONEY)
        k2 = r
        r += 1
        put(ws, r, "A", "Total book adjustments", indent=1)
        put(ws, r, "F", f"=SUM(E{k1}:E{k2})" if k2 >= k1 else 0, MONEY)
        r += 1
        adj_book = r
        put(ws, r, "A", "Adjusted balance per books", bold=True)
        put(ws, r, "F", f"=F{gl_row}+F{r - 1}", MONEY, bold=True).border = TOTAL_BORDER
        r += 2
        put(ws, r, "A", "Difference: adjusted bank less adjusted books (must be 0)", bold=True)
        put(ws, r, "F", f"=F{adj_bank}-F{adj_book}", MONEY, bold=True)
        totals[a] = f"F{bank_row}"
        r += 3
    return totals, {}


# ------------------------------------------------------------------ unbilled receivables

def unbilled(ws, ctx, accts, sheet):
    title(ws, f"Unbilled Receivables - usage consumed, not yet invoiced at {ctx.close:%m/%d/%Y}",
          "By customer: usage per the product usage platform, billing status after the close, GL by customer and difference.", 8)
    header(ws, 3, ["Customer / Contract", "Usage Period", "Product", "Unbilled Amount", "Billed After Close", "Subsequently Billed?", "Per GL", "Difference"],
           [44, 13, 10, 18, 16, 16, 18, 18])
    a = accts[0]
    src = ctx.rows[(ctx.rows.account == a) & (ctx.rows.section == "SOURCE")]
    keys = sorted(set(src.key.dropna()) | set(ctx.gl_by.get(a, {})))

    def lines(pr, k):
        r = pr
        for _, d in src[src.key == k].iterrows():
            r += 1
            m = re.match(r"Usage (\d{4}-\d{2}) \((\w+)\)", d.description or "")
            put(ws, r, "A", v(d.reference), indent=2)
            put(ws, r, "B", m.group(1) if m else None)
            put(ws, r, "C", m.group(2) if m else None)
            put(ws, r, "D", float(d.amount), MONEY)
            billed = re.search(r"(\d{4}-\d{2}-\d{2})", d.detail or "")
            if billed:
                put(ws, r, "E", date.fromisoformat(billed.group(1)), DATE)
            put(ws, r, "F", f'=IF(E{r}="","No - follow up","Yes")')
            ws.row_dimensions[r].outline_level = 1
        return r

    r, parties, diffs = party_rows(ws, 3, ctx, a, keys, lines, "G", "H", ["D"], sheet, 8)
    for pr in parties:
        put(ws, pr, "H", f"=G{pr}-D{pr}", MONEY, bold=True)
    r += 1
    total(ws, r, "Total unbilled receivables", ["D", "G", "H"], 4, r - 1)
    for col in "DGH":
        ws[f"{col}{r}"] = "=" + "+".join(f"{col}{p}" for p in parties) if parties else 0
    return {a: f"D{r}"}, {k: f"{c}{row}" for k, (row, c) in diffs.items()}


# ------------------------------------------------------------------ contract assets / deferred revenue

def contract_waterfall(ws, ctx, accts, sheet):
    title(ws, f"Contract Waterfall - billed vs recognized at {ctx.close:%m/%d/%Y} (ASC 606)",
          "Per contract: recognized to date less billed to date. Positive = contract asset (1250); negative = deferred revenue (2200, credit).", 7)
    header(ws, 3, ["Customer / Contract", "Billed to Date", "Recognized to Date", "Recognized less Billed", "Contract Asset (1250)", "Deferred Revenue (2200)", "Status"],
           [46, 18, 18, 18, 18, 18, 30])
    data = ctx.q("""
        with billed as (
            select l.contract_id, max(i.customer_name) as customer_name, sum(l.amount) as billed
            from netsuite_reports.ar_invoice_lines l join netsuite_reports.ar_invoices i using (invoice_id)
            where i.invoice_date <= date '{CLOSE}' and l.element not in ('Sales Tax', 'Usage', 'Research Grant Credit')
            group by 1),
        rec as (select contract_id, max(customer_name) as customer_name, sum(amount) as recognized
                from netsuite_reports.revenue_schedule where period <= '{PERIOD}' group by 1)
        select coalesce(b.customer_name, r.customer_name), coalesce(b.contract_id, r.contract_id),
               coalesce(b.billed, 0), coalesce(r.recognized, 0)
        from billed b full outer join rec r on b.contract_id = r.contract_id
        where abs(coalesce(r.recognized, 0) - coalesce(b.billed, 0)) > 0.005
        order by 1, 2""")
    by_cust = {}
    for cust, ct, b, rec in data:
        by_cust.setdefault(cust, []).append((ct, float(b), float(rec)))

    def lines(pr, k):
        r = pr
        for ct, b, rec in by_cust[k]:
            r += 1
            put(ws, r, "A", ct, indent=2)
            put(ws, r, "B", b, MONEY)
            put(ws, r, "C", rec, MONEY)
            put(ws, r, "D", f"=C{r}-B{r}", MONEY)
            put(ws, r, "E", f"=MAX(D{r},0)", MONEY)
            put(ws, r, "F", f"=MIN(D{r},0)", MONEY)
            put(ws, r, "G", f'=IF(D{r}>0,"Recognized ahead of billing","Billed ahead of recognition")')
            ws.row_dimensions[r].outline_level = 1
        return r

    r, parties, _ = party_rows(ws, 3, ctx, "x", sorted(by_cust), lines, None, None, ["B", "C", "D", "E", "F"], sheet, 7)
    r += 1
    put(ws, r, "A", "Total", bold=True)
    for col in "BCDEF":
        put(ws, r, col, "=" + "+".join(f"{col}{p}" for p in parties), MONEY, bold=True).border = TOTAL_BORDER
    return {"1250": f"E{r}", "2200": f"F{r}"}, {}


# ------------------------------------------------------------------ inventory

def inventory_count(ws, ctx, accts, sheet):
    title(ws, f"Inventory - physical count vs perpetual at {ctx.close:%m/%d/%Y}",
          "Physical count (3PL) is the support; quantity and value variances need an adjustment.", 9)
    header(ws, 3, ["SKU", "Description", "Perpetual Qty", "Physical Count Qty", "Variance Qty", "Unit Cost",
                   "Perpetual Value", "Physical Value", "Variance Value"], [12, 30, 14, 16, 14, 12, 18, 18, 18])
    r = 3
    for sku, desc, perp, phys, cost in ctx.q("select sku, description, perpetual_qty, physical_count_qty, unit_cost from close_support.inventory_count_2026_10_31 order by 1"):
        r += 1
        put(ws, r, "A", sku); put(ws, r, "B", desc)
        put(ws, r, "C", perp, QTY); put(ws, r, "D", phys, QTY)
        put(ws, r, "E", f"=C{r}-D{r}", QTY)
        put(ws, r, "F", float(cost), MONEY)
        put(ws, r, "G", f"=C{r}*F{r}", MONEY); put(ws, r, "H", f"=D{r}*F{r}", MONEY); put(ws, r, "I", f"=G{r}-H{r}", MONEY)
    boxes(ws, 4, r, 9)
    r += 1
    total(ws, r, "Total", ["G", "H", "I"], 4, r - 1)
    return {"1300": f"H{r}"}, {}


# ------------------------------------------------------------------ prepaid expenses

def prepaid_amortization(ws, ctx, accts, sheet):
    title(ws, f"Prepaid Expenses - amortization schedule at {ctx.close:%m/%d/%Y}",
          "Straight-line over the service term, full month in the first month; GL by vendor and difference.", 14)
    header(ws, 3, ["Vendor / Item", "Invoice", "Service Start", "Service End", "Term (Months)", "Total Cost", "Monthly Amortization",
                   "Months Elapsed", "Amortized to Date", "Remaining Balance", "Current Month Expense", "Status", "Per GL", "Difference"],
           [44, 13, 12, 12, 9, 15, 14, 9, 15, 16, 15, 30, 16, 16])
    a = "1400"
    items = ctx.q("""select vendor, item, bill_id, term_start, term_end, max(total_cost) from netsuite_reports.prepaid_schedule
                     group by 1, 2, 3, 4, 5 having term_start <= date '{CLOSE}' and term_end >= date '{FY}' order by 1, 4""")
    by_v = {}
    for row in items:
        by_v.setdefault(row[0], []).append(row)
    keys = sorted(set(by_v) | set(ctx.gl_by.get(a, {})))
    CL = ctx.CL

    def lines(pr, k):
        r = pr
        for _, item, bill, s, e, cost in by_v.get(k, []):
            r += 1
            put(ws, r, "A", item, indent=2); put(ws, r, "B", bill)
            put(ws, r, "C", s, DATE); put(ws, r, "D", e, DATE)
            put(ws, r, "E", f"={months(f'C{r}', f'D{r}')}")
            put(ws, r, "F", float(cost), MONEY)
            put(ws, r, "G", f"=ROUND(F{r}/E{r},2)", MONEY)
            put(ws, r, "H", f"=MAX(0,MIN(E{r},{months(f'C{r}', CL)}))")
            put(ws, r, "I", f"=IF(H{r}>=E{r},F{r},G{r}*H{r})", MONEY)
            put(ws, r, "J", f"=F{r}-I{r}", MONEY)
            prior = f"MAX(0,MIN(E{r},{months(f'C{r}', f'EOMONTH({CL},-1)')}))"
            put(ws, r, "K", f"=I{r}-IF({prior}>=E{r},F{r},G{r}*{prior})", MONEY)
            put(ws, r, "L", f'=IF(D{r}<{CL},IF(J{r}<>0,"Service ended - balance remains","Fully amortized"),"Amortizing")')
            ws.row_dimensions[r].outline_level = 1
        return r

    r, parties, diffs = party_rows(ws, 3, ctx, a, keys, lines, "M", "N", ["F", "I", "J", "K"], sheet, 14)
    for pr in parties:
        put(ws, pr, "N", f"=M{pr}-J{pr}", MONEY, bold=True)
    r += 1
    put(ws, r, "A", "Total prepaid expenses", bold=True)
    for col in "FIJKMN":
        put(ws, r, col, "=" + "+".join(f"{col}{p}" for p in parties), MONEY, bold=True).border = TOTAL_BORDER
    return {a: f"J{r}"}, {k: f"{c}{row}" for k, (row, c) in diffs.items()}


# ------------------------------------------------------------------ prepayments & deposits

def prepayment_drawdown(ws, ctx, accts, sheet):
    title(ws, f"Prepayments & Vendor Deposits - drawdown roll-forward {ctx.fy_start:%m/%d/%Y} to {ctx.close:%m/%d/%Y}",
          "Beginning + top-ups / payments - usage drawn down = ending; compared with the vendor's statement and the GL.", 10)
    header(ws, 3, ["Vendor", "Type", "Beginning Balance", "Top-ups / Payments", "Usage Drawn Down", "Ending per Roll-forward",
                   "Per Vendor Statement", "Roll-forward vs Statement", "Per GL", "Difference (GL - Statement)"],
           [30, 34, 16, 16, 16, 18, 18, 18, 16, 18])
    a = "1450"
    rows = []
    g = ctx.q("""select (select coalesce(sum(amount), 0) from netsuite_reports.vendor_deposits where type = 'Committed-use prepayment'
                         and paid_date between date '{FY}' and date '{CLOSE}'),
                        coalesce(sum(commit_credit_applied), 0),
                        (select remaining_commitment from raw_vendor_portals.gcp_commitment_statement where usage_month = '{PERIOD}')
                 from raw_vendor_portals.gcp_commitment_statement where usage_month between substr('{FY}', 1, 7) and '{PERIOD}'""")[0]
    rows.append(("Google Cloud", "Committed-use prepayment (2026 commitment)", 0.0, float(g[0]), float(g[1]), float(g[2] or 0)))
    s = ctx.q("""select vendor,
                   (select beginning_balance from raw_vendor_portals.vendor_statements_skydial where statement_month >= substr('{FY}', 1, 7) order by statement_month limit 1),
                   sum(top_up), sum(usage),
                   (select ending_balance from raw_vendor_portals.vendor_statements_skydial where statement_month = '{PERIOD}')
                 from raw_vendor_portals.vendor_statements_skydial where statement_month between substr('{FY}', 1, 7) and '{PERIOD}' group by 1""")
    for vend, beg, top, use, end in s:
        rows.append((vend, "Prepaid telephony credits (monthly statements)", float(beg), float(top), float(use), float(end or 0)))
    for vend, beg, use, end in ctx.q("""select vendor, (array_agg(beginning_commit order by usage_month))[1], sum(usage),
                                         max(case when usage_month = '{PERIOD}' then ending_commit end)
                                         from raw_vendor_portals.vendor_drawdown_reports where usage_month <= '{PERIOD}' group by 1"""):
        rows.append((vend, "Usage commitment (vendor drawdown report)", 0.0, float(beg), float(use), float(end or 0)))
    for vend, typ, amt in ctx.q("""select vendor, type, amount from netsuite_reports.vendor_deposits
                                   where paid_date <= date '{CLOSE}' and type <> 'Committed-use prepayment'"""):
        rows.append((vend, typ, 0.0, float(amt), 0.0, float(amt)))
    gl = ctx.gl_by.get(a, {})
    known = {x[0] for x in rows}
    rows += [(k, "In GL only - no vendor statement / prepayment support", 0.0, 0.0, 0.0, 0.0) for k in sorted(set(gl) - known)]
    r, diffs = 3, {}
    for vend, typ, beg, top, use, stmt in sorted(rows):
        r += 1
        put(ws, r, "A", vend, bold=True); put(ws, r, "B", typ)
        put(ws, r, "C", beg, MONEY); put(ws, r, "D", top, MONEY); put(ws, r, "E", use, MONEY)
        put(ws, r, "F", f"=C{r}+D{r}-E{r}", MONEY)
        put(ws, r, "G", stmt, MONEY)
        put(ws, r, "H", f"=F{r}-G{r}", MONEY)
        put(ws, r, "I", float(gl.get(vend, 0.0)), MONEY)
        put(ws, r, "J", f"=I{r}-G{r}", MONEY)
        diffs[(a, vend)] = f"J{r}"
    boxes(ws, 4, r, 10)
    ws.conditional_formatting.add(f"H4:H{r}", FormulaRule(formula=["ABS(H4)>=0.01"], fill=PatternFill("solid", fgColor=YELLOW)))
    r += 1
    total(ws, r, "Total", ["C", "D", "E", "F", "G", "H", "I", "J"], 4, r - 1)
    r += 2
    put(ws, r, "A", "Roll-forward vs statement: a non-zero amount means the vendor statements don't roll (e.g. a missing month).").font = Font(italic=True, color="595959")
    return {a: f"G{r - 2}"}, diffs


# ------------------------------------------------------------------ investments

def investments(ws, ctx, accts, sheet):
    title(ws, f"Investments - custodian statement at {ctx.close:%m/%d/%Y}",
          "Carried at amortized cost; classified short-term when maturing within 12 months of the balance sheet date.", 11)
    header(ws, 3, ["Holding", "Description", "Purchase Date", "Maturity Date", "Face Value", "Original Cost", "Amortized Cost",
                   "Fair Value", "Unrealized Gain / (Loss)", "Months to Maturity", "Classification"],
           [12, 52, 13, 13, 16, 16, 16, 16, 16, 12, 14])
    r = 3
    for hid, desc, pdate, mdate, face, cost, amort, fv in ctx.q("""
            select holding_id, description, purchase_date, maturity_date, face_value, original_cost, amortized_cost, fair_value
            from raw_bank.investment_statements
            where statement_date = (select max(statement_date) from raw_bank.investment_statements where statement_date <= date '{CLOSE}')
            order by maturity_date nulls last"""):
        r += 1
        put(ws, r, "A", hid); put(ws, r, "B", desc); put(ws, r, "C", v(pdate), DATE); put(ws, r, "D", v(mdate), DATE)
        put(ws, r, "E", v(face), MONEY); put(ws, r, "F", float(cost), MONEY); put(ws, r, "G", float(amort), MONEY); put(ws, r, "H", float(fv), MONEY)
        put(ws, r, "I", f"=H{r}-G{r}", MONEY)
        put(ws, r, "J", f'=IF(D{r}="","",(YEAR(D{r})-YEAR({ctx.CL}))*12+MONTH(D{r})-MONTH({ctx.CL}))')
        put(ws, r, "K", f'=IF(AND(D{r}<>"",J{r}<=12),"Short-term","Long-term")')
    boxes(ws, 4, r, 11)
    ws.conditional_formatting.add(f"I4:I{r}", FormulaRule(formula=["I4<-0.005"], fill=PatternFill("solid", fgColor=YELLOW)))
    last = r
    r += 2
    put(ws, r, "A", "Short-term investments (1500)", bold=True)
    put(ws, r, "G", f'=SUMIFS(G4:G{last},K4:K{last},"Short-term")', MONEY, bold=True)
    st = r
    r += 1
    put(ws, r, "A", "Long-term investments (1800)", bold=True)
    put(ws, r, "G", f'=SUMIFS(G4:G{last},K4:K{last},"Long-term")', MONEY, bold=True)
    return {"1500": f"G{st}", "1800": f"G{r}"}, {}


# ------------------------------------------------------------------ loan receivable

def loan_amortization(ws, ctx, accts, sheet):
    title(ws, f"Loan Receivable - amortization schedule (principal outstanding at {ctx.close:%m/%d/%Y})",
          "Principal outstanding = original principal less principal due on or before the close.", 9)
    header(ws, 3, ["Loan", "Borrower", "Payment #", "Due Date", "Payment", "Interest", "Principal", "Ending Principal", "Due by Close?"],
           [10, 16, 10, 12, 14, 14, 14, 16, 12])
    r = 3
    for loan, borrower, n, due, pay, intr, prin, end in ctx.q("select * from close_support.loan_amortization_schedule order by loan_id, payment_no"):
        r += 1
        put(ws, r, "A", loan); put(ws, r, "B", borrower); put(ws, r, "C", n); put(ws, r, "D", v(due), DATE)
        put(ws, r, "E", float(pay), MONEY); put(ws, r, "F", float(intr), MONEY); put(ws, r, "G", float(prin), MONEY); put(ws, r, "H", float(end), MONEY)
        put(ws, r, "I", f'=IF(D{r}<={ctx.CL},"Yes","No")')
    last = r
    boxes(ws, 4, last, 9)
    r += 2
    put(ws, r, "A", "Original principal", bold=True)
    put(ws, r, "H", "=H4+G4", MONEY)
    orig = r
    r += 1
    put(ws, r, "A", "Less: principal due on or before the close")
    put(ws, r, "H", f'=-SUMIFS(G4:G{last},I4:I{last},"Yes")', MONEY)
    r += 1
    put(ws, r, "A", f"Principal outstanding {ctx.close:%m/%d/%Y}", bold=True)
    put(ws, r, "H", f"=H{orig}+H{r - 1}", MONEY, bold=True).border = TOTAL_BORDER
    return {"1600": f"H{r}"}, {}


# ------------------------------------------------------------------ fixed assets

def fa_register(ws, ctx, accts, sheet):
    title(ws, f"Fixed Asset Register at {ctx.close:%m/%d/%Y}",
          "Straight-line, full month in the month placed in service, capped at useful life. Disposed assets listed separately.", 12)
    header(ws, 3, ["Asset", "Description", "Class", "GL Account", "In Service", "Cost", "Useful Life (Months)", "Monthly Depreciation",
                   "Months Depreciated", "Accumulated Depreciation", "Net Book Value", "Flag"],
           [11, 44, 22, 10, 12, 15, 10, 13, 11, 16, 15, 34])
    data = ctx.q("""select asset_id, description, asset_class, gl_account, in_service_date, cost, useful_life_months, monthly_depreciation, disposal_date
                    from netsuite_reports.fixed_asset_register where in_service_date <= date '{CLOSE}' order by gl_account, in_service_date""")
    active = [x for x in data if not x[8] or v(x[8]) > ctx.close]
    disposed = [x for x in data if x[8] and v(x[8]) <= ctx.close]
    r = 3
    for aid, desc, cls, gl, ins, cost, life, mdep, _ in active:
        r += 1
        put(ws, r, "A", aid); put(ws, r, "B", desc); put(ws, r, "C", cls); put(ws, r, "D", gl); put(ws, r, "E", v(ins), DATE)
        put(ws, r, "F", float(cost), MONEY); put(ws, r, "G", life); put(ws, r, "H", float(mdep), MONEY)
        put(ws, r, "I", f"=MAX(0,MIN(G{r},{months(f'E{r}', ctx.CL)}))")
        put(ws, r, "J", f"=H{r}*I{r}", MONEY)
        put(ws, r, "K", f"=F{r}-J{r}", MONEY)
        put(ws, r, "L", f'=IF(F{r}<0,"Negative cost - credit set up as asset",IF(F{r}<2500,"Below $2,500 capitalization threshold",""))')
    last = r
    boxes(ws, 4, last, 12)
    ws.conditional_formatting.add(f"L4:L{last}", FormulaRule(formula=['L4<>""'], fill=PatternFill("solid", fgColor=YELLOW)))
    r += 1
    total(ws, r, "Total active assets", ["F", "J", "K"], 4, last)
    r += 2
    out = {}
    for acct, label in (("1700", "Computer & server equipment (1700) - cost"), ("1710", "Furniture & fixtures (1710) - cost")):
        put(ws, r, "A", label, bold=True)
        put(ws, r, "F", f'=SUMIFS(F4:F{last},D4:D{last},"{acct}")', MONEY, bold=True)
        out[acct] = f"F{r}"
        r += 1
    put(ws, r, "A", "Accumulated depreciation (1750, credit)", bold=True)
    put(ws, r, "J", f"=-SUM(J4:J{last})", MONEY, bold=True)
    out["1750"] = f"J{r}"
    if disposed:
        r += 3
        section(ws, r, "Disposed per register (removed from the balances above)")
        r += 1
        header(ws, r, ["Asset", "Description", "Class", "GL Account", "In Service", "Cost", "", "Monthly Depreciation", "Disposal Date"])
        for aid, desc, cls, gl, ins, cost, life, mdep, disp in disposed:
            r += 1
            put(ws, r, "A", aid); put(ws, r, "B", desc); put(ws, r, "C", cls); put(ws, r, "D", gl); put(ws, r, "E", v(ins), DATE)
            put(ws, r, "F", float(cost), MONEY); put(ws, r, "H", float(mdep), MONEY); put(ws, r, "I", v(disp), DATE)
    return out, {}


# ------------------------------------------------------------------ lease (ASC 842)

def lease_schedule(ws, ctx, accts, sheet):
    title(ws, f"Operating Lease - ASC 842 schedule (balances at {ctx.close:%m/%d/%Y})",
          "Balances at the close are looked up from the schedule by month (current / noncurrent split per the schedule).", 10)
    terms = ctx.q("select lessor, premises, commencement_date, term_months, base_monthly_rent, annual_escalation, incremental_borrowing_rate from close_support.lease_terms")[0]
    for i, (lab, val) in enumerate(zip(["Lessor", "Premises", "Commencement", "Term (months)", "Base monthly rent", "Annual escalation", "IBR"], terms), start=3):
        put(ws, i, "A", lab, bold=True)
        put(ws, i, "B", v(val), DATE if lab == "Commencement" else (PCT if lab in ("Annual escalation", "IBR") else (MONEY if lab == "Base monthly rent" else None)))
    r = 11
    header(ws, r, ["Month", "Payment", "Interest Accretion", "Straight-line Cost", "ROU Amortization", "Lease Liability", "ROU Asset",
                   "Current Liability", "Noncurrent Liability"], [12, 15, 15, 15, 15, 16, 16, 16, 16])
    first = r + 1
    for row in ctx.q("select month, payment, interest_accretion, straight_line_lease_cost, rou_amortization, lease_liability_end, rou_asset_end, current_liability_end, noncurrent_liability_end from close_support.lease_schedule order by month"):
        r += 1
        put(ws, r, "A", row[0])
        for col, x in zip("BCDEFGHI", row[1:]):
            put(ws, r, col, float(x), MONEY)
    last = r
    boxes(ws, first, last, 9)
    rng = lambda col: f"{col}{first}:{col}{last}"  # noqa: E731
    r += 2
    put(ws, r, "A", f"Balances at {ctx.close:%m/%d/%Y}", bold=True)
    r += 1
    put(ws, r, "A", "ROU asset (1850)"); put(ws, r, "F", f'=SUMIFS({rng("G")},{rng("A")},"{ctx.period}")', MONEY, bold=True); rou = r
    r += 1
    put(ws, r, "A", "Lease liability - total"); put(ws, r, "F", f'=SUMIFS({rng("F")},{rng("A")},"{ctx.period}")', MONEY); liab = r
    r += 1
    put(ws, r, "A", "Lease liability - current (2400), per schedule"); put(ws, r, "F", f'=SUMIFS({rng("H")},{rng("A")},"{ctx.period}")', MONEY, bold=True); cur = r
    r += 1
    put(ws, r, "A", "Lease liability - noncurrent (2700), per schedule"); put(ws, r, "F", f'=SUMIFS({rng("I")},{rng("A")},"{ctx.period}")', MONEY, bold=True); nc = r
    r += 1
    put(ws, r, "A", "Check: current + noncurrent = total lease liability (must be 0)")
    put(ws, r, "F", f"=F{cur}+F{nc}-F{liab}", MONEY)
    r += 2
    out = {"1850": f"F{rou}"}
    put(ws, r, "A", "In GL sign (credit = negative):", bold=True)
    r += 1
    put(ws, r, "A", "2400 Lease liability - current"); put(ws, r, "F", f"=-F{cur}", MONEY); out["2400"] = f"F{r}"
    r += 1
    put(ws, r, "A", "2700 Lease liability - noncurrent"); put(ws, r, "F", f"=-F{nc}", MONEY); out["2700"] = f"F{r}"
    return out, {}


# ------------------------------------------------------------------ Ramp card payable

def ramp_statement(ws, ctx, accts, sheet):
    title(ws, f"Ramp Card Payable - statement reconciliation at {ctx.close:%m/%d/%Y}",
          "Statements not yet paid by autopay at the close are the liability; card activity not synced to NetSuite is listed below.", 7)
    header(ws, 3, ["Statement Month", "Charges", "Credits", "Statement Balance", "Autopay Date", "Paid by Close?", "Outstanding at Close"],
           [14, 16, 14, 18, 14, 14, 18])
    r = 3
    for m, ch, cr, bal, ap in ctx.q("select statement_month, charges, credits, statement_balance, autopay_date from raw_ramp.ramp_statements where statement_month >= substr('{FY}', 1, 7) and statement_month <= '{PERIOD}' order by 1"):
        r += 1
        put(ws, r, "A", m); put(ws, r, "B", float(ch), MONEY); put(ws, r, "C", float(cr), MONEY); put(ws, r, "D", float(bal), MONEY)
        put(ws, r, "E", v(ap), DATE); put(ws, r, "F", f'=IF(E{r}<={ctx.CL},"Yes","No")')
        put(ws, r, "G", f'=IF(F{r}="No",D{r},0)', MONEY)
    last = r
    boxes(ws, 4, last, 7)
    r += 1
    total(ws, r, "Ramp card payable at the close", ["G"], 4, last)
    tot = r
    r += 2
    ref = gl_sign_total(ws, r, "Balance per schedule (GL sign, credit)", f"G{tot}")
    r += 3
    section(ws, r, "Card activity not synced to NetSuite")
    r += 1
    header(ws, r, ["Date", "Merchant", "Cardholder", "GL Account", "Amount", "Sync Status", ""])
    for d, m, ch, gl, amt, st in ctx.q("select txn_date, merchant, cardholder, gl_account, amount, sync_status from raw_ramp.ramp_transactions where txn_date <= date '{CLOSE}' and sync_status <> 'Synced'"):
        r += 1
        put(ws, r, "A", v(d), DATE); put(ws, r, "B", m); put(ws, r, "C", ch); put(ws, r, "D", gl); put(ws, r, "E", float(amt), MONEY); put(ws, r, "F", st)
    return {"2010": ref}, {}


# ------------------------------------------------------------------ accruals (estimate / timesheets / usage less billed)

def _accrual(ws, ctx, a, title_text, sub, basis_label, data):
    """data: [(vendor, reference, basis_amount, billed)]; required accrual = MAX(0, basis - billed)."""
    title(ws, title_text, sub, 7)
    header(ws, 3, ["Vendor", "Reference / Period", basis_label, "Billed (posted by close)", "Required Accrual", "Booked in GL", "Under / (Over) Accrued"],
           [44, 30, 18, 18, 18, 18, 18])
    gl = ctx.gl_by.get(a, {})
    keys = sorted({d[0] for d in data} | set(gl))
    r, diffs = 3, {}
    for k in keys:
        rows = [d for d in data if d[0] == k] or [(k, "No support - GL only", 0.0, 0.0)]
        for i, (vend, ref, basis, billed) in enumerate(rows):
            r += 1
            put(ws, r, "A", vend, bold=True); put(ws, r, "B", ref)
            put(ws, r, "C", float(basis), MONEY); put(ws, r, "D", float(billed), MONEY)
            put(ws, r, "E", f"=MAX(0,C{r}-D{r})", MONEY)
            if i == 0:
                put(ws, r, "F", -float(gl.get(k, 0.0)), MONEY)           # booked accrual shown positive
                put(ws, r, "G", f"=E{r}-F{r}", MONEY, bold=True)        # = GL - schedule in GL sign
                diffs[(a, k)] = f"G{r}"
    last = r
    boxes(ws, 4, last, 7)
    ws.conditional_formatting.add(f"G4:G{last}", FormulaRule(formula=["ABS(G4)>=0.01"], fill=PatternFill("solid", fgColor=YELLOW)))
    r += 1
    total(ws, r, "Total", ["C", "D", "E", "F", "G"], 4, last)
    tot = r
    r += 2
    ref = gl_sign_total(ws, r, "Balance per schedule (GL sign, credit)", f"E{tot}")
    return {a: ref}, diffs


def accrued_legal(ws, ctx, accts, sheet):
    data = ctx.q("""select e.firm, e.service_month || ' - ' || e.matter, e.estimated_fees,
                           coalesce((select sum(amount) from netsuite_reports.ap_bills b where b.vendor = e.firm and b.service_period = e.service_month
                                     and b.gl_account = '6100' and b.gl_posting_date <= date '{CLOSE}'), 0)
                    from raw_vendor_portals.legal_fee_estimates e where e.service_month = '{PERIOD}'""")
    return _accrual(ws, ctx, "2100", f"Accrued Legal - fee estimate vs billed for {ctx.period}",
                    "Policy: accrue the law firm's month-end fee estimate less fees already billed for the month.", "Firm Estimate", data)


def accrued_consulting(ws, ctx, accts, sheet):
    data = ctx.q("""select t.consultant_firm, t.sow || ' (' || cast(t.hours as varchar) || ' h x ' || cast(t.rate as varchar) || ')', t.amount,
                           coalesce((select sum(amount) from netsuite_reports.ap_bills b where b.vendor = t.consultant_firm and b.service_period = t.service_month
                                     and b.gl_account = '6200' and b.gl_posting_date <= date '{CLOSE}'), 0)
                    from raw_vendor_portals.consulting_timesheets t where t.service_month = '{PERIOD}'""")
    return _accrual(ws, ctx, "2120", f"Accrued Consulting - approved timesheets vs billed for {ctx.period}",
                    "Policy: accrue approved hours x rate for the month less invoices received.", "Timesheets (Hours x Rate)", data)


def accrued_compute(ws, ctx, accts, sheet):
    data = ctx.q("""with u as (
                        select vendor, sum(usage_cost) as usage from raw_vendor_portals.compute_usage where usage_month = '{PERIOD}' and vendor <> 'Google Cloud' group by 1
                        union all
                        select 'Google Cloud', overage_billed from raw_vendor_portals.gcp_commitment_statement where usage_month = '{PERIOD}')
                    select u.vendor, 'Usage {PERIOD} per vendor dashboard', u.usage,
                           coalesce((select sum(amount) from netsuite_reports.ap_bills b where b.vendor = u.vendor and b.service_period = '{PERIOD}'
                                     and b.gl_account in ('5000','5005','5007','5010','5020','5030','5040') and b.gl_posting_date <= date '{CLOSE}'), 0)
                    from u""")
    return _accrual(ws, ctx, "2130", f"Accrued Compute / Cloud - vendor usage vs billed for {ctx.period}",
                    "Policy: accrue month-end usage per the vendor dashboard (GCP: usage above the commitment) less bills posted.", "Usage per Dashboard", data)


def accrued_wages(ws, ctx, accts, sheet):
    title(ws, f"Accrued Salaries & Wages - days worked but unpaid at {ctx.close:%m/%d/%Y}",
          "Payroll register by pay period (gross + employer taxes + benefits), prorated for the days worked through the close.", 10)
    header(ws, 3, ["Period Start", "Period End", "Pay Date", "Gross Wages", "Employer Taxes", "Benefits", "Total Payroll Cost",
                   "Days in Period", "Days Worked by Close", "Accrual"], [12, 12, 12, 16, 16, 16, 18, 10, 12, 18])
    r = 3
    for ps, pe, pd, g, t, b in ctx.q("""select period_start, period_end, pay_date, sum(gross_wages), sum(employer_taxes), sum(benefits)
                                         from raw_payroll.payroll_register_by_employee where period_start <= date '{CLOSE}' and pay_date > date '{CLOSE}'
                                         group by 1, 2, 3 order by 1"""):
        r += 1
        put(ws, r, "A", v(ps), DATE); put(ws, r, "B", v(pe), DATE); put(ws, r, "C", v(pd), DATE)
        put(ws, r, "D", float(g), MONEY); put(ws, r, "E", float(t), MONEY); put(ws, r, "F", float(b), MONEY)
        put(ws, r, "G", f"=D{r}+E{r}+F{r}", MONEY)
        put(ws, r, "H", f"=B{r}-A{r}+1")
        put(ws, r, "I", f"=MIN(H{r},{ctx.CL}-A{r}+1)")
        put(ws, r, "J", f"=G{r}*I{r}/H{r}", MONEY)
    boxes(ws, 4, r, 10)
    r += 1
    total(ws, r, "Total wage accrual", ["G", "J"], 4, r - 1)
    tot = r
    r += 2
    return {"2110": gl_sign_total(ws, r, "Balance per schedule (GL sign, credit)", f"J{tot}")}, {}


def accrued_benefits(ws, ctx, accts, sheet):
    title(ws, f"Accrued Benefits - payroll vs carrier invoices at {ctx.close:%m/%d/%Y}",
          "Benefits charged through payroll less carrier invoices for coverage since 1/1/2025 (the 12/31/2024 opening balance "
          "is a reconciling item on the face); census vs invoice headcount below.", 7)
    header(ws, 3, ["Component", "Source", "", "", "", "Amount", ""], [52, 40, 6, 6, 6, 18, 6])
    r = 4
    put(ws, r, "A", "Benefits charged through payroll since 1/1/2025 (credit)"); put(ws, r, "B", "Rippling payroll register")
    pb = ctx.q("select sum(benefits) from raw_payroll.payroll_register_by_employee where pay_date between date '2025-01-01' and date '{CLOSE}'")[0][0]
    put(ws, r, "F", -float(pb), MONEY)
    for prov, amt in ctx.q("""select provider, sum(amount) from raw_payroll.benefit_provider_invoices where coverage_month between '2025-01' and '{PERIOD}'
                              and provider in ('Cigna Healthcare', 'Principal Financial Group (401k)') group by 1 order by 1"""):
        r += 1
        put(ws, r, "A", f"Carrier invoices - {prov} (debit)"); put(ws, r, "B", "Carrier invoices")
        put(ws, r, "F", float(amt), MONEY)
    last = r
    boxes(ws, 4, last, 6)
    r += 1
    total(ws, r, "Balance per schedule (GL sign)", ["F"], 4, last)
    tot = r
    r += 3
    section(ws, r, "Census vs carrier invoices (people billed who are not active)")
    r += 1
    header(ws, r, ["Provider", "Coverage Month", "Invoice Amount", "Premium - Active per Census", "Premium - Not Active", "Variance", ""])
    c1 = r + 1
    for prov, m, inv, act, inact in ctx.q("""
            select i.provider, i.coverage_month, i.amount,
                   coalesce(sum(case when c.employment_status = 'Active' then c.premium end), 0),
                   coalesce(sum(case when c.employment_status <> 'Active' then c.premium end), 0)
            from raw_payroll.benefit_provider_invoices i
            left join raw_payroll.benefit_census c on c.provider = i.provider and c.coverage_month = i.coverage_month
            where i.coverage_month between substr('{FY}', 1, 7) and '{PERIOD}' and i.provider = 'Cigna Healthcare'
            group by 1, 2, 3 order by 2"""):
        r += 1
        put(ws, r, "A", prov); put(ws, r, "B", m); put(ws, r, "C", float(inv), MONEY); put(ws, r, "D", float(act), MONEY); put(ws, r, "E", float(inact), MONEY)
        put(ws, r, "F", f"=C{r}-D{r}", MONEY)
    if r >= c1:
        boxes(ws, c1, r, 6)
    return {"2115": f"F{tot}"}, {}


def partner_fees(ws, ctx, accts, sheet):
    title(ws, f"Accrued Partner Fees - fees per calculation less partner statements billed at {ctx.close:%m/%d/%Y}",
          "Fees accrue as revenue is recognized (per the partner fee calculation); partners bill quarterly in arrears.", 7)
    header(ws, 3, ["Partner", "Agreement Status", "Fee Basis / Rate", "Fees per Calculation (to date)", "Statements Billed (to date)", "Accrued Fees", ""],
           [32, 26, 52, 20, 20, 18, 4])
    r = 3
    for name, status, rate, fees, billed in ctx.q("""
            select a.partner_name, a.agreement_status, a.rate,
                   coalesce((select sum(partner_fee) from raw_partners.partner_fee_calculation f where f.partner_id = a.partner_id and f.period <= '{PERIOD}'), 0),
                   coalesce((select sum(amount) from netsuite_reports.ap_bills b where b.vendor = a.partner_name and b.gl_account = '2150' and b.gl_posting_date <= date '{CLOSE}'), 0)
            from raw_partners.partner_agreements a order by 1"""):
        r += 1
        put(ws, r, "A", name, bold=True); put(ws, r, "B", status); put(ws, r, "C", rate)
        put(ws, r, "D", float(fees), MONEY); put(ws, r, "E", float(billed), MONEY); put(ws, r, "F", f"=D{r}-E{r}", MONEY)
    boxes(ws, 4, r, 6)
    r += 1
    total(ws, r, "Total", ["D", "E", "F"], 4, r - 1)
    tot = r
    r += 2
    return {"2150": gl_sign_total(ws, r, "Balance per schedule (GL sign, credit)", f"F{tot}")}, {}


def customer_deposits(ws, ctx, accts, sheet):
    title(ws, f"Customer Deposits - listing at {ctx.close:%m/%d/%Y}",
          "Deposits received and not yet applied to an invoice are the liability; GL by customer and difference.", 10)
    header(ws, 3, ["Customer / Deposit", "Received", "Amount", "Applied To", "Applied Date", "Status at Close", "Unapplied Amount",
                   "Days Outstanding", "Per GL", "Difference"], [44, 12, 16, 14, 12, 16, 16, 12, 16, 16])
    a = "2250"
    deps = ctx.q("select customer_name, deposit_id, received_date, amount, applied_invoice_id, applied_date from netsuite_reports.customer_deposits where received_date <= date '{CLOSE}' order by 1, 3")
    by_c = {}
    for row in deps:
        by_c.setdefault(row[0], []).append(row)
    keys = sorted(set(by_c) | set(ctx.gl_by.get(a, {})))

    def lines(pr, k):
        r = pr
        for _, did, rec, amt, inv, appd in by_c.get(k, []):
            r += 1
            put(ws, r, "A", did, indent=2); put(ws, r, "B", v(rec), DATE); put(ws, r, "C", float(amt), MONEY)
            put(ws, r, "D", inv); put(ws, r, "E", v(appd), DATE)
            put(ws, r, "F", f'=IF(OR(E{r}="",E{r}>{ctx.CL}),"Unapplied","Applied")')
            put(ws, r, "G", f'=IF(F{r}="Unapplied",C{r},0)', MONEY)
            put(ws, r, "H", f'=IF(F{r}="Unapplied",{ctx.CL}-B{r},"")')
            ws.row_dimensions[r].outline_level = 1
        return r

    r, parties, diffs = party_rows(ws, 3, ctx, a, keys, lines, "I", "J", ["G"], sheet, 10)
    for pr in parties:
        put(ws, pr, "J", f"=I{pr}+G{pr}", MONEY, bold=True)     # GL (credit negative) less schedule (-unapplied)
    r += 1
    put(ws, r, "A", "Total", bold=True)
    for col in "GIJ":
        put(ws, r, col, "=" + "+".join(f"{col}{p}" for p in parties), MONEY, bold=True).border = TOTAL_BORDER
    tot = r
    r += 2
    ref = gl_sign_total(ws, r, "Balance per schedule (GL sign, credit)", f"G{tot}")
    return {a: ref}, {k: f"{c}{row}" for k, (row, c) in diffs.items()}


def income_tax(ws, ctx, accts, sheet):
    title(ws, f"Income Tax Payable - roll-forward to {ctx.close:%m/%d/%Y}",
          "Current tax provision by quarter (provision workpaper) less estimated payments; running balance in GL sign (credit = payable).", 6)
    header(ws, 3, ["Date", "Description", "Current Tax Provision", "Tax Payments", "Running Balance (GL sign)", "Source"], [12, 48, 18, 18, 20, 30])
    ev = [(v(d), f"Current tax provision {y} {qtr}", float(x), 0.0, "Tax provision workpaper")
          for y, qtr, d, x in ctx.q("select tax_year, quarter, quarter_end, current_tax_expense from close_support.tax_provision_workpaper where quarter_end <= date '{CLOSE}'")]
    ev += [(v(d), f"Payment - {desc}", 0.0, float(x), "Bank / tax payments")
           for d, desc, x in ctx.q("select payment_date, description, amount from netsuite_reports.tax_payments where payment_date <= date '{CLOSE}'")]
    r = 3
    for d, desc, prov, pay, src in sorted(ev):
        r += 1
        put(ws, r, "A", d, DATE); put(ws, r, "B", desc); put(ws, r, "C", prov, MONEY); put(ws, r, "D", pay, MONEY)
        put(ws, r, "E", (f"=E{r - 1}-C{r}+D{r}" if r > 4 else f"=-C{r}+D{r}"), MONEY); put(ws, r, "F", src)
    boxes(ws, 4, r, 6)
    last = r
    r += 1
    total(ws, r, "Totals", ["C", "D"], 4, last)
    put(ws, r, "E", f"=E{last}", MONEY, bold=True).border = TOTAL_BORDER
    return {"2300": f"E{r}"}, {}


def sales_tax(ws, ctx, accts, sheet):
    title(ws, f"Sales Tax Payable - by return period at {ctx.close:%m/%d/%Y}",
          "Tax collected per billing less tax paid with returns filed by the close; periods without a return use tax billed on invoices.", 10)
    header(ws, 3, ["State", "Period", "Agency", "Collected per Billing", "Reported on Return", "Paid", "Filed Date", "Status",
                   "Liability at Close", "Under / (Over) Reported"], [8, 10, 34, 18, 18, 16, 12, 18, 18, 18])
    rows = ctx.q("select state, period, agency, tax_collected_per_billing, tax_reported_on_return, tax_paid, filed_date, status from netsuite_reports.sales_tax_returns order by 2, 1")
    have = {(x[0], x[1]) for x in rows}
    extra = [(s, p, "(no return yet)", float(b), None, None, None, "Not yet filed") for s, p, b in ctx.q("""
            select c.ship_to_state, cast(year(i.invoice_date) as varchar) || '-Q' || cast(quarter(i.invoice_date) as varchar), sum(l.amount)
            from netsuite_reports.ar_invoice_lines l join netsuite_reports.ar_invoices i using (invoice_id)
            join netsuite_reports.customers c on c.customer_id = i.customer_id
            where l.element = 'Sales Tax' and i.invoice_date <= date '{CLOSE}' group by 1, 2""") if (s, p) not in have]
    r = 3
    for st, p, ag, col, rep, paid, fd, status in list(rows) + extra:
        r += 1
        put(ws, r, "A", st); put(ws, r, "B", p); put(ws, r, "C", ag)
        put(ws, r, "D", float(col), MONEY); put(ws, r, "E", v(rep), MONEY); put(ws, r, "F", v(paid), MONEY); put(ws, r, "G", v(fd), DATE); put(ws, r, "H", status)
        put(ws, r, "I", f'=D{r}-IF(AND(G{r}<>"",G{r}<={ctx.CL}),F{r},0)', MONEY)
        put(ws, r, "J", f'=IF(E{r}="","",D{r}-E{r})', MONEY)
    last = r
    boxes(ws, 4, last, 10)
    ws.conditional_formatting.add(f"J4:J{last}", FormulaRule(formula=["AND(J4<>\"\",ABS(J4)>=0.01)"], fill=PatternFill("solid", fgColor=YELLOW)))
    r += 1
    total(ws, r, "Total", ["D", "I"], 4, last)
    tot = r
    r += 2
    return {"2350": gl_sign_total(ws, r, "Balance per schedule (GL sign, credit)", f"I{tot}")}, {}


def deferred_tax(ws, ctx, accts, sheet):
    title(ws, f"Deferred Income Tax Liability - temporary differences to {ctx.close:%m/%d/%Y}",
          "Deferred tax = (tax depreciation - book depreciation) x statutory rate, cumulative by quarter.", 8)
    header(ws, 3, ["Year", "Quarter", "Book Depreciation", "Tax Depreciation (bonus)", "Temporary Difference", "Statutory Rate",
                   "Deferred Tax Expense", "Cumulative DTL"], [8, 9, 18, 20, 18, 12, 18, 18])
    r = 3
    for y, qtr, book, tax, rate in ctx.q("select tax_year, quarter, book_depreciation, tax_depreciation_bonus, statutory_rate from close_support.tax_provision_workpaper where quarter_end <= date '{CLOSE}' order by quarter_end"):
        r += 1
        put(ws, r, "A", y); put(ws, r, "B", qtr); put(ws, r, "C", float(book), MONEY); put(ws, r, "D", float(tax), MONEY)
        put(ws, r, "E", f"=D{r}-C{r}", MONEY); put(ws, r, "F", float(rate), PCT)
        put(ws, r, "G", f"=ROUND(E{r}*F{r},2)", MONEY)
        put(ws, r, "H", f"=H{r - 1}+G{r}" if r > 4 else f"=G{r}", MONEY)
    last = r
    boxes(ws, 4, last, 8)
    r += 1
    total(ws, r, "Total", ["E", "G"], 4, last)
    tot = r
    r += 2
    return {"2600": gl_sign_total(ws, r, "Balance per schedule (GL sign, credit)", f"G{tot}")}, {}


def equity(ws, ctx, accts, sheet):
    title(ws, f"Common Stock & APIC - equity roll-forward by financing round to {ctx.close:%m/%d/%Y}",
          "Carta cap table by share class and round (issuances, repurchases, secondary transfers), option exercises and cumulative "
          "ASC 718 stock compensation. Amount = shares x price per share.", 7)
    header(ws, 3, ["Share Class / Stakeholder", "Date", "Transaction Type", "Shares", "Price per Share", "Amount", "Source"],
           [44, 12, 30, 14, 14, 18, 22])
    rows = ctx.q("""select share_class, stakeholder_name, issue_date, stakeholder_type, shares, price_per_share
                    from raw_carta.equity_stakeholders where issue_date <= date '{CLOSE}' order by issue_date, stakeholder_id""")
    order = []
    for r_ in rows:
        if r_[0] not in order:
            order.append(r_[0])
    r, class_rows = 3, []
    for cls in order:
        r += 1
        cr = r
        put(ws, cr, "A", cls, bold=True)
        for c in range(1, 8):
            ws.cell(row=cr, column=c).fill = PatternFill("solid", fgColor=LIGHT)
        for cls_, name, d, typ, sh, price in rows:
            if cls_ != cls:
                continue
            r += 1
            put(ws, r, "A", name, indent=2); put(ws, r, "B", v(d), DATE); put(ws, r, "C", typ)
            put(ws, r, "D", sh, QTY); put(ws, r, "E", float(price), "0.0000"); put(ws, r, "F", f"=D{r}*E{r}", MONEY); put(ws, r, "G", "Carta cap table")
            ws.row_dimensions[r].outline_level = 1
        put(ws, cr, "D", f"=SUM(D{cr + 1}:D{r})", QTY, bold=True)
        put(ws, cr, "F", f"=SUM(F{cr + 1}:F{r})", MONEY, bold=True)
        class_rows.append(cr)
    r += 1
    er = r
    put(ws, er, "A", "Option exercises", bold=True)
    for c in range(1, 8):
        ws.cell(row=er, column=c).fill = PatternFill("solid", fgColor=LIGHT)
    for yr, n, sh, cash in ctx.q("select year(exercise_date), count(*), sum(shares_exercised), sum(cash_received) from raw_carta.equity_exercises where exercise_date <= date '{CLOSE}' group by 1 order by 1"):
        r += 1
        put(ws, r, "A", f"{yr}: {n} exercises", indent=2); put(ws, r, "C", "Option exercise"); put(ws, r, "D", sh, QTY)
        put(ws, r, "F", float(cash), MONEY); put(ws, r, "G", "Carta exercises")
        ws.row_dimensions[r].outline_level = 1
    put(ws, er, "D", f"=SUM(D{er + 1}:D{r})", QTY, bold=True)
    put(ws, er, "F", f"=SUM(F{er + 1}:F{r})", MONEY, bold=True)
    r += 1
    sr = r
    put(ws, sr, "A", "Stock-based compensation (ASC 718)", bold=True)
    for c in range(1, 8):
        ws.cell(row=sr, column=c).fill = PatternFill("solid", fgColor=LIGHT)
    for yr, amt in ctx.q("select substr(month, 1, 4), sum(expense) from raw_carta.equity_sbc_expense where month <= '{PERIOD}' group by 1 order by 1"):
        r += 1
        put(ws, r, "A", f"FY{yr}", indent=2); put(ws, r, "C", "Stock compensation expense"); put(ws, r, "F", float(amt), MONEY); put(ws, r, "G", "Carta ASC 718 report")
        ws.row_dimensions[r].outline_level = 1
    put(ws, sr, "F", f"=SUM(F{sr + 1}:F{r})", MONEY, bold=True)
    boxes(ws, 4, r, 7)
    r += 1
    put(ws, r, "A", "Total paid-in capital per Carta", bold=True)
    c = put(ws, r, "F", "=" + "+".join(f"F{x}" for x in class_rows + [er, sr]), MONEY, bold=True)
    c.border = TOTAL_BORDER
    tot = r
    r += 2
    ref = gl_sign_total(ws, r, "Balance per schedule (GL sign, credit)", f"F{tot}")
    # cap table summary by class (formulas)
    r += 3
    section(ws, r, "Cap table summary by share class")
    r += 1
    header(ws, r, ["Share Class", "", "", "Shares Outstanding", "", "Capital", ""])
    s1 = r + 1
    for cls, cr in zip(order, class_rows):
        r += 1
        put(ws, r, "A", cls); put(ws, r, "D", f"=D{cr}", QTY); put(ws, r, "F", f"=F{cr}", MONEY)
    boxes(ws, s1, r, 7)
    r += 1
    put(ws, r, "A", "Total", bold=True)
    put(ws, r, "D", f"=SUM(D{s1}:D{r - 1})", QTY, bold=True); put(ws, r, "F", f"=SUM(F{s1}:F{r - 1})", MONEY, bold=True)
    ws.sheet_properties.outlinePr.summaryBelow = False
    return {"3000": ref}, {}


def retained_earnings(ws, ctx, accts, sheet):
    title(ws, f"Retained Earnings - roll-forward to {ctx.close:%m/%d/%Y}",
          "FY2024 closing retained earnings (opening balance entry) plus prior fiscal years' net income (loss) closed on 1 January.", 6)
    header(ws, 3, ["Component", "Source", "", "", "", "Amount (GL sign)"], [52, 40, 4, 4, 4, 20])
    r = 4
    ob = ctx.q("select sum(debit - credit) from netsuite_reports.journal_entries where account = '3100' and je_id = 'JE-OB-20241231'")[0][0]
    put(ws, r, "A", "Retained earnings 12/31/2024"); put(ws, r, "B", "Opening balance entry"); put(ws, r, "F", float(ob), MONEY)
    for p, ni in ctx.q("select period, sum(ending_balance) from netsuite_reports.trial_balance_monthly where statement = 'PL' and substr(period, 6, 2) = '12' and period < '{PERIOD}' and period >= '2025-01' group by 1 order by 1"):
        r += 1
        put(ws, r, "A", f"FY{p[:4]} net income (loss) closed to retained earnings"); put(ws, r, "B", f"Trial balance {p} (P&L)"); put(ws, r, "F", float(ni), MONEY)
    boxes(ws, 4, r, 6)
    r += 1
    total(ws, r, "Retained earnings per roll-forward", ["F"], 4, r - 1)
    return {"3100": f"F{r}"}, {}


# ------------------------------------------------------------------ intercompany (counterparty confirmation)

def intercompany(ws, ctx, accts, sheet):
    title(ws, f"Intercompany - US books vs counterparty books at {ctx.close:%m/%d/%Y}",
          "Counterparty balances from each subsidiary's trial balance (outside provider), translated to USD: receivables / payables "
          "at the month-end closing rate, share capital at the historical rate (USD contributed).", 10)
    header(ws, 3, ["Counterparty", "Pair", "US Account", "US GL (USD)", "Counterparty Account", "Counterparty Balance (local)",
                   "Currency", "Rate", "Counterparty Balance (USD)", "Difference (should be 0)"],
           [34, 44, 11, 18, 13, 20, 10, 11, 20, 20])
    rows = ctx.q("""select e.entity_name, r.description, r.us_account, r.us_usd, r.sub_account, r.sub_local, e.functional_currency,
                           r.sub_usd, f.closing_rate
                    from consolidation.consol_ic_reconciliation r join entities.entities e using (entity_id)
                    join entities.fx_rates f on f.currency = e.functional_currency and f.period = '{PERIOD}'
                    where r.section = 'BALANCE' and r.statement = 'BS' order by r.sort""")
    r, by_acct = 3, {}
    for name, desc, ua, us, sa, local, ccy, sub_usd, rate in rows:
        r += 1
        put(ws, r, "A", name, bold=True); put(ws, r, "B", desc); put(ws, r, "C", ua); put(ws, r, "D", float(us), MONEY)
        put(ws, r, "E", sa); put(ws, r, "F", float(local), MONEY); put(ws, r, "G", ccy)
        if sa == "3000":                                        # historical rate: USD contributed
            put(ws, r, "I", float(sub_usd), MONEY)
            put(ws, r, "H", f"=IF(F{r}=0,0,I{r}/F{r})", "0.000000")
        else:
            put(ws, r, "H", float(rate), "0.000000")
            put(ws, r, "I", f"=ROUND(F{r}*H{r},2)", MONEY)
        put(ws, r, "J", f"=D{r}+I{r}", MONEY, bold=True)
        by_acct.setdefault(ua, []).append(r)
    last = r
    boxes(ws, 4, last, 10)
    ws.conditional_formatting.add(f"J4:J{last}", FormulaRule(formula=["ABS(J4)>=0.01"], fill=PatternFill("solid", fgColor=YELLOW)))
    r += 1
    total(ws, r, "Total", ["D", "I", "J"], 4, last)
    r += 2
    put(ws, r, "A", "Balance per counterparty books, in US GL sign (counterparty balance reversed):", bold=True)
    out = {}
    for a in sorted(by_acct):
        r += 1
        put(ws, r, "A", f"{a} {ctx.names.get(a, '')}", indent=1)
        put(ws, r, "F", "=" + "+".join(f"-I{x}" for x in by_acct[a]), MONEY, bold=True)
        out[a] = f"F{r}"
    r += 2
    put(ws, r, "A", "Differences are explained on the face (reconciling items) and in the Consolidation workbook's IC Reconciliation tab.").font = Font(italic=True, color="595959")
    return out, {}


SCHEDULES = {
    "recon_1000_cash_operating": ("Bank Rec", bank_rec),
    "recon_1010_cash_customer_deposits": ("Bank Rec", bank_rec),
    "recon_1200_unbilled_receivables": ("Unbilled Detail", unbilled),
    "recon_1250_2200_contract_balances": ("Contract Waterfall", contract_waterfall),
    "recon_1300_inventory": ("Inventory Count", inventory_count),
    "recon_1400_prepaid_expenses": ("Amortization Schedule", prepaid_amortization),
    "recon_1450_prepayments_deposits": ("Drawdown Roll-forward", prepayment_drawdown),
    "recon_1500_1800_investments": ("Investment Holdings", investments),
    "recon_1600_loan_receivable": ("Loan Amortization", loan_amortization),
    "recon_1700_1750_fixed_assets": ("FA Register", fa_register),
    "recon_1850_2400_2700_lease": ("ASC 842 Schedule", lease_schedule),
    "recon_1900_2900_intercompany": ("Counterparty Rec", intercompany),
    "recon_2010_ramp_card_payable": ("Statement Rec", ramp_statement),
    "recon_2100_accrued_legal": ("Accrual Calc", accrued_legal),
    "recon_2110_accrued_wages": ("Wage Accrual Calc", accrued_wages),
    "recon_2115_accrued_benefits": ("Benefits Rec", accrued_benefits),
    "recon_2120_accrued_consulting": ("Accrual Calc", accrued_consulting),
    "recon_2130_accrued_compute": ("Accrual Calc", accrued_compute),
    "recon_2150_accrued_partner_fees": ("Fee Accrual", partner_fees),
    "recon_2250_customer_deposits": ("Deposit Listing", customer_deposits),
    "recon_2300_income_tax_payable": ("Tax Roll-forward", income_tax),
    "recon_2350_sales_tax_payable": ("Sales Tax by Period", sales_tax),
    "recon_2600_deferred_tax": ("Deferred Tax Schedule", deferred_tax),
    "recon_3000_common_stock_apic": ("Equity Roll-forward", equity),
    "recon_3100_retained_earnings": ("RE Roll-forward", retained_earnings),
}
