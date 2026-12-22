-- Singular test: For every company fiscal year where all 4 standalone/derived quarters
-- exist for revenue and the FY row is from that year's primary 10-K (filed within 120 days
-- of fiscal year-end, excluding later-year comparative discontinued-operations restatements
-- such as SNPS FY2023 / APP FY2024), the sum of Q1+Q2+Q3+Q4 must reconcile within 1%
-- (or $5M) of the reported 10-K full-year revenue.
with fy_rev as (
    select
        cik,
        ticker,
        start_date as fy_start_date,
        end_date as fy_end_date,
        val as fy_revenue_usd,
        filed_date as fy_filed_date
    from {{ ref('int_xbrl_conformed') }}
    where metric_name = 'revenue'
      and period_type = 'FY'
      and val > 0
      and end_date >= date '2019-01-01'
      and datediff('day', end_date, filed_date) <= 120
),

q_rev as (
    select
        cik,
        period_start_date,
        period_end_date,
        val as q_revenue_usd,
        filed_date as q_filed_date
    from {{ ref('int_quarterly_derived') }}
    where metric_name = 'revenue'
),

reconciled as (
    select
        fy.cik,
        fy.ticker,
        fy.fy_start_date,
        fy.fy_end_date,
        fy.fy_revenue_usd,
        fy.fy_filed_date,
        max(q.q_filed_date) as max_q_filed_date,
        count(q.q_revenue_usd) as q_count,
        sum(q.q_revenue_usd) as sum_4q_revenue_usd,
        abs(sum(q.q_revenue_usd) - fy.fy_revenue_usd) as abs_diff_usd,
        abs(sum(q.q_revenue_usd) - fy.fy_revenue_usd) / fy.fy_revenue_usd as pct_diff
    from fy_rev as fy
    join q_rev as q
      on fy.cik = q.cik
     and q.period_start_date >= fy.fy_start_date - interval 7 day
     and q.period_end_date <= fy.fy_end_date + interval 7 day
    group by 1, 2, 3, 4, 5, 6
    having count(q.q_revenue_usd) = 4
       and max(q.q_filed_date) <= fy.fy_filed_date + interval 30 day
)

select *
from reconciled
where pct_diff > 0.01
  and abs_diff_usd > 5000000
