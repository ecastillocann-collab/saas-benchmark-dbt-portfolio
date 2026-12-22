with macro_q as (
    select
        extract(year from month_date)::integer as calendar_year,
        extract(quarter from month_date)::integer as calendar_quarter,
        cast(extract(year from month_date)::integer as varchar)
            || 'Q'
            || cast(extract(quarter from month_date)::integer as varchar) as calendar_quarter_key,
        min(month_date) as quarter_start_date,
        cast(max(month_date) + interval 1 month - interval 1 day as date) as quarter_end_date,
        round(avg(dgs10_avg_pct), 4) as avg_dgs10_pct,
        round(avg(software_publishers_emp_k), 2) as avg_software_emp_k,
        round(avg(software_emp_yoy_pct), 2) as avg_software_emp_yoy_pct,
        round(avg(cpi_yoy_pct), 2) as cpi_yoy_pct
    from {{ ref('fact_macro_monthly') }}
    group by 1, 2, 3
)

select
    calendar_quarter_key,
    calendar_year,
    calendar_quarter,
    quarter_start_date,
    quarter_end_date,
    avg_dgs10_pct,
    case
        when avg_dgs10_pct < 2.0 then 'ZIRP (<2.0%)'
        when avg_dgs10_pct < 3.5 then 'Hiking / Transition (2.0%-3.5%)'
        else 'Higher-for-Longer (>=3.5%)'
    end as rate_regime,
    avg_software_emp_k,
    avg_software_emp_yoy_pct,
    cpi_yoy_pct
from macro_q
order by calendar_year, calendar_quarter
