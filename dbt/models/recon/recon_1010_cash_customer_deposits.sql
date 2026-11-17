-- 1010 Cash - Customer Deposit Account: deposit-account bank statement; deposits should come in and sweep out.
with bank as (
    select * from {{ source('raw_bank', 'bank_statement_customer_deposits') }} where posted_date <= date '{{ close_date() }}'
),
src_k as (
    select '1010' as account, 'First Harbor Bank' as key, 'First Harbor Bank' as party, posted_date as item_date,
           bank_txn_id as reference, 'Deposit account balance per bank (last transaction ' || cast(posted_date as varchar) || ')' as description,
           null as detail, running_balance as amount
    from bank
    qualify row_number() over (order by posted_date desc, bank_txn_id desc) = 1
),
gl_r as (select reference, sum(amount) as amount from ({{ recon_gl(['1010']) }}) group by 1),
bk_r as (select reference, sum(amount) as amount from bank where posted_date >= date '2025-01-01' group by 1),   -- GL export starts 1/1/2025
extra_k as (
    select '1010' as account,
           case when b.reference is null then 'In GL, not in bank' when g.reference is null then 'In bank, not in GL' else 'Amount differs' end as item_type,
           coalesce(g.reference, b.reference) as key, coalesce(g.reference, b.reference) as reference,
           'Deposit account activity' as description, coalesce(g.amount, 0) - coalesce(b.amount, 0) as amount
    from gl_r g full outer join bk_r b on g.reference = b.reference
    where abs(coalesce(g.amount, 0) - coalesce(b.amount, 0)) > 0.005
    union all
    select '1010', 'Opening difference at 12/31/2024', 'OB-2024', 'OB-2024', 'Bank activity before the GL export (2024)',
           -(select coalesce(sum(amount), 0) from bank where posted_date < date '2025-01-01')
)
{{ recon_output(match=false, extra=true) }}
