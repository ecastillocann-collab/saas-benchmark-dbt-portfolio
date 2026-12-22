with aligned as (
    select * from {{ ref('int_fiscal_calendar_aligned') }}
),

companies as (
    select
        company_sk,
        cik,
        ticker
    from {{ ref('dim_company') }}
    where is_current = true
),

periods as (
    select calendar_quarter_key
    from {{ ref('dim_fiscal_period') }}
)

select
    a.cik || '|' || a.calendar_quarter_key as financial_quarter_sk,
    c.company_sk,
    a.cik,
    c.ticker,
    a.calendar_quarter_key,
    a.calendar_year,
    a.calendar_quarter,
    a.fiscal_year,
    a.fiscal_quarter,
    a.period_start_date,
    a.period_end_date,
    round(a.revenue_usd, 2) as revenue_usd,
    round(a.gross_profit_usd, 2) as gross_profit_usd,
    round(a.operating_income_usd, 2) as operating_income_usd,
    round(a.rd_expense_usd, 2) as rd_expense_usd,
    round(a.sbc_expense_usd, 2) as sbc_expense_usd,
    round(a.operating_cash_flow_usd, 2) as operating_cash_flow_usd,
    round(a.capex_usd, 2) as capex_usd,
    round(a.fcf_usd, 2) as fcf_usd,
    a.derivation_method,
    a.latest_accn,
    a.latest_filed_date
from aligned as a
join companies as c
  on a.cik = c.cik
join periods as p
  on a.calendar_quarter_key = p.calendar_quarter_key
order by c.ticker, a.calendar_year, a.calendar_quarter
