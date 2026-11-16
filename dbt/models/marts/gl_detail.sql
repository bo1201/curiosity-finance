-- Every GL line from the NetSuite GL detail saved search (opening balance entry + Jan-2025 onward).
select
    je_id, line_no, je_date, period, source, account, account_name,
    debit, credit, debit - credit as amount,
    department_id, department, department_category, product_id, product_name,
    party, memo, reference, created_by, approved_by, created_at
from {{ source('netsuite_reports', 'journal_entries') }}
