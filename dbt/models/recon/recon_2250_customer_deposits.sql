-- 2250 Customer Deposits: deposits received and not yet applied to an invoice at the close.
with src_k as (
    select '2250' as account, customer_name as key, customer_name as party, received_date as item_date, deposit_id as reference,
           'Deposit received ' || cast(received_date as varchar) as description,
           status || coalesce(' to ' || applied_invoice_id, '') as detail,
           -amount as amount
    from {{ source('netsuite_reports', 'customer_deposits') }}
    where received_date <= date '{{ close_date() }}' and (applied_date is null or applied_date > date '{{ close_date() }}')
),
gl_k as (select account, coalesce(party, '(no party)') as key, amount from ({{ recon_gl(['2250']) }}))
{{ recon_output() }}
