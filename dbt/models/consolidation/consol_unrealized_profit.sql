-- Unrealized profit on systems the US parent sold to Europe (Paris datacenter), eliminated in USD at the seller's margin.
-- Per asset: transfer price (affiliate fixed-asset register) less the US cost (NetSuite 5056 by invoice reference) = markup.
-- Sold this year: eliminate the intercompany revenue and cost and take the markup out of fixed assets.
-- Sold in a prior year: the markup sits in opening retained earnings.
-- Depreciation: the buyer depreciates the marked-up cost, so reverse markup / useful life per month (current year to P&L,
-- prior years to retained earnings) against accumulated depreciation.
with fa as (select * from {{ source('entities', 'ic_fixed_assets') }} where acquisition_date <= date '{{ close_date() }}'),
cost as (select reference, sum(debit - credit) as us_cost from {{ source('netsuite_reports', 'journal_entries') }}
         where account = '5056' and je_date <= date '{{ close_date() }}' group by 1),
months as (
    select fa.*, c.us_cost, fa.transfer_price_usd - c.us_cost as markup,
           -- months depreciated before this fiscal year / in this fiscal year
           greatest(0, least(fa.useful_life_months,
               (cast(substr('{{ fy_start_period() }}', 1, 4) as int) * 12 + cast(substr('{{ fy_start_period() }}', 6, 2) as int))
             - (cast(substr(fa.depreciation_start_period, 1, 4) as int) * 12 + cast(substr(fa.depreciation_start_period, 6, 2) as int)))) as months_prior,
           greatest(0, least(fa.useful_life_months,
               (cast(substr('{{ close_period() }}', 1, 4) as int) * 12 + cast(substr('{{ close_period() }}', 6, 2) as int))
             - (cast(substr(fa.depreciation_start_period, 1, 4) as int) * 12 + cast(substr(fa.depreciation_start_period, 6, 2) as int)) + 1)) as months_total
    from fa join cost c on c.reference = fa.invoice_reference
)
select entity_id, asset_id, description, invoice_reference, acquisition_date, depreciation_start_period, useful_life_months,
       transfer_price_usd, us_cost, markup, acquisition_date >= date '{{ fy_start() }}' as sold_this_year,
       months_prior, months_total - months_prior as months_this_year,
       round(markup / useful_life_months * months_prior, 2) as markup_depreciation_prior,
       round(markup / useful_life_months * (months_total - months_prior), 2) as markup_depreciation_this_year
from months
