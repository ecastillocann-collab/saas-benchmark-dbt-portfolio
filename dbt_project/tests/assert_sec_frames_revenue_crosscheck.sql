-- Singular test: Cross-check our conformed FY revenue against SEC EDGAR XBRL Frames CY2025
-- for all matched peers whose primary revenue tag is RevenueFromContractWithCustomerExcludingAssessedTax.
-- Any discrepancy > 1% (and > $5M) fails the build.
with frames as (
    select
        f.cik,
        s.ticker,
        f.start_date,
        f.end_date,
        f.revenue_usd as frames_revenue_usd
    from {{ ref('stg_sec_frames_cy2025') }} as f
    join {{ ref('stg_sec_submissions') }} as s
      on f.cik = s.cik
),

conformed_fy as (
    select
        cik,
        start_date,
        end_date,
        val as conformed_revenue_usd
    from {{ ref('int_xbrl_conformed') }}
    where metric_name = 'revenue'
      and period_type = 'FY'
      and concept = 'RevenueFromContractWithCustomerExcludingAssessedTax'
),

compared as (
    select
        fr.cik,
        fr.ticker,
        fr.end_date,
        fr.frames_revenue_usd,
        cf.conformed_revenue_usd,
        abs(fr.frames_revenue_usd - cf.conformed_revenue_usd) as abs_diff_usd,
        abs(fr.frames_revenue_usd - cf.conformed_revenue_usd) / nullif(fr.frames_revenue_usd, 0) as pct_diff
    from frames as fr
    join conformed_fy as cf
      on fr.cik = cf.cik
     and abs(datediff('day', fr.end_date, cf.end_date)) <= 7
)

select *
from compared
where pct_diff > 0.01
  and abs_diff_usd > 5000000
