-- 1250 Contract Assets / 2200 Deferred Revenue: contract waterfall, billed (invoice lines) vs recognized (revenue schedule).
-- Recognized ahead of billing = contract asset (debit); billed ahead of recognition = deferred revenue (credit).
-- Sales tax (2350), usage overage (billed out of 1200) and research-grant credits (4090) don't flow through deferred revenue.
with billed as (
    select l.contract_id, max(i.customer_name) as customer_name, sum(l.amount) as billed
    from {{ source('netsuite_reports', 'ar_invoice_lines') }} l
    join {{ source('netsuite_reports', 'ar_invoices') }} i using (invoice_id)
    where i.invoice_date <= date '{{ close_date() }}' and l.element not in ('Sales Tax', 'Usage', 'Research Grant Credit')
    group by 1
),
recognized as (
    select contract_id, max(customer_name) as customer_name, sum(amount) as recognized
    from {{ source('netsuite_reports', 'revenue_schedule') }}
    where period <= '{{ close_period() }}'
    group by 1
),
wf as (
    select coalesce(b.contract_id, r.contract_id) as contract_id, coalesce(b.customer_name, r.customer_name) as customer_name,
           coalesce(b.billed, 0) as billed, coalesce(r.recognized, 0) as recognized,
           coalesce(r.recognized, 0) - coalesce(b.billed, 0) as net
    from billed b full outer join recognized r on b.contract_id = r.contract_id
),
src_k as (
    select case when net > 0 then '1250' else '2200' end as account, customer_name as key, customer_name as party,
           cast(null as date) as item_date, contract_id as reference,
           'Billed ' || cast(round(billed, 2) as varchar) || ', recognized ' || cast(round(recognized, 2) as varchar) as description,
           case when net > 0 then 'Recognized ahead of billing' else 'Billed ahead of recognition' end as detail,
           net as amount
    from wf
),
-- contract assets are a month-end reclass out of deferred revenue, so match the two accounts together by customer
gl_k as (select '2200' as account, coalesce(party, '(no party)') as key, amount from ({{ recon_gl(['1250', '2200']) }})),
match_src as (select '2200' as account, key, party, item_date, reference, description, detail, amount from src_k)
{{ recon_output(src_match='match_src') }}
