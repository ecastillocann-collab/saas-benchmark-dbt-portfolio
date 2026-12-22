select
    cast(cik as varchar) as cik,
    trim(cast(entity_name as varchar)) as entity_name,
    cast(accn as varchar) as accn,
    try_cast(start_date as date) as start_date,
    try_cast(end_date as date) as end_date,
    cast(val as double) as revenue_usd,
    cast(frame as varchar) as frame,
    cast(concept as varchar) as concept,
    cast(_ingested_at_utc as timestamp) as _ingested_at_utc
from {{ source('raw', 'sec_frames_cy2025') }}
where cik is not null
  and val is not null
