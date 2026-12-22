select
    md5(cik || '|' || cast(dbt_valid_from as varchar)) as company_sk,
    cik,
    ticker,
    company_name,
    sic,
    sic_description,
    fiscal_year_end,
    state_of_incorporation,
    exchange,
    peer_tier,
    dbt_valid_from,
    dbt_valid_to,
    (dbt_valid_to is null) as is_current
from {{ ref('snap_company_metadata') }}
