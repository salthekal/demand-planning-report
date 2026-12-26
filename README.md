# Demand planning report: forecast accuracy, bias and exceptions in Streamlit

A small planning reporting app on **real sales data**: 1.07 million invoice lines from a European giftware wholesaler (UCI Online Retail II, Dec 2009 to Dec 2011), turned into weekly demand for 4,835 products in two markets (United Kingdom and Rest of Europe).

The question a planning team asks every week: **how good are our forecasts, where are they biased, and which products need a planner's attention?** The app answers it from a SQL database (DuckDB, standing in for Snowflake), with written metric definitions, reconciliation tests and a runbook, the way a reporting tool should be handed over.

![Short tour of the app](outputs/app_tour.gif)

*The screens are from the working app; loading time is cut and the captions were added. Full page: [app_screenshot.png](outputs/app_screenshot.png).*

## What I found

| | Result |
|---|---|
| Orders later cancelled but still in the sales data | 6,332 lines, 401,234 units (3.6% of demand) |
| Effect of removing them once they are cancelled (top sellers, 8-week average, 1 week ahead) | error 92.7% to 85.5%, bias +14.0% to +7.5% |
| Simple baseline: copy last week | 94.4% error |
| Best simple method for top sellers | 8-week average: 85.5% weekly error, 63.7% over a 4-week bucket |
| "Same week last year" method | worse: 114.1% error, +31.5% bias |
| Error by demand pattern (top sellers) | stable (X) 53%, variable (Y) 67%, erratic (Z) 103% |
| Top-seller volume that comes from erratic (Z) products | 53% |
| Today's top sellers with bias over 20% | 355 of 1,459, 14.8% of their volume: the list to check |

**What this means for a planner**
- **Clean demand before judging forecasts.** The single biggest "error" in the first run was one 74,215-unit order of storage jars that was cancelled the same day. Taking cancelled sales out of the history took 7 points off the forecast error with no change to the method.
- **Accuracy depends more on the product than on the method.** Stable products are forecast at 53% error, erratic ones above 100%. Half of top-seller volume is erratic, so the gains are in how those are planned (safety stock, minimum orders, talking to sales), not in a fancier formula.
- **Last year is not always a good guide.** The seasonal method over-forecast by about 32%, so a planner should check it against recent weeks before trusting it.
- **Work the list, not the whole range.** The app shows the products with the biggest misses first, with a CSV download.

## A fair test: only what was known at the time

The first version of this project had two weak points, and I fixed both:

1. **Cancellations.** It removed every cancelled sale from the history, even when the cancellation came weeks later. Now a sale stays in the history until the week it was cancelled, as a planner would have seen it (about 45% of the cancelled units were cancelled after the week of the sale).
2. **Top sellers.** It chose them with sales from the test year. Now each forecast uses the product class from the 52 weeks before it. Today's class is used only for the list of products to check.

The honest error is higher (85.5% instead of 82.0%), and the conclusions did not change: the 8-week average still beats copying last week by 9 points. Two tests in `tests/` keep it this way.

## How it works

```
Raw invoice lines (UCI Online Retail II)
  -> src/build_db.py   cleaning rules, weekly demand, DuckDB tables
  -> src/forecast.py   rolling snapshots: 49 weekly origins x 3 methods x lags 1 to 4 (4.4M forecasts), product classes from past sales only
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
