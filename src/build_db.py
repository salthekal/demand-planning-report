"""Load the real UCI Online Retail II invoice lines, clean them with documented rules,
and write the planning database (DuckDB) used by the app.

Business rules (see docs/METRICS.md):
- Demand = quantity on normal sales invoices. A sale that was later cancelled (same customer, SKU and quantity)
  is removed, because it never became demand. It is kept in `cancelled_lines` with the week it was cancelled,
  so the forecasts can see the history as it looked at the time. Cancellations (invoice starting with C),
  negative quantities, zero price and non-product codes (postage, fees, manual lines) are excluded.
- Week = ISO week starting Monday. Market: United Kingdom vs Rest of Europe (EU/EFTA countries);
  other countries are kept in the total but grouped as Other.
"""
import os, sys
import duckdb
import pandas as pd

ROOT = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..")
RAW = sys.argv[1] if len(sys.argv) > 1 else os.path.join(ROOT, "data", "raw", "online_retail_ii.pkl")
DB = os.path.join(ROOT, "data", "planning.duckdb")
NON_PRODUCT = {"POST", "DOT", "M", "C2", "D", "S", "BANK CHARGES", "AMAZONFEE", "CRUK", "PADS", "ADJUST", "ADJUST2", "TEST001", "TEST002", "B", "gift_0001_10", "gift_0001_20", "gift_0001_30", "gift_0001_40", "gift_0001_50"}
EUROPE = {"France", "Germany", "Netherlands", "EIRE", "Belgium", "Spain", "Switzerland", "Portugal", "Italy", "Sweden", "Norway",
          "Denmark", "Finland", "Austria", "Poland", "Greece", "Cyprus", "Iceland", "Malta", "Lithuania", "Czech Republic",
          "European Community", "Channel Islands"}

raw = pd.read_pickle(RAW)
raw["Invoice"] = raw["Invoice"].astype(str)
raw["StockCode"] = raw["StockCode"].astype(str).str.strip()
n_raw = len(raw)
# Rule: an order line that was later cancelled is not demand. Match each cancellation (C invoice, negative qty)
# to the latest earlier sale of the same customer, SKU and quantity, and drop that sale.
canc = raw[raw.Invoice.str.startswith("C") & (raw.Quantity < 0) & raw.CustomerID.notna()]
sales = raw[~raw.Invoice.str.startswith("C") & (raw.Quantity > 0) & raw.CustomerID.notna()].reset_index()
cancelled_idx = []
key = ["CustomerID", "StockCode", "Quantity"]
cs = canc.assign(Quantity=-canc.Quantity)[key + ["InvoiceDate"]].rename(columns={"InvoiceDate": "cdate"})
m = sales.merge(cs, on=key)
m = m[m.InvoiceDate <= m.cdate].sort_values("InvoiceDate").groupby(key + ["cdate"]).tail(1)
cancelled_idx = m["index"].unique()
cancelled = raw.loc[cancelled_idx].assign(cancel_date=m.drop_duplicates("index").set_index("index").cdate)
raw = raw.drop(index=cancelled_idx)


def product_lines(d):
    """Keep real product sales and add market, week and revenue."""
    keep = (~d.Invoice.str.startswith("C")) & (d.Quantity > 0) & (d.Price > 0) & (~d.StockCode.isin(NON_PRODUCT)) \
        & d.StockCode.str.match(r"^\d{5}")
    d = d[keep].copy()
    d["market"] = d.Country.map(lambda c: "United Kingdom" if c == "United Kingdom" else ("Rest of Europe" if c in EUROPE else "Other"))
    d["week"] = d.InvoiceDate.dt.to_period("W-SUN").dt.start_time
    d["revenue"] = d.Quantity * d.Price
    return d


s = product_lines(raw)
cancelled = product_lines(cancelled)
cancelled["cancel_week"] = cancelled.cancel_date.dt.to_period("W-SUN").dt.start_time
s = s.drop_duplicates()
excluded = pd.DataFrame({"rule": ["raw lines", "sales later cancelled (removed)", "kept lines"],
                         "lines": [n_raw, len(cancelled_idx), len(s)],
                         "units": [None, int(m.drop_duplicates("index").Quantity.sum()), int(s.Quantity.sum())]})

weekly = s.groupby(["StockCode", "market", "week"], as_index=False).agg(units=("Quantity", "sum"), revenue=("revenue", "sum"))
weekly = weekly[(weekly.week >= "2009-12-07") & (weekly.week <= "2011-12-05")]  # full weeks only
dim = s.groupby("StockCode").agg(description=("Description", lambda x: x.mode().iat[0] if len(x.mode()) else ""),
                                 median_price=("Price", "median")).reset_index()

con = duckdb.connect(DB)
for name, df in [("sales_lines", s[["Invoice", "StockCode", "InvoiceDate", "week", "Quantity", "Price", "revenue", "Country", "market"]]),
                 ("cancelled_lines", cancelled[["Invoice", "StockCode", "InvoiceDate", "week", "Quantity", "revenue", "market", "cancel_date", "cancel_week"]]),
                 ("fact_sales_weekly", weekly), ("dim_sku", dim), ("load_log", excluded)]:
    con.execute(f"CREATE OR REPLACE TABLE {name} AS SELECT * FROM df")
print(con.execute("SELECT count(*), sum(units), min(week), max(week), count(distinct StockCode) FROM fact_sales_weekly").fetchall())
print(excluded)
