with parsed as (
    select
        cast(series_id as varchar) as series_id,
        cast(year as integer) as year,
        cast(period as varchar) as period,
        cast(substr(period, 2, 2) as integer) as month,
        make_date(cast(year as integer), cast(substr(period, 2, 2) as integer), 1) as month_date,
        cast(value as double) as series_value,
        cast(footnotes as varchar) as footnotes,
        cast(_ingested_at_utc as timestamp) as _ingested_at_utc
    from {{ source('raw', 'bls_series') }}
    where period like 'M%'
      and period != 'M13'
      and value is not null
)

select
    series_id,
    year,
    month,
    month_date,
    strftime(month_date, '%Y-%m') as month_key,
    series_value,
    footnotes,
    _ingested_at_utc
from parsed
