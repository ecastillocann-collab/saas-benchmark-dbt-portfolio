select
    month_key,
    month_date,
    extract(year from month_date)::integer as year,
    extract(month from month_date)::integer as month,
    rate_regime
from {{ ref('fact_macro_monthly') }}
order by month_date
