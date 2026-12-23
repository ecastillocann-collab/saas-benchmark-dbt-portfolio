# Verified Peer-Group Findings — Public Software & SaaS Benchmark

All metrics below are computed directly from `main_marts.mart_saas_efficiency_scorecard` and `main_marts.fact_macro_monthly` (49 US-GAAP public software/SaaS peers, 1,583 company-quarters spanning `2018Q1`–`2026Q4`, verified Dec 22, 2026).

---

## 1. Top-Quartile Rule of 40 Leaders (`2026Q3`, Latest Full Quarter — 49/49 Peers Reported)

Rule of 40 (Operating Income basis) = `revenue_yoy_growth_pct + operating_margin_pct`.

| Rank | Ticker | Company | Peer Tier | Revenue ($M) | YoY Growth | Gross Margin | GAAP Op Margin | FCF Margin | SBC % Rev | R&D % Rev | Rule of 40 (OpInc) | Rule of 40 (FCF) |
| ---: | --- | --- | --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| 1 | **PLTR** | Palantir Technologies Inc. | Hyperscale & Platform | $2,313.4 | 95.87% | 83.43% | 46.89% | 51.72% | 13.78% | 9.50% | **142.76%** | 147.59% |
| 2 | **APP** | AppLovin Corp | Large-Cap SaaS | $2,184.8 | 55.50% | 88.98% | 78.22% | 65.40% | 3.85% | 4.66% | **133.72%** | 120.90% |
| 3 | **MSFT** | Microsoft Corp | Hyperscale & Platform | $92,279.0 | 18.80% | 67.79% | 49.76% | 20.19% | 3.40% | 9.80% | **68.56%** | 38.99% |
| 4 | **ORCL** | Oracle Corp | Hyperscale & Platform | $19,345.0 | 29.61% | — | 34.78% | -27.89% | 5.83% | 12.41% | **64.39%** | 1.72% |
| 5 | **FTNT** | Fortinet, Inc. | Cloud & Security | $2,078.4 | 20.49% | 78.95% | 33.89% | 42.43% | 3.85% | 10.27% | **54.38%** | 62.92% |
| 6 | **DOCN** | DigitalOcean Holdings, Inc. | DevOps & Data Infra | $321.2 | 39.87% | 50.15% | 10.28% | 42.87% | 11.22% | 18.30% | **50.15%** | 82.74% |
| 7 | **VEEV** | Veeva Systems Inc. | Large-Cap SaaS | $953.4 | 17.53% | 75.37% | 31.69% | 24.83% | 13.51% | 23.88% | **49.22%** | 42.36% |
| 8 | **U** | Unity Software Inc. | Vertical & Mid-Cap SaaS | $622.1 | 32.19% | 81.92% | 16.18% | 35.32% | 10.09% | 40.37% | **48.37%** | 67.51% |
| 9 | **CDNS** | Cadence Design Systems Inc. | Hyperscale & Platform | $1,633.3 | 21.99% | — | 26.25% | 22.16% | 8.86% | 32.91% | **48.24%** | 44.15% |
| 10 | **ADBE** | Adobe Inc. | Hyperscale & Platform | $6,760.0 | 12.89% | 88.71% | 34.82% | 36.07% | 7.97% | — | **47.71%** | 48.96% |
| 11 | **SHOP** | Shopify Inc. | Large-Cap SaaS | $3,742.0 | 31.58% | 47.59% | 15.18% | 21.81% | 3.74% | 13.28% | **46.76%** | 53.39% |
| 12 | **PAYC** | Paycom Software, Inc. | Vertical & Mid-Cap SaaS | $543.8 | 10.24% | 83.96% | 36.01% | 30.12% | 3.75% | 7.08% | **46.25%** | 40.36% |
| 13 | **ADSK** | Autodesk, Inc. | Hyperscale & Platform | $2,160.0 | 16.57% | 90.56% | 25.51% | 23.38% | 8.61% | 23.10% | **42.08%** | 39.95% |

**Takeaway:** Top-quartile leaders in `2026Q3` combine durable double-digit growth with GAAP operating profitability and disciplined SBC (< 14% of revenue across all 13 leaders; < 9% for 9 of 13). Notably, **ORCL** illustrates the divergence between GAAP operating margin (34.78%) and FCF margin (-27.89%) driven by heavy AI data-center CapEx, while **SHOP** (the Canadian large-cap benchmark) ranks #11 overall at 46.76% Rule of 40 with only 3.74% SBC intensity.

