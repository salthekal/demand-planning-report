# Metric definitions

| Metric | Definition | Grain | Notes |
|---|---|---|---|
| Demand (units) | Quantity on sales invoices, after the cleaning rules below | SKU x market x ISO week (Mon) | Weeks with no sales after a SKU's first sale count as 0 |
| Forecast | What a method predicted at the origin week, using only data up to that week | SKU x market x target week x lag | Stored as snapshots in `forecast_snapshots` |
| Lag | Weeks between the origin week and the target week (1 to 4) | | Lag 1 = next week |
| WMAPE | sum(abs(forecast - actual)) / sum(actual) | Any grouping | Weighted by volume, so big SKUs count more; safe when single weeks are 0 |
| Bias | sum(forecast - actual) / sum(actual) | Any grouping | Positive = over-forecast (too much stock), negative = under-forecast (stock-outs) |
| Forecast value added | WMAPE(naive) - WMAPE(method) | Same filters | Positive = the method beats "same as last week" |
| 4-week bucket WMAPE | WMAPE on the sum of lags 1 to 4 from one origin | SKU x market x origin | Closer to a monthly planning view |
| ABC | Cumulative revenue share Dec 2010 to Nov 2011 per market: A up to 80%, B up to 95%, C the rest | SKU x market | |
| XYZ | Coefficient of variation of weekly demand: X up to 0.5, Y up to 1.0, Z above | SKU x market | Z = erratic demand |
| Exception | SKU with abs(bias) above 20% for the selected method and lag | SKU x market | Sorted by absolute unit error |

## Cleaning rules (in `src/build_db.py`)
1. Drop cancellation lines (invoice starting with C), zero or negative quantity, zero price.
2. Drop non-product codes (postage, fees, manual adjustments, gift vouchers, test lines).
3. Drop a sale that was later cancelled: same customer, SKU and quantity, cancelled on or after the sale date (6,332 lines, 401,234 units).
4. Drop exact duplicate lines.
5. Keep full weeks only: 7 Dec 2009 to 5 Dec 2011.

## Methods (in `src/forecast.py`)
- `naive`: last week's demand.
- `ma8`: average of the last 8 weeks.
- `seasonal`: the same week last year, scaled by the last 8 weeks vs the same 8 weeks last year (scale kept between 0.5 and 2; falls back to `ma8` when last year had under 40 units).
