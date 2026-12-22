{% snapshot snap_financial_revisions %}

{{
    config(
      target_schema='snapshots',
      unique_key='revision_key',
      strategy='check',
      check_cols=['val', 'accn', 'filed_date', 'concept']
    )
}}

select
    cik || '|' || metric_name || '|' || period_type || '|' || cast(start_date as varchar) || '|' || cast(end_date as varchar) as revision_key,
    cik,
    ticker,
    metric_name,
    period_type,
    start_date,
    end_date,
    concept,
    val,
    accn,
    filed_date
from {{ ref('int_xbrl_conformed') }}
where metric_name in ('revenue', 'operating_income')
  and period_type in ('3M', 'FY')

{% endsnapshot %}