---

## 2. Interest-Rate Regime Shift & Software Employment Cycle (`2019Q1`–`2026Q3`)

Grouping all scored peer-quarters by quarterly average 10-Year Treasury yield (`DGS10`) reveals a structural pivot from growth-at-all-costs to operating-margin discipline:

| Rate Regime (`DGS10`) | Company-Quarters | Quarters | Median 10Y Yield | Median YoY Growth | Median Gross Margin | Median GAAP Op Margin | Median FCF Margin | Median R&D % Rev | Median SBC % Rev | Median Rule of 40 (OpInc) | Median Rule of 40 (FCF) | Median Software Emp YoY |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| **ZIRP (<2.0%)** | 451 | 11 | 1.38% | **30.36%** | 74.55% | **-1.65%** | 17.31% | 25.30% | 13.46% | 29.70% | 48.99% | **+11.84%** |
| **Hiking / Transition (2.0%–3.5%)** | 161 | 4 | 2.93% | **25.92%** | 73.73% | **-1.23%** | 14.22% | 24.85% | 15.54% | 26.30% | 43.73% | **+15.09%** |
| **Higher-for-Longer (>=3.5%)** | 774 | 17 | 4.26% | **17.36%** | 76.92% | **+7.24%** | **23.41%** | 23.73% | 15.56% | 24.43% | 42.26% | **+1.10%** |

**Takeaways:**
1. **Growth-to-margin rotation:** Moving from ZIRP (1.38% median 10Y) to Higher-for-Longer (4.26% median 10Y), median YoY revenue growth compressed by **-13.00 percentage points** (30.36% -> 17.36%), while median GAAP operating margin improved by **+8.89 pp** (-1.65% -> +7.24%) and median FCF margin expanded by **+6.10 pp** (17.31% -> 23.41%).
2. **Hiring cycle synchronization:** BLS Software Publishers employment (`CES5051320001`) expanded at **+11.84% YoY** during ZIRP and reached a **+15.09% YoY** median during early hiking, before decelerating sharply to **+1.10% YoY** in the Higher-for-Longer regime — directly explaining how peers expanded operating margins despite slower top-line growth.

---

## 3. Stock-Based Compensation (SBC) Drag on GAAP Operating Margin (TTM `2025Q4`–`2026Q3`)

Comparing GAAP operating margin against ex-SBC operating margin (`operating_margin_pct + sbc_pct_of_rev`) across peer tiers quantifies the dilution wedge between non-GAAP/FCF narratives and GAAP profitability:

| Peer Tier | TTM Company-Quarters | Median GAAP Op Margin | Median SBC % Rev | Median Ex-SBC Op Margin | Median FCF Margin |
| --- | ---: | ---: | ---: | ---: | ---: |
| **Cloud & Security** | 28 | -1.97% | **21.42%** | +20.85% | 27.53% |
| **DevOps & Data Infra** | 32 | +0.09% | **19.60%** | +18.95% | 22.55% |
| **Large-Cap SaaS** | 40 | +15.73% | **12.12%** | +29.46% | 25.91% |
| **Vertical & Mid-Cap SaaS** | 56 | +10.18% | **12.09%** | +26.12% | 26.68% |
| **Hyperscale & Platform** | 40 | +28.84% | **8.89%** | +37.18% | 30.99% |

**Highest SBC Intensity Peers in `2026Q3`:**
- **GTLB** (26.29% SBC; -14.00% GAAP op margin vs. +12.29% ex-SBC, 21.60% FCF margin)
- **SNOW** (25.31% SBC; -12.94% GAAP op margin vs. +12.37% ex-SBC, 9.55% FCF margin)
- **ZS** (24.55% SBC; -3.50% GAAP op margin vs. +21.05% ex-SBC, 45.73% FCF margin)
- **FROG** (23.33% SBC; -1.03% GAAP op margin vs. +22.29% ex-SBC, 37.11% FCF margin)
- **S** (22.68% SBC; -13.11% GAAP op margin vs. +9.57% ex-SBC, 10.48% FCF margin)

**Operational Recommendation:** Investors and FP&A teams benchmarking Cloud & Security or DevOps & Data Infra peers should evaluate **both** Rule of 40 (GAAP Operating Income) and Rule of 40 (FCF) side by side — relying on FCF margin alone masks a ~20% revenue equity-dilution transfer in those two tiers.
