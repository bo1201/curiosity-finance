"""Single source of truth: which source system (warehouse schema) each table comes from.

Mirrors how a company that runs on NetSuite lands data in its warehouse:
  raw_netsuite      replica of NetSuite's SuiteAnalytics Connect tables (what Fivetran / Airbyte sync)
  netsuite_reports  saved searches / subledger reports exported from NetSuite (GL detail, TB, AR, AP, schedules)
  raw_salesforce    CRM / CPQ: contracts, amendments, order lines, ARR movements
  raw_product       product usage platform (customer usage statements)
  raw_ramp          Ramp card program
  raw_payroll       Rippling payroll and benefits
  raw_carta         Carta equity
  raw_bank          bank and investment custodian feeds
  raw_vendor_portals  vendor dashboards and statements (compute usage, drawdowns, legal estimates, timesheets)
  raw_partners      partner agreements and the revenue-share calculation
  close_support     spreadsheets accounting maintains for the close (lease, tax provision, counts, checklists)
"""
SOURCES = {
    "raw_netsuite": {
        "_dir": "netsuite",
        "_desc": "NetSuite SuiteAnalytics Connect replica (transaction, transactionline, transactionaccountingline, ...)",
        "tables": ["account", "accountingperiod", "classification", "customer", "department", "employee", "entity",
                   "subsidiary", "transaction", "transactionaccountingline", "transactionline", "vendor"],
    },
    "netsuite_reports": {
        "_desc": "Saved searches and subledger reports exported from NetSuite",
        "tables": ["journal_entries", "trial_balance_monthly", "chart_of_accounts", "departments", "customers", "vendors",
                   "products", "price_book", "ar_invoices", "ar_invoice_lines", "ar_receipts", "customer_deposits",
                   "research_grants", "ap_bills", "purchase_orders", "vendor_deposits", "revenue_schedule",
                   "billing_schedule", "unbilled_schedule", "prepaid_schedule", "fixed_asset_register",
                   "inventory_movements", "hardware_shipments", "sales_tax_returns", "tax_payments"],
    },
    "raw_salesforce": {
        "_desc": "CRM / CPQ: contracts, order lines, amendments, ARR movements",
        "tables": ["contracts", "contract_lines", "contract_amendments", "contract_templates", "arr_movements"],
    },
    "raw_product": {
        "_desc": "Product usage platform: encounter usage by customer",
        "tables": ["usage_statements"],
    },
    "raw_ramp": {
        "_desc": "Ramp card program: transactions, statements, funds",
        "tables": ["ramp_transactions", "ramp_statements", "ramp_funds"],
    },
    "raw_payroll": {
        "_desc": "Rippling payroll and benefits",
        "tables": ["employees", "salary_bands", "payroll_register", "payroll_register_by_employee",
                   "payroll_tax_benefit_rates", "benefit_census", "benefit_provider_invoices", "wa_payroll_tax_filings"],
    },
    "raw_carta": {
        "_desc": "Carta: cap table, grants, vesting, 409A, ASC 718 expense",
        "tables": ["equity_share_classes", "equity_stakeholders", "equity_option_grants", "equity_vesting_schedule",
                   "equity_409a_valuations", "equity_black_scholes_assumptions", "equity_sbc_expense",
                   "equity_sbc_cost_table", "equity_exercises"],
    },
    "raw_bank": {
        "_desc": "Bank and investment custodian feeds",
        "tables": ["bank_statement", "bank_statement_month_end_balances", "bank_statement_customer_deposits",
                   "investment_statements"],
    },
    "raw_vendor_portals": {
        "_desc": "Vendor dashboards and statements",
        "tables": ["compute_usage", "gcp_commitment_statement", "vendor_drawdown_reports", "vendor_statements_skydial",
                   "legal_fee_estimates", "consulting_timesheets", "partner_portal_submissions"],
    },
    "raw_partners": {
        "_desc": "Partner agreements, rate schedule, include list, attribution and the fee calculation",
        "tables": ["partner_agreements", "partner_rate_schedule", "partner_include_list", "customer_partner_attribution",
                   "partner_fee_calculation"],
    },
    "close_support": {
        "_desc": "Spreadsheets accounting maintains for the close",
        "tables": ["lease_terms", "lease_schedule", "loan_amortization_schedule", "tax_provision_workpaper",
                   "inventory_count_2026_10_31", "fixed_asset_additions_proposal", "recurring_vendor_expectations",
                   "control_checks_catalog"],
    },
}

# columns that must stay text (account numbers, department ids)
TEXT_COLUMNS = {"account", "acctnumber", "department_id", "revenue_account", "gl_account", "gl_account_booked"}

TABLE_SCHEMA = {t: s for s, v in SOURCES.items() for t in v["tables"]}


def csv_path(root, schema, table):
    import os
    d = SOURCES[schema].get("_dir", "data")
    name = table.replace("inventory_count_2026_10_31", "inventory_count_2026-10-31")
    return os.path.join(root, d, name + ".csv")
