{% snapshot snap_company_metadata %}

{{
    config(
      target_schema='snapshots',
      unique_key='cik',
      strategy='check',
      check_cols=[
        'company_name',
        'ticker',
        'sic',
        'sic_description',
        'fiscal_year_end',
        'state_of_incorporation',
        'exchange',
        'peer_tier'
      ]
    )
}}

select
    cik,
    ticker,
    company_name,
    sic,
    sic_description,
    fiscal_year_end,
    state_of_incorporation,
    exchange,
    peer_tier
from {{ ref('stg_sec_submissions') }}

{% endsnapshot %}
