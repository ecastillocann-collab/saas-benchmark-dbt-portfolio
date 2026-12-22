with fred_monthly as (
    select
        strftime(date_trunc('month', observation_date), '%Y-%m') as month_key,
        cast(date_trunc('month', observation_date) as date) as month_date,
        round(avg(dgs10_pct), 4) as dgs10_avg_pct,
        round(arg_max(dgs10_pct, observation_date), 4) as dgs10_eop_pct
    from {{ ref('stg_fred_dgs10') }}
    group by 1, 2
),

bls_emp as (
    select
        month_key,
        month_date,
        series_value as software_publishers_emp_k
    from {{ ref('stg_bls_series') }}
    where series_id = 'CES5051320001'
),

bls_cpi as (
    select
        month_key,
        month_date,
        series_value as cpi_index
    from {{ ref('stg_bls_series') }}
    where series_id = 'CUUR0000SA0'
),

joined as (
    select
        f.month_key,
        f.month_date,
        f.dgs10_avg_pct,
        f.dgs10_eop_pct,
        e.software_publishers_emp_k,
        c.cpi_index,
        case
            when f.dgs10_avg_pct < 2.0 then 'ZIRP (<2.0%)'
            when f.dgs10_avg_pct < 3.5 then 'Hiking / Transition (2.0%-3.5%)'
            else 'Higher-for-Longer (>=3.5%)'
        end as rate_regime
    from fred_monthly as f
    left join bls_emp as e
      on f.month_key = e.month_key
    left join bls_cpi as c
      on f.month_key = c.month_key
)

select
    cur.month_key,
    cur.month_date,
    cur.dgs10_avg_pct,
    cur.dgs10_eop_pct,
    cur.software_publishers_emp_k,
    case
        when prev.software_publishers_emp_k is not null and prev.software_publishers_emp_k != 0
            then round(
                (cur.software_publishers_emp_k - prev.software_publishers_emp_k)
                / prev.software_publishers_emp_k * 100.0,
                2
            )
        else null
    end as software_emp_yoy_pct,
    cur.cpi_index,
    case
        when prev.cpi_index is not null and prev.cpi_index != 0
            then round(
                (cur.cpi_index - prev.cpi_index) / prev.cpi_index * 100.0,
                2
            )
        else null
    end as cpi_yoy_pct,
    cur.rate_regime
from joined as cur
left join joined as prev
  on prev.month_date = cur.month_date - interval 1 year
where cur.month_date >= date '2018-01-01'
order by cur.month_date
