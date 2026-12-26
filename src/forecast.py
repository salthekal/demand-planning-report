"""Rolling forecast backtest on the real weekly demand, written to the planning database.

For every SKU and market, at every weekly forecast origin from Dec 2010 to Nov 2011,
three simple methods forecast the next 1 to 4 weeks:
  naive     = last week's demand
  ma8       = average of the last 8 weeks
  seasonal  = same week last year, scaled by the last 8 weeks vs the same 8 weeks last year
              (scale kept between 0.5 and 2; falls back to ma8 when last year had under 40 units)

Everything a forecast uses is what a planner knew at the end of the origin week:
  - a sale that was cancelled later is still in the history until the week it was cancelled;
  - the product class (ABC, XYZ) comes from the 52 weeks up to the origin, never from later sales.
Forecasts are stored as snapshots (origin week, target week, lag) and compared with final demand.

Run with --keep-cancelled to see what the report would show if cancelled orders were never removed
(prints the result, does not change the database).
"""
import os
import sys
import warnings
import duckdb
import numpy as np
import pandas as pd

warnings.filterwarnings("ignore", category=RuntimeWarning)
ROOT = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..")
con = duckdb.connect(os.path.join(ROOT, "data", "planning.duckdb"))
KEY = ["StockCode", "market"]
FIRST, LAST = pd.Timestamp("2010-12-06"), pd.Timestamp("2011-11-07")

w = con.execute("SELECT StockCode, market, week, units, revenue FROM fact_sales_weekly WHERE market <> 'Other'").df()
weeks = pd.date_range(w.week.min(), w.week.max(), freq="W-MON")
N = len(weeks)
canc = con.execute("SELECT StockCode, market, week, cancel_week, Quantity AS units, revenue FROM cancelled_lines WHERE market <> 'Other'").df()
canc = canc[canc.week.isin(weeks)]
idx = pd.MultiIndex.from_frame(pd.concat([w[KEY], canc[KEY]]).drop_duplicates().sort_values(KEY))
sku, market = idx.get_level_values(0).values, idx.get_level_values(1).values


def row(d):
    return idx.get_indexer(pd.MultiIndex.from_frame(d[KEY]))


def col(s):
    return ((s - weeks[0]).dt.days // 7).values


def matrix(value):
    m = np.zeros((len(idx), N))
    np.add.at(m, (row(w), col(w.week)), w[value].values.astype(float))
    return m


final_units, final_rev = matrix("units"), matrix("revenue")       # demand as we know it today
c_row, c_sold, c_gone = row(canc), col(canc.week), col(canc.cancel_week)
KEEP_CANCELLED = "--keep-cancelled" in sys.argv
if KEEP_CANCELLED:
    np.add.at(final_units, (c_row, c_sold), canc.units.values.astype(float))
    np.add.at(final_rev, (c_row, c_sold), canc.revenue.values)
    c_gone = np.full(len(canc), -1)                               # already counted above, never leaves the history


def as_known(o):
    """Units and revenue as they looked at the end of week o: sales not yet cancelled are still counted."""
    u, r = final_units.copy(), final_rev.copy()
    open_ = (c_sold <= o) & (c_gone > o)
    np.add.at(u, (c_row[open_], c_sold[open_]), canc.units.values[open_].astype(float))
    np.add.at(r, (c_row[open_], c_sold[open_]), canc.revenue.values[open_])
    u[:, o + 1:], r[:, o + 1:] = 0, 0                             # nothing after the origin week
    return u, r


def since_first_sale(u, o):
    """Weeks before a product's first known sale are empty, later weeks without sales are 0."""
    sold = u[:, :o + 1] > 0
    first = np.where(sold.any(axis=1), sold.argmax(axis=1), N + 1)
    return np.where(np.arange(N)[None, :] >= first[:, None], u, np.nan), first <= o


def classes(u, r, o):
    """ABC by revenue and XYZ by how much weekly demand moves, both on the 52 weeks up to week o."""
    lo = max(0, o - 51)
    rev = r[:, lo:o + 1].sum(axis=1)
    abc = np.full(len(idx), "-", dtype=object)
    for name in np.unique(market):
        j = np.where((market == name) & (rev > 0))[0]
        j = j[np.argsort(-rev[j], kind="stable")]
        share = rev[j].cumsum() / rev[j].sum()
        abc[j] = np.where(share <= 0.8, "A", np.where(share <= 0.95, "B", "C"))
    x = u[:, lo:o + 1]
    cv = np.nanstd(x, axis=1, ddof=1) / np.nanmean(x, axis=1)
    return abc, np.where(cv <= 0.5, "X", np.where(cv <= 1.0, "Y", "Z")), rev


rows = []
origins = [i for i, d in enumerate(weeks) if FIRST <= d <= LAST]
for o in origins:
    known, known_rev = as_known(o)
    A, ok = since_first_sale(known, o)
    abc, xyz, _ = classes(A, known_rev, o)
    hist8 = A[:, o - 7:o + 1]
    ma8, naive = np.nanmean(hist8, axis=1), A[:, o]
    ly_sum = np.nansum(A[:, max(0, o - 59):max(0, o - 51)], axis=1)
    scale = np.where(ly_sum >= 40, np.clip(np.nansum(hist8, axis=1) / np.where(ly_sum > 0, ly_sum, 1), 0.5, 2.0), np.nan)
    for lag in range(1, 5):
        t = o + lag
        if t >= N:
            continue
        seas = A[:, t - 52] * scale
        seas = np.where(np.isnan(seas), ma8, seas)
        for name, f in [("naive", naive), ("ma8", ma8), ("seasonal", seas)]:
            rows.append(pd.DataFrame({"StockCode": sku[ok], "market": market[ok], "origin_week": weeks[o], "target_week": weeks[t],
                                      "lag": lag, "method": name, "forecast": f[ok], "actual": final_units[ok, t],
                                      "abc": abc[ok], "xyz": xyz[ok]}))
fc = pd.concat(rows, ignore_index=True)
if KEEP_CANCELLED:
    a = fc[(fc.abc == "A") & (fc.lag == 1)]
    print("Top sellers, 1 week ahead, cancelled orders left in:")
    for name, g in a.groupby("method"):
        print(f"  {name:9s} error {(g.forecast - g.actual).abs().sum() / g.actual.sum():.1%}, bias {(g.forecast - g.actual).sum() / g.actual.sum():+.1%}")
    sys.exit()
con.execute("CREATE OR REPLACE TABLE forecast_snapshots AS SELECT * FROM fc")

# Class today (last week of data): used only for the planner's work list, not to judge the methods
last = N - 1
A, ok = since_first_sale(final_units, last)
abc, xyz, rev = classes(A, final_rev, last)
seg = pd.DataFrame({"StockCode": sku, "market": market, "rev": rev, "abc": abc, "xyz": xyz})[ok & (rev > 0)]
con.execute("CREATE OR REPLACE TABLE dim_segment AS SELECT * FROM seg")
print(f"{len(fc):,} forecast rows; {fc.origin_week.nunique()} origins")
print(con.execute("""
SELECT lag, method, round(sum(abs(forecast-actual))/sum(actual)*100,1) wmape, round(sum(forecast-actual)/sum(actual)*100,1) bias
FROM forecast_snapshots WHERE abc='A' GROUP BY 1,2 ORDER BY 1,3""").df())
