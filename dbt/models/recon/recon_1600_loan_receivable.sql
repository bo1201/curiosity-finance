-- 1600 Loan Receivable: amortization schedule principal after the last payment due on or before the close.
with sch as (select * from {{ source('close_support', 'loan_amortization_schedule') }} where due_date <= date '{{ close_date() }}'),
src_k as (
    select '1600' as account, loan_id as key, borrower as party, due_date as item_date, loan_id || '-P' || lpad(cast(payment_no as varchar), 2, '0') as reference,
           'Principal outstanding after payment ' || cast(payment_no as varchar) as description, null as detail, ending_principal as amount
    from sch qualify row_number() over (partition by loan_id order by payment_no desc) = 1
),
gl as ({{ recon_gl(['1600']) }}),
extra_k as (
    select '1600' as account, 'Payment not applied to the loan in GL' as item_type,
           s.loan_id || '-P' || lpad(cast(s.payment_no as varchar), 2, '0') as key,
           s.loan_id || '-P' || lpad(cast(s.payment_no as varchar), 2, '0') as reference,
           'Scheduled principal ' || cast(s.principal as varchar) || ' due ' || cast(s.due_date as varchar) || ' - check AR / cash' as description,
           s.principal as amount
    from sch s
    where s.due_date >= date '2025-01-01'
      and not exists (select 1 from gl g where g.reference = s.loan_id || '-P' || lpad(cast(s.payment_no as varchar), 2, '0'))
)
{{ recon_output(match=false, extra=true) }}
