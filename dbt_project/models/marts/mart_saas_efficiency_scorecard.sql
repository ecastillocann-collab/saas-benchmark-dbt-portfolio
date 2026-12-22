with base as (
    select
        f.financial_quarter_sk,
        f.company_sk,
        f.cik,
        f.ticker,
        c.company_name,
        c.peer_tier,
        f.calendar_quarter_key,
        f.calendar_year,
        f.calendar_quarter,
        f.fiscal_year,
        f.fiscal_quarter,
        f.period_start_date,
        f.period_end_date,
        f.revenue_usd,
        f.gross_profit_usd,
        f.operating_income_usd,
        f.rd_expense_usd,
        f.sbc_expense_usd,
        f.operating_cash_flow_usd,
        f.capex_usd,
        f.fcf_usd,
        p.rate_regime,
        p.avg_dgs10_pct as dgs10_avg_pct,
        p.avg_software_emp_yoy_pct as software_emp_yoy_pct
    from {{ ref('fact_financials_quarterly') }} as f
    join {{ ref('dim_company') }} as c
      on f.company_sk = c.company_sk
    join {{ ref('dim_fiscal_period') }} as p
      on f.calendar_quarter_key = p.calendar_quarter_key
),

with_ratios as (
    select
        cur.*,
        case
            when prev.revenue_usd is not null and prev.revenue_usd > 0
                then round((cur.revenue_usd - prev.revenue_usd) / prev.revenue_usd * 100.0, 2)
            else null
        end as revenue_yoy_growth_pct,
        case
            when cur.gross_profit_usd is not null and cur.revenue_usd > 0
                then round(cur.gross_profit_usd / cur.revenue_usd * 100.0, 2)
            else null
        end as gross_margin_pct,
        case
            when cur.operating_income_usd is not null and cur.revenue_usd > 0
                then round(cur.operating_income_usd / cur.revenue_usd * 100.0, 2)
            else null
        end as operating_margin_pct,
        case
            when cur.fcf_usd is not null and cur.revenue_usd > 0
                then round(cur.fcf_usd / cur.revenue_usd * 100.0, 2)
            else null
        end as fcf_margin_pct,
        case
            when cur.rd_expense_usd is not null and cur.revenue_usd > 0
                then round(cur.rd_expense_usd / cur.revenue_usd * 100.0, 2)
            else null
        end as rd_pct_of_rev,
        case
            when cur.sbc_expense_usd is not null and cur.revenue_usd > 0
                then round(cur.sbc_expense_usd / cur.revenue_usd * 100.0, 2)
            else null
        end as sbc_pct_of_rev
    from base as cur
    left join base as prev
      on cur.cik = prev.cik
     and prev.calendar_year = cur.calendar_year - 1
     and prev.calendar_quarter = cur.calendar_quarter
),

with_r40 as (
    select
        *,
        case
            when revenue_yoy_growth_pct is not null and operating_margin_pct is not null
                then round(revenue_yoy_growth_pct + operating_margin_pct, 2)
            else null
        end as rule_of_40_op_inc,
        case
            when revenue_yoy_growth_pct is not null and fcf_margin_pct is not null
                then round(revenue_yoy_growth_pct + fcf_margin_pct, 2)
            else null
        end as rule_of_40_fcf
    from with_ratios
),

ranked as (
    select
        financial_quarter_sk,
        ntile(4) over (
            partition by calendar_quarter_key
            order by rule_of_40_op_inc desc
        ) as rule_of_40_quartile,
        rank() over (
            partition by calendar_quarter_key
            order by rule_of_40_op_inc desc
        ) as peer_rank_rule_of_40
    from with_r40
    where rule_of_40_op_inc is not null
)

select
    w.financial_quarter_sk,
    w.company_sk,
    w.cik,
    w.ticker,
    w.company_name,
    w.peer_tier,
    w.calendar_quarter_key,
    w.calendar_year,
    w.calendar_quarter,
    w.fiscal_year,
    w.fiscal_quarter,
    w.period_start_date,
    w.period_end_date,
    w.revenue_usd,
    w.revenue_yoy_growth_pct,
    w.gross_margin_pct,
    w.operating_margin_pct,
    w.fcf_margin_pct,
    w.rd_pct_of_rev,
    w.sbc_pct_of_rev,
    w.rule_of_40_op_inc,
    w.rule_of_40_fcf,
    r.rule_of_40_quartile,
    r.peer_rank_rule_of_40,
    w.rate_regime,
    w.dgs10_avg_pct,
    w.software_emp_yoy_pct
from with_r40 as w
left join ranked as r
  on w.financial_quarter_sk = r.financial_quarter_sk
order by w.calendar_year desc, w.calendar_quarter desc, r.peer_rank_rule_of_40 asc nulls last
