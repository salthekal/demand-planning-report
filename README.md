# Demand planning report: forecast accuracy, bias and exceptions in Streamlit

A small planning reporting app on **real sales data**: 1.07 million invoice lines from a European giftware wholesaler (UCI Online Retail II, Dec 2009 to Dec 2011), turned into weekly demand for 4,835 products in two markets (United Kingdom and Rest of Europe).

The question a planning team asks every week: **how good are our forecasts, where are they biased, and which products need a planner's attention?** The app answers it from a SQL database (DuckDB, standing in for Snowflake), with written metric definitions, reconciliation tests and a runbook, the way a reporting tool should be handed over.

![Short tour of the app](outputs/app_tour.gif)

*The screens are from the working app; loading time is cut and the captions were added. Full page: [app_screenshot.png](outputs/app_screenshot.png).*

## What I found

| | Result |
|---|---|
| Orders later cancelled but still in the sales data | 6,332 lines, 401,234 units (3.6% of demand) |
| Effect of removing them on A-item forecasts (8-week average, 1 week ahead) | error 89.2% to 82.0%, bias +9.2% to +2.6% |
| Best simple method for A items | 8-week average: 82.0% weekly error, 61.3% over a 4-week bucket |
| "Same week last year" method | worse: +17% bias, because 2011 demand did not repeat 2010 |
| Error by demand pattern (A items) | stable (X) 43%, variable (Y) 64%, erratic (Z) 104% |
| A-item volume that comes from erratic (Z) products | 48% |
| A-item products with bias over 20% | 361 of 1,468, 14.7% of A volume: the exception list |

**What this means for a planner**
- **Clean demand before judging forecasts.** The single biggest "error" in the first run was one 74,215-unit order of storage jars that was cancelled the same day. Removing sales that were later cancelled took 7 points off the forecast error with no change to the method.
- **Accuracy depends more on the product than on the method.** Stable products are forecast at 43% error, erratic ones above 100%. Half of A volume is erratic, so the gains are in how those are planned (safety stock, minimum orders, talking to sales), not in a fancier formula.
- **Last year is not always a good guide.** The seasonal method over-forecast by 17%, so a planner should check it against recent weeks before trusting it.
- **Work the exception list, not the whole range.** 361 products carry most of the bias; the app lists them, worst first, with a CSV download.

## How it works

```
Raw invoice lines (UCI Online Retail II)
  -> src/build_db.py   cleaning rules, weekly demand, DuckDB tables
  -> src/forecast.py   rolling snapshots: 49 weekly origins x 3 methods x lags 1 to 4 (4.4M forecasts), ABC/XYZ segments
  -> src/metrics.sql   one place for every metric (WMAPE, bias) as SQL views
  -> src/app.py        Streamlit report: filters, KPIs, forecast vs sales chart, error by type of demand, biggest misses, one-product view, CSV export
  -> tests/            reconciliation and logic checks (pytest)
```

Definitions are in [docs/METRICS.md](docs/METRICS.md) and refresh steps in [docs/RUNBOOK.md](docs/RUNBOOK.md).

## How I built this with AI

- **Scoping.** I used Claude to turn a planning reporting and automation job description into a small project: a report a demand planning team would actually use, built the way that job asks (AI-assisted, but with the business logic, data quality and testing owned by me).
- **Code.** The AI drafted the cleaning, the forecast backtest, the SQL views and the Streamlit app. I reviewed each step and set the rules.
- **Checking the AI's work.** The tests reconcile weekly totals to the clean invoice lines, check there is no look-ahead in the forecasts, and check the error formula on a hand-worked example. The first run showed one product with a 9,000% bias; tracing it found the cancelled 74,215-unit order, which led to the cancellation rule. The seasonal method also needed a guard: without a cap on its scaling, products with tiny sales last year produced forecasts in the hundreds of percent off.
- **Write-up.** The AI drafted this README; every number comes from the scripts.

## Limits

- **Some cancellations are known only later.** I remove a sale if it was cancelled at any time. About 55% of the cancelled units were cancelled in the same week, so a planner would have seen those in time. The rest came later, so the clean history is slightly better than what a planner had on the day.
- **Product classes use the test year.** ABC and XYZ are set on the same year the forecasts are tested on. As a check, I picked the top sellers from the year before instead: the 8-week average still beats copying last week (86% error against 94%), so the ranking of the methods holds.

- A giftware wholesaler, not a footwear brand. The method carries over; the numbers do not.
- There is no stock or purchase-order data in this dataset, so the app covers demand and forecast accuracy, not inventory or supply.
- The methods are simple on purpose, to compare against a baseline. A real planning system (Kinaxis, M3) would use richer statistical models and planner overrides.
- DuckDB stands in for Snowflake; the SQL is standard and would move with small changes.

## Run it

```bash
pip install -r requirements.txt
python src/get_data.py    # downloads the raw data
python src/build_db.py
python src/forecast.py
pytest -q
streamlit run src/app.py
```

Data: [UCI Online Retail II](https://archive.ics.uci.edu/dataset/502/online+retail+ii) (CC BY 4.0). The database file is not committed (81 MB); the scripts rebuild it.
