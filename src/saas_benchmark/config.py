"""Central configuration, peer universe, and XBRL concept list."""

from __future__ import annotations

from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parents[2]
DATA_DIR = REPO_ROOT / "data"
BRONZE_DIR = DATA_DIR / "bronze"
GOLD_DIR = DATA_DIR / "gold"
WAREHOUSE_PATH = DATA_DIR / "warehouse.duckdb"
MANIFEST_PATH = BRONZE_DIR / "manifest.json"

SEC_USER_AGENT = "ErickCastilloPortfolio/1.0 (ecastillocann@gmail.com)"
SEC_MIN_INTERVAL_SEC = 0.15

SEC_TICKERS_URL = "https://www.sec.gov/files/company_tickers_exchange.json"
SEC_SUBMISSIONS_URL = "https://data.sec.gov/submissions/CIK{cik10}.json"
SEC_COMPANYFACTS_URL = "https://data.sec.gov/api/xbrl/companyfacts/CIK{cik10}.json"
SEC_FRAMES_CY2025_URL = (
    "https://data.sec.gov/api/xbrl/frames/us-gaap/"
    "RevenueFromContractWithCustomerExcludingAssessedTax/USD/CY2025.json"
)

FRED_DGS10_URL = "https://fred.stlouisfed.org/graph/fredgraph.csv?id=DGS10"
BLS_API_URL = "https://api.bls.gov/publicAPI/v2/timeseries/data/"
BLS_SERIES_IDS = ["CES5051320001", "CUUR0000SA0"]
BLS_START_YEAR = "2017"
BLS_END_YEAR = "2026"

# 50 target public software / SaaS peers with peer-tier classification
PEER_UNIVERSE: dict[str, str] = {
    # Hyperscale / Platform
    "MSFT": "Hyperscale & Platform",
    "ORCL": "Hyperscale & Platform",
    "ADBE": "Hyperscale & Platform",
    "CRM": "Hyperscale & Platform",
    "INTU": "Hyperscale & Platform",
    "NOW": "Hyperscale & Platform",
    "SNPS": "Hyperscale & Platform",
    "CDNS": "Hyperscale & Platform",
    "ADSK": "Hyperscale & Platform",
    "PLTR": "Hyperscale & Platform",
    # Large-Cap SaaS
    "WDAY": "Large-Cap SaaS",
    "TEAM": "Large-Cap SaaS",
    "SHOP": "Large-Cap SaaS",
    "HUBS": "Large-Cap SaaS",
    "VEEV": "Large-Cap SaaS",
    "TTD": "Large-Cap SaaS",
    "APP": "Large-Cap SaaS",
    "PTC": "Large-Cap SaaS",
    "TYL": "Large-Cap SaaS",
    "MANH": "Large-Cap SaaS",
    # Cloud & Security
    "CRWD": "Cloud & Security",
    "PANW": "Cloud & Security",
    "FTNT": "Cloud & Security",
    "ZS": "Cloud & Security",
    "NET": "Cloud & Security",
    "OKTA": "Cloud & Security",
    "S": "Cloud & Security",
    # DevOps & Data Infra
    "SNOW": "DevOps & Data Infra",
    "DDOG": "DevOps & Data Infra",
    "MDB": "DevOps & Data Infra",
    "GTLB": "DevOps & Data Infra",
    "ESTC": "DevOps & Data Infra",
    "CFLT": "DevOps & Data Infra",
    "FROG": "DevOps & Data Infra",
    "DOCN": "DevOps & Data Infra",
    "IOT": "DevOps & Data Infra",
    # Vertical & Mid-Cap SaaS
    "DOCU": "Vertical & Mid-Cap SaaS",
    "TWLO": "Vertical & Mid-Cap SaaS",
    "BILL": "Vertical & Mid-Cap SaaS",
    "PCOR": "Vertical & Mid-Cap SaaS",
    "WK": "Vertical & Mid-Cap SaaS",
    "FIVN": "Vertical & Mid-Cap SaaS",
    "BOX": "Vertical & Mid-Cap SaaS",
    "DBX": "Vertical & Mid-Cap SaaS",
    "ZM": "Vertical & Mid-Cap SaaS",
    "GWRE": "Vertical & Mid-Cap SaaS",
    "PAYC": "Vertical & Mid-Cap SaaS",
    "PCTY": "Vertical & Mid-Cap SaaS",
    "U": "Vertical & Mid-Cap SaaS",
    "PATH": "Vertical & Mid-Cap SaaS",
}

# Curated US-GAAP XBRL concepts required for conformed SaaS financial metrics
US_GAAP_CONCEPTS: tuple[str, ...] = (
    # Revenue (in priority order)
    "RevenueFromContractWithCustomerExcludingAssessedTax",
    "Revenues",
    "SalesRevenueNet",
    "RevenueFromContractWithCustomerIncludingAssessedTax",
    "SalesRevenueServicesNet",
    # Gross Profit & Cost of Revenue
    "GrossProfit",
    "CostOfGoodsAndServicesSold",
    "CostOfRevenue",
    "CostOfServices",
    "CostOfGoodsAndServiceExcludingDepreciationDepletionAndAmortization",
    # Operating Income
    "OperatingIncomeLoss",
    # Research & Development
    "ResearchAndDevelopmentExpense",
    "ResearchAndDevelopmentExpenseExcludingAcquiredInProcessCost",
    # Stock-Based Compensation
    "ShareBasedCompensation",
    "AllocatedShareBasedCompensationExpense",
    # Cash Flow & CapEx
    "NetCashProvidedByUsedInOperatingActivities",
    "PaymentsToAcquirePropertyPlantAndEquipment",
    "PaymentsToAcquireProductiveAssets",
)

ALLOWED_FORMS: tuple[str, ...] = ("10-K", "10-Q", "10-K/A", "10-Q/A")
