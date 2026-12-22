with mapped as (
    select
        cik,
        ticker,
        concept,
        case
            when concept in (
                'RevenueFromContractWithCustomerExcludingAssessedTax',
                'Revenues',
                'SalesRevenueNet',
                'RevenueFromContractWithCustomerIncludingAssessedTax',
                'SalesRevenueServicesNet'
            ) then 'revenue'
            when concept = 'GrossProfit' then 'gross_profit'
            when concept in (
                'CostOfRevenue',
                'CostOfGoodsAndServicesSold',
                'CostOfServices',
                'CostOfGoodsAndServiceExcludingDepreciationDepletionAndAmortization'
            ) then 'cogs'
            when concept = 'OperatingIncomeLoss' then 'operating_income'
            when concept in (
                'ResearchAndDevelopmentExpense',
                'ResearchAndDevelopmentExpenseExcludingAcquiredInProcessCost'
            ) then 'rd_expense'
            when concept in (
                'ShareBasedCompensation',
                'AllocatedShareBasedCompensationExpense'
            ) then 'sbc_expense'
            when concept = 'NetCashProvidedByUsedInOperatingActivities' then 'operating_cash_flow'
            when concept in (
                'PaymentsToAcquirePropertyPlantAndEquipment',
                'PaymentsToAcquireProductiveAssets'
            ) then 'capex'
        end as metric_name,
        case concept
            -- Revenue priority
            when 'RevenueFromContractWithCustomerExcludingAssessedTax' then 1
            when 'Revenues' then 2
            when 'SalesRevenueNet' then 3
            when 'RevenueFromContractWithCustomerIncludingAssessedTax' then 4
            when 'SalesRevenueServicesNet' then 5
            -- Gross Profit
            when 'GrossProfit' then 1
            -- COGS priority
            when 'CostOfRevenue' then 1
            when 'CostOfGoodsAndServicesSold' then 2
            when 'CostOfServices' then 3
            when 'CostOfGoodsAndServiceExcludingDepreciationDepletionAndAmortization' then 4
            -- Operating Income
            when 'OperatingIncomeLoss' then 1
            -- R&D priority
            when 'ResearchAndDevelopmentExpense' then 1
            when 'ResearchAndDevelopmentExpenseExcludingAcquiredInProcessCost' then 2
            -- SBC priority
            when 'ShareBasedCompensation' then 1
            when 'AllocatedShareBasedCompensationExpense' then 2
            -- Cash Flow & CapEx
            when 'NetCashProvidedByUsedInOperatingActivities' then 1
            when 'PaymentsToAcquirePropertyPlantAndEquipment' then 1
            when 'PaymentsToAcquireProductiveAssets' then 2
            else 99
        end as concept_priority,
        period_type,
        start_date,
        end_date,
        duration_days,
        val,
        accn,
        fy,
        fp,
        form,
        filed_date
    from {{ ref('stg_sec_company_facts') }}
    where period_type in ('3M', '6M', '9M', 'FY')
),

deduped as (
    select
        *,
        row_number() over (
            partition by cik, metric_name, period_type, start_date, end_date
            order by concept_priority asc, filed_date desc, accn desc
        ) as rn
    from mapped
    where metric_name is not null
)

select
    cik,
    ticker,
    metric_name,
    concept,
    concept_priority,
    period_type,
    start_date,
    end_date,
    duration_days,
    val,
    accn,
    fy,
    fp,
    form,
    filed_date
from deduped
where rn = 1
