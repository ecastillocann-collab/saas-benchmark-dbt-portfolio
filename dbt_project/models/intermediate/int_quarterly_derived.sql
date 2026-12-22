with conformed as (
    select * from {{ ref('int_xbrl_conformed') }}
),

m3 as (
    select * from conformed where period_type = '3M'
),
m6 as (
    select * from conformed where period_type = '6M'
),
m9 as (
    select * from conformed where period_type = '9M'
),
fy as (
    select * from conformed where period_type = 'FY'
),

-- 1. Standalone 3M quarters reported directly in 10-Q / 10-K
-- Guard against SEC XBRL mis-tagging where a filer accidentally tags a full-year value
-- onto a Q4 3-month date range (e.g., ORCL FY19-FY22 Revenues = full-year total in Q4).
direct_3m as (
    select
        m3.cik,
        m3.ticker,
        m3.metric_name,
        m3.concept,
        m3.concept_priority,
        m3.start_date as period_start_date,
        m3.end_date as period_end_date,
        m3.val,
        m3.accn,
        m3.filed_date,
        'direct_3m' as derivation_method,
        1 as method_priority
    from m3
    left join fy
      on m3.cik = fy.cik
     and m3.metric_name = fy.metric_name
     and abs(datediff('day', m3.end_date, fy.end_date)) <= 5
    where not (
        m3.metric_name = 'revenue'
        and fy.val is not null
        and fy.val > 0
        and m3.val >= 0.90 * fy.val
    )
),

-- 2. Derived Q2 = 6M YTD - Q1 (3M)
derived_q2 as (
    select
        m6.cik,
        m6.ticker,
        m6.metric_name,
        m6.concept,
        m6.concept_priority,
        cast(q1.end_date + interval 1 day as date) as period_start_date,
        m6.end_date as period_end_date,
        m6.val - q1.val as val,
        m6.accn,
        m6.filed_date,
        'derived_6m_minus_3m' as derivation_method,
        2 as method_priority
    from m6
    join m3 as q1
      on m6.cik = q1.cik
     and m6.metric_name = q1.metric_name
     and abs(datediff('day', m6.start_date, q1.start_date)) <= 5
     and datediff('day', q1.end_date, m6.end_date) between 75 and 105
),

-- 3. Derived Q3 = 9M YTD - 6M YTD
derived_q3 as (
    select
        m9.cik,
        m9.ticker,
        m9.metric_name,
        m9.concept,
        m9.concept_priority,
        cast(m6.end_date + interval 1 day as date) as period_start_date,
        m9.end_date as period_end_date,
        m9.val - m6.val as val,
        m9.accn,
        m9.filed_date,
        'derived_9m_minus_6m' as derivation_method,
        2 as method_priority
    from m9
    join m6
      on m9.cik = m6.cik
     and m9.metric_name = m6.metric_name
     and abs(datediff('day', m9.start_date, m6.start_date)) <= 5
     and datediff('day', m6.end_date, m9.end_date) between 75 and 105
),

-- 4. Derived Q4 = FY - 9M YTD
derived_q4_from_9m as (
    select
        fy.cik,
        fy.ticker,
        fy.metric_name,
        fy.concept,
        fy.concept_priority,
        cast(m9.end_date + interval 1 day as date) as period_start_date,
        fy.end_date as period_end_date,
        fy.val - m9.val as val,
        fy.accn,
        fy.filed_date,
        'derived_fy_minus_9m' as derivation_method,
        2 as method_priority
    from fy
    join m9
      on fy.cik = m9.cik
     and fy.metric_name = m9.metric_name
     and abs(datediff('day', fy.start_date, m9.start_date)) <= 5
     and datediff('day', m9.end_date, fy.end_date) between 75 and 105
),

-- 5. Fallback Q4 = FY - (Q1 + Q2 + Q3) when 9M YTD is unavailable
fy_3q_agg as (
    select
        fy.cik,
        fy.ticker,
        fy.metric_name,
        fy.concept,
        fy.concept_priority,
        fy.start_date as fy_start_date,
        fy.end_date as fy_end_date,
        fy.val as fy_val,
        fy.accn,
        fy.filed_date,
        count(*) as q_count,
        sum(q.val) as sum_3q_val,
        max(q.end_date) as max_3q_end_date
    from fy
    join m3 as q
      on fy.cik = q.cik
     and fy.metric_name = q.metric_name
     and q.start_date >= fy.start_date - interval 5 day
     and q.end_date <= fy.end_date - interval 60 day
    group by 1, 2, 3, 4, 5, 6, 7, 8, 9, 10
    having count(*) = 3
),

derived_q4_from_3q as (
    select
        cik,
        ticker,
        metric_name,
        concept,
        concept_priority,
        cast(max_3q_end_date + interval 1 day as date) as period_start_date,
        fy_end_date as period_end_date,
        fy_val - sum_3q_val as val,
        accn,
        filed_date,
        'derived_fy_minus_3q' as derivation_method,
        3 as method_priority
    from fy_3q_agg
    where datediff('day', max_3q_end_date, fy_end_date) between 75 and 105
),

all_candidates as (
    select * from direct_3m
    union all
    select * from derived_q2
    union all
    select * from derived_q3
    union all
    select * from derived_q4_from_9m
    union all
    select * from derived_q4_from_3q
),

with_calendar as (
    select
        c.*,
        cast(
            cast(c.period_start_date as date)
            + cast(datediff('day', c.period_start_date, c.period_end_date) / 2 as integer)
            as date
        ) as period_midpoint
    from all_candidates as c
),

deduped as (
    select
        *,
        extract(year from period_midpoint)::integer as calendar_year,
        extract(quarter from period_midpoint)::integer as calendar_quarter,
        cast(extract(year from period_midpoint)::integer as varchar)
            || 'Q'
            || cast(extract(quarter from period_midpoint)::integer as varchar) as calendar_quarter_key,
        row_number() over (
            partition by
                cik,
                metric_name,
                extract(year from period_midpoint)::integer,
                extract(quarter from period_midpoint)::integer
            order by concept_priority asc, method_priority asc, filed_date desc, accn desc
        ) as rn
    from with_calendar
)

select
    cik,
    ticker,
    metric_name,
    concept,
    cast(period_start_date as date) as period_start_date,
    cast(period_end_date as date) as period_end_date,
    period_midpoint,
    calendar_year,
    calendar_quarter,
    calendar_quarter_key,
    val,
    derivation_method,
    accn,
    filed_date
from deduped
where rn = 1
  and calendar_year >= 2018
