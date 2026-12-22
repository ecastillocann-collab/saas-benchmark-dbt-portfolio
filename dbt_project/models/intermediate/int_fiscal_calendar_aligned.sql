with q as (
    select * from {{ ref('int_quarterly_derived') }}
),

subs as (
    select
        cik,
        ticker,
        fiscal_year_end,
        coalesce(try_cast(substr(fiscal_year_end, 1, 2) as integer), 12) as fye_month
    from {{ ref('stg_sec_submissions') }}
),

pivoted as (
    select
        q.cik,
        max(q.ticker) as ticker,
        q.calendar_year,
        q.calendar_quarter,
        q.calendar_quarter_key,
        min(q.period_start_date) as period_start_date,
        max(q.period_end_date) as period_end_date,
        max(case when q.metric_name = 'revenue' then q.val end) as revenue_usd,
        max(case when q.metric_name = 'gross_profit' then q.val end) as gross_profit_raw_usd,
        max(case when q.metric_name = 'cogs' then q.val end) as cogs_usd,
        max(case when q.metric_name = 'operating_income' then q.val end) as operating_income_usd,
        max(case when q.metric_name = 'rd_expense' then q.val end) as rd_expense_usd,
        max(case when q.metric_name = 'sbc_expense' then q.val end) as sbc_expense_usd,
        max(case when q.metric_name = 'operating_cash_flow' then q.val end) as operating_cash_flow_usd,
        max(case when q.metric_name = 'capex' then q.val end) as capex_usd,
        max(case when q.metric_name = 'revenue' then q.derivation_method end) as revenue_derivation_method,
        max(q.accn) as latest_accn,
        max(q.filed_date) as latest_filed_date
    from q
    group by q.cik, q.calendar_year, q.calendar_quarter, q.calendar_quarter_key
),

with_fiscal as (
    select
        p.*,
        s.fye_month,
        -- Adjust 52/53-week calendar dates ending in the first 5 days of a month back to prior month
        case
            when extract(day from p.period_end_date) <= 5
                then p.period_end_date - interval 7 day
            else p.period_end_date
        end as eff_end_date
    from pivoted as p
    join subs as s
      on p.cik = s.cik
    where p.revenue_usd is not null
      and p.revenue_usd > 0
)

select
    cik,
    ticker,
    calendar_year,
    calendar_quarter,
    calendar_quarter_key,
    case
        when extract(month from eff_end_date)::integer > fye_month
            then extract(year from eff_end_date)::integer + 1
        else extract(year from eff_end_date)::integer
    end as fiscal_year,
    cast(
        ceil(
            (
                ((extract(month from eff_end_date)::integer - fye_month - 1) % 12 + 12) % 12 + 1
            ) / 3.0
        ) as integer
    ) as fiscal_quarter,
    period_start_date,
    period_end_date,
    revenue_usd,
    coalesce(gross_profit_raw_usd, revenue_usd - cogs_usd) as gross_profit_usd,
    operating_income_usd,
    rd_expense_usd,
    sbc_expense_usd,
    operating_cash_flow_usd,
    abs(capex_usd) as capex_usd,
    case
        when operating_cash_flow_usd is not null
            then operating_cash_flow_usd - coalesce(abs(capex_usd), 0.0)
        else null
    end as fcf_usd,
    coalesce(revenue_derivation_method, 'direct_3m') as derivation_method,
    latest_accn,
    latest_filed_date
from with_fiscal
