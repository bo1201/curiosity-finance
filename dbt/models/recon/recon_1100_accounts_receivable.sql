-- 1100 Accounts Receivable: open invoices and credit memos (AR subledger) by customer, with aging.
with inv as (select * from {{ source('netsuite_reports', 'ar_invoices') }} where invoice_date <= date '{{ close_date() }}'),
paid as (
    select invoice_id, sum(amount) as paid from {{ source('netsuite_reports', 'ar_receipts') }}
    where receipt_date <= date '{{ close_date() }}' and invoice_id is not null group by 1
),
src_k as (
    select '1100' as account, i.customer_name as key, i.customer_name as party, i.invoice_date as item_date,
           i.invoice_id as reference, i.doc_type || ' ' || coalesce(i.contract_id, '') || ' due ' || cast(i.due_date as varchar) as description,
           -- aging bucket by days past due (credit memos aged too; credit balances are called out in the notes)
           case when date_diff('day', i.due_date, date '{{ close_date() }}') <= 0 then 'Current'
                when date_diff('day', i.due_date, date '{{ close_date() }}') <= 30 then '1-30 days past due'
                when date_diff('day', i.due_date, date '{{ close_date() }}') <= 60 then '31-60 days past due'
                when date_diff('day', i.due_date, date '{{ close_date() }}') <= 90 then '61-90 days past due'
                when date_diff('day', i.due_date, date '{{ close_date() }}') <= 120 then '91-120 days past due'
                else 'Over 120 days past due' end as detail,
           i.amount - coalesce(p.paid, 0) as amount
    from inv i left join paid p using (invoice_id)
    union all
    select '1100', customer_name, customer_name, receipt_date, receipt_id, 'Unapplied receipt', 'Unapplied cash', -amount
    from {{ source('netsuite_reports', 'ar_receipts') }}
    where receipt_date <= date '{{ close_date() }}' and invoice_id is null
),
gl_k as (select account, coalesce(party, '(no party)') as key, amount from ({{ recon_gl(['1100']) }})),
note_k as (
    select account, detail as item_type, detail as key, cast(count(*) as varchar) || ' items' as reference,
           'Escalate for collection / reserve review' as description, sum(amount) as amount
    from src_k where detail in ('91-120 days past due', 'Over 120 days past due') and amount > 0
    group by account, detail
    union all
    select account, 'Credit balance', key, reference, 'Customer credit balance (research grant / overpayment) - reclass or refund', amount
    from src_k where amount < 0
)
{{ recon_output(notes=true) }}
