"""Rolling forecast backtest on the real weekly demand, written to the planning database.

For every SKU and market, at every weekly forecast origin from Dec 2010 to Nov 2011,
three simple methods forecast the next 1 to 4 weeks using only data up to the origin:
  naive     = last week's demand
  ma8       = average of the last 8 weeks
  seasonal  = same week last year, scaled by the last 8 weeks vs the same 8 weeks last year
              (scale kept between 0.5 and 2; falls back to ma8 when last year had under 40 units)
The forecasts are stored as snapshots (origin week, target week, lag), so accuracy can be
reported the way a planning team does: forecast as it was at the time, against actuals.
"""
import os
import duckdb
import warnings
import numpy as np
warnings.filterwarnings("ignore", category=RuntimeWarning)
import pandas as pd

ROOT = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..")
con = duckdb.connect(os.path.join(ROOT, "data", "planning.duckdb"))
w = con.execute("SELECT StockCode, market, week, units FROM fact_sales_weekly WHERE market <> 'Other'").df()
weeks = pd.date_range(w.week.min(), w.week.max(), freq="W-MON")
M = w.pivot_table(index=["StockCode", "market"], columns="week", values="units", aggfunc="sum").reindex(columns=weeks)
first = M.notna().values.argmax(axis=1)
A = M.fillna(0).values
live = np.arange(A.shape[1])[None, :] >= first[:, None]          # weeks since the SKU first sold in that market
A = np.where(live, A, np.nan)

rows = []
origins = [i for i, d in enumerate(weeks) if pd.Timestamp("2010-12-06") <= d <= pd.Timestamp("2011-11-07")]
for o in origins:
    hist8 = A[:, o - 7:o + 1]
    ma8 = np.nanmean(hist8, axis=1)
    naive = A[:, o]
    ly8 = A[:, o - 59:o - 51]
    ly_sum, now_sum = np.nansum(ly8, axis=1), np.nansum(hist8, axis=1)
    with np.errstate(divide="ignore", invalid="ignore"):
        scale = np.where(ly_sum >= 40, np.clip(now_sum / ly_sum, 0.5, 2.0), np.nan)  # only trust last year when it had real volume
    ok = ~np.isnan(naive)
    for lag in range(1, 5):
        t = o + lag
        if t >= len(weeks):
            continue
        seas = A[:, t - 52] * scale
        seas = np.where(np.isnan(seas), ma8, seas)
        for name, f in [("naive", naive), ("ma8", ma8), ("seasonal", seas)]:
            rows.append(pd.DataFrame({"StockCode": M.index.get_level_values(0)[ok], "market": M.index.get_level_values(1)[ok],
                                      "origin_week": weeks[o], "target_week": weeks[t], "lag": lag, "method": name,
                                      "forecast": np.clip(f[ok], 0, None), "actual": A[ok, t]}))
fc = pd.concat(rows, ignore_index=True)
fc = fc[fc.actual.notna()]
con.execute("CREATE OR REPLACE TABLE forecast_snapshots AS SELECT * FROM fc")

# ABC on revenue (Dec 2010 to Nov 2011), XYZ on weekly demand variability (coefficient of variation)
seg = con.execute("""
WITH r AS (SELECT StockCode, market, sum(revenue) rev, avg(units) mu, stddev_samp(units) sd
           FROM fact_sales_weekly WHERE week >= DATE '2010-12-06' AND market <> 'Other' GROUP BY 1,2),
c AS (SELECT *, sum(rev) OVER (PARTITION BY market ORDER BY rev DESC) / sum(rev) OVER (PARTITION BY market) cum FROM r)
SELECT StockCode, market, rev,
       CASE WHEN cum <= 0.8 THEN 'A' WHEN cum <= 0.95 THEN 'B' ELSE 'C' END abc,
       CASE WHEN sd/mu <= 0.5 THEN 'X' WHEN sd/mu <= 1.0 THEN 'Y' ELSE 'Z' END xyz FROM c""").df()
con.execute("CREATE OR REPLACE TABLE dim_segment AS SELECT * FROM seg")
print(len(fc), "forecast rows;", fc.origin_week.nunique(), "origins")
print(con.execute("""
SELECT f.lag, f.method, round(sum(abs(forecast-actual))/sum(actual)*100,1) wmape, round(sum(forecast-actual)/sum(actual)*100,1) bias
FROM forecast_snapshots f JOIN dim_segment s USING (StockCode, market) WHERE s.abc='A'
GROUP BY 1,2 ORDER BY 1,3""").df())
