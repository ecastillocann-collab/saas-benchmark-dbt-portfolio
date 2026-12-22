with base as (
    select
        cast(cik as varchar) as cik,
        upper(trim(cast(ticker as varchar))) as ticker,
        cast(taxonomy as varchar) as taxonomy,
        cast(concept as varchar) as concept,
        cast(unit as varchar) as unit,
        try_cast(start_date as date) as start_date,
        try_cast(end_date as date) as end_date,
        cast(val as double) as val,
        cast(accn as varchar) as accn,
        cast(fy as integer) as fy,
        cast(fp as varchar) as fp,
        cast(form as varchar) as form,
        try_cast(filed as date) as filed_date,
        cast(frame as varchar) as frame,
        cast(_ingested_at_utc as timestamp) as _ingested_at_utc
    from {{ source('raw', 'sec_company_facts') }}
    where val is not null
),

typed as (
    select
        *,
        datediff('day', start_date, end_date) + 1 as duration_days
    from base
    where start_date is not null
      and end_date is not null
      and end_date >= date '2017-01-01'
      and end_date <= current_date
)

select
    cik,
    ticker,
    taxonomy,
    concept,
    unit,
    start_date,
    end_date,
    duration_days,
    case
        when duration_days between 75 and 105 then '3M'
        when duration_days between 165 and 195 then '6M'
        when duration_days between 255 and 285 then '9M'
        when duration_days between 345 and 385 then 'FY'
        else 'OTHER'
    end as period_type,
    val,
    accn,
    fy,
    fp,
    form,
    filed_date,
    frame,
    _ingested_at_utc
from typed
