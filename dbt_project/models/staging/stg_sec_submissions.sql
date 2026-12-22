select
    cast(cik as varchar) as cik,
    upper(trim(cast(ticker as varchar))) as ticker,
    trim(cast(company_name as varchar)) as company_name,
    trim(cast(sic as varchar)) as sic,
    trim(cast(sic_description as varchar)) as sic_description,
    trim(cast(fiscal_year_end as varchar)) as fiscal_year_end,
    trim(cast(state_of_incorporation as varchar)) as state_of_incorporation,
    trim(cast(exchange as varchar)) as exchange,
    trim(cast(peer_tier as varchar)) as peer_tier,
    cast(has_10k_filings as boolean) as has_10k_filings,
    cast(has_foreign_filings as boolean) as has_foreign_filings,
    cast(_ingested_at_utc as timestamp) as _ingested_at_utc
from {{ source('raw', 'sec_submissions') }}
where cik is not null
  and ticker is not null
