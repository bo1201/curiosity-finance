-- 2110 Accrued Salaries & Wages: days worked but unpaid at the close (gross + employer taxes + benefits),
-- per the payroll register. Monthly accruals auto-reverse on day 1, so prior accruals should net to zero.
with pr as (
    select period_start, period_end, pay_date,
           sum(gross_wages) as gross, sum(employer_taxes) as taxes, sum(benefits) as benefits
    from {{ source('raw_payroll', 'payroll_register_by_employee') }}
    where period_start <= date '{{ close_date() }}' and pay_date > date '{{ close_date() }}'
    group by 1, 2, 3
),
src_k as (
    select '2110' as account, 'ACC-PR-' || '{{ close_period() }}' as key, 'ADP Payroll Services' as party, period_end as item_date,
           'PR-' || strftime(pay_date, '%Y%m%d') as reference,
           'Pay period ' || cast(period_start as varchar) || ' to ' || cast(period_end as varchar) || ', paid ' || cast(pay_date as varchar) as description,
           cast(date_diff('day', period_start, date '{{ close_date() }}') + 1 as varchar) || ' of ' || cast(date_diff('day', period_start, period_end) + 1 as varchar) || ' days worked by the close' as detail,
           -(gross + taxes + benefits) * (date_diff('day', period_start, date '{{ close_date() }}') + 1) / (date_diff('day', period_start, period_end) + 1) as amount
    from pr
),
gl_k as (
    -- the opening balance entry carries the Dec-2024 accrual, reversed as ACC-PR-2024-12-REV
    select account, case when je_id = 'JE-OB-20241231' then 'ACC-PR-2024-12' else regexp_replace(coalesce(reference, '(no reference)'), '-REV$', '') end as key, amount
    from ({{ recon_gl(['2110']) }})
)
{{ recon_output() }}
