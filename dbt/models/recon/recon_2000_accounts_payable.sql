-- 2000 Accounts Payable: open bills (posted on or before the close, unpaid at the close) by vendor.
with src_k as (
    select '2000' as account, vendor as key, vendor as party, gl_posting_date as item_date, bill_id as reference,
           coalesce(vendor_invoice_no, '') || ' ' || coalesce(description, '') as description,
           'Due ' || cast(due_date as varchar) || coalesce(' / PO ' || po_number, '') as detail,
           -amount as amount
    from {{ source('netsuite_reports', 'ap_bills') }}
    where gl_posting_date <= date '{{ close_date() }}' and (paid_date is null or paid_date > date '{{ close_date() }}')
),
gl_k as (select account, coalesce(party, '(no party)') as key, amount from ({{ recon_gl(['2000']) }}))
{{ recon_output() }}
