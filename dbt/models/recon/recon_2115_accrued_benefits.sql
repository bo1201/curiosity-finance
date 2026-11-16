-- 2115 Accrued Benefits (Cigna / Principal): benefits charged through payroll less carrier invoices for coverage to date.
-- A debit balance means carriers billed more than payroll withheld/accrued (check census vs invoice headcount).
with pay as (
    select sum(benefits) as benefits from {{ source('raw_payroll', 'payroll_register_by_employee') }} where pay_date <= date '{{ close_date() }}' and pay_date >= date '2025-01-01'
),
inv as (
    select provider, sum(amount) as billed, count(*) as invoices
    from {{ source('raw_payroll', 'benefit_provider_invoices') }}
    where coverage_month <= '{{ close_period() }}' and coverage_month >= '2025-01' and provider in ('Cigna Healthcare', 'Principal Financial Group (401k)')
    group by 1
),
src_k as (
    select '2115' as account, 'Payroll' as key, 'Benefit providers' as party, date '{{ close_date() }}' as item_date, 'PAYROLL-BENEFITS' as reference,
           'Benefits charged through payroll since 1/1/2025' as description, null as detail, -benefits as amount from pay
    union all
    select '2115', provider, provider, date '{{ close_date() }}', 'CARRIER-INVOICES', 'Carrier invoices for coverage since Jan-2025',
           cast(invoices as varchar) || ' invoices', billed from inv
),
gl_open as (select sum(amount) as amount from ({{ recon_gl(['2115']) }}) where je_id = 'JE-OB-20241231'),
extra_k as (
    select '2115' as account, 'Opening balance 12/31/2024' as item_type, 'OB-2024' as key, 'JE-OB-20241231' as reference,
           'Balance carried in from FY2024' as description, amount from gl_open
),
note_k as (
    select '2115' as account, 'Carrier billing for people not active per census' as item_type, provider as key, 'CENSUS' as reference,
           cast(count(*) as varchar) || ' premium-months billed for employees not active - request credit' as description, sum(premium) as amount
    from {{ source('raw_payroll', 'benefit_census') }}
    where coverage_month <= '{{ close_period() }}' and coverage_month >= '2025-01' and employment_status <> 'Active'
    group by provider
)
{{ recon_output(match=false, extra=true, notes=true) }}
