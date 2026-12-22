select
    try_cast(observation_date as date) as observation_date,
    try_cast(nullif(nullif(trim(cast(dgs10_raw as varchar)), '.'), '') as double) as dgs10_pct,
    cast(_ingested_at_utc as timestamp) as _ingested_at_utc
from {{ source('raw', 'fred_dgs10') }}
where try_cast(observation_date as date) >= date '2017-01-01'
  and try_cast(nullif(nullif(trim(cast(dgs10_raw as varchar)), '.'), '') as double) is not null
