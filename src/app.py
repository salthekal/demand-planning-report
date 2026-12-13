"""Demand planning report: forecast accuracy, bias and exceptions (Streamlit + DuckDB).
Run: streamlit run src/app.py
"""
import os
import duckdb
import pandas as pd
import streamlit as st

ROOT = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..")
DB = os.path.join(ROOT, "data", "planning.duckdb")


@st.cache_resource
def conn():
    c = duckdb.connect(DB, read_only=False)
    c.execute(open(os.path.join(ROOT, "src", "metrics.sql")).read())
    return c


con = conn()
st.set_page_config(page_title="Demand planning report", layout="wide")
st.title("Demand planning report")
st.caption("Real weekly demand, UCI Online Retail II (Dec 2009 to Dec 2011). Forecasts are rolling snapshots: what each method said at the time, against what was then sold.")

c1, c2, c3, c4 = st.columns(4)
market = c1.selectbox("Market", ["All", "United Kingdom", "Rest of Europe"])
method = c2.selectbox("Method", ["ma8", "naive", "seasonal"], help="ma8 = 8-week average; seasonal = last year scaled")
lag = c3.selectbox("Lag (weeks ahead)", [1, 2, 3, 4])
abc = c4.multiselect("ABC class", ["A", "B", "C"], default=["A"])

where = "method = ? AND lag = ? AND abc IN (SELECT unnest(?))"
params = [method, lag, abc]
if market != "All":
    where += " AND market = ?"
    params.append(market)

k = con.execute(f"SELECT sum(abs_err)/sum(actual), sum(err)/sum(actual), sum(actual), sum(forecast) FROM v_accuracy WHERE {where}", params).fetchone()
naive = con.execute(f"SELECT sum(abs_err)/sum(actual) FROM v_accuracy WHERE {where.replace('method = ?', 'method = ?')}", ["naive"] + params[1:]).fetchone()[0]
m1, m2, m3, m4 = st.columns(4)
m1.metric("Forecast error (WMAPE)", f"{k[0]*100:.1f}%")
m2.metric("Bias", f"{k[1]*100:+.1f}%", help="Positive = over-forecast")
m3.metric("Value added vs naive", f"{(naive - k[0])*100:+.1f} pts", help="Positive = this method beats last week's demand")
m4.metric("Units in scope", f"{k[2]:,.0f}")

trend = con.execute(f"""SELECT target_week, sum(abs_err)/sum(actual)*100 AS wmape, sum(err)/sum(actual)*100 AS bias
                        FROM v_accuracy WHERE {where} GROUP BY 1 HAVING sum(actual) > 0 ORDER BY 1""", params).df()
st.subheader("Error and bias by week")
st.line_chart(trend.set_index("target_week"))

st.subheader("Error by segment (ABC by revenue, XYZ by demand variability)")
seg = con.execute(f"""SELECT abc, xyz, round(sum(abs_err)/sum(actual)*100,1) AS wmape_pct, round(sum(err)/sum(actual)*100,1) AS bias_pct,
                      sum(actual)::BIGINT AS units FROM v_accuracy WHERE method = ? AND lag = ? {'AND market = ?' if market!='All' else ''}
                      GROUP BY 1,2 ORDER BY 1,2""", [method, lag] + ([market] if market != "All" else [])).df()
st.dataframe(seg, width="stretch", hide_index=True)

st.subheader("Exceptions: SKUs with bias over 20%")
ex = con.execute(f"""SELECT StockCode, description, market, abc, xyz, actual::BIGINT AS actual_units, round(forecast)::BIGINT AS forecast_units,
                     round(bias*100,1) AS bias_pct, round(wmape*100,1) AS wmape_pct FROM v_sku_bias
                     WHERE {where} AND abs(bias) > 0.2 ORDER BY abs(forecast - actual) DESC LIMIT 200""", params).df()
st.dataframe(ex, width="stretch", hide_index=True)
st.download_button("Download exceptions (CSV)", ex.to_csv(index=False), "forecast_exceptions.csv")
st.caption("Definitions: docs/METRICS.md. Data checks: tests/. Refresh steps: docs/RUNBOOK.md.")
