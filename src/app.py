"""Demand planning report: forecast error, over-forecast and the products to check (Streamlit + DuckDB + Plotly).
Run: streamlit run src/app.py
"""
import html
import os
import duckdb
import plotly.graph_objects as go
import streamlit as st

ROOT = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..")
DB = os.path.join(ROOT, "data", "planning.duckdb")

INK, MUTED, GRID = "#14213D", "#52607A", "#E6EAF1"
SOLD, PLAN, HIGH, LOW = "#14213D", "#2F74D8", "#D9730D", "#2F74D8"
METHODS = {"Last 8 weeks average": "ma8", "Same as last week": "naive", "Same week last year": "seasonal"}
GROUPS = {"Top sellers": "A", "Middle": "B", "Slow": "C"}
PATTERN = {"X": "Stable", "Y": "Variable", "Z": "Erratic"}
MARKETS = ["All", "United Kingdom", "Rest of Europe"]
LIMIT = 0.20  # a product is on the list when its total forecast is more than 20% too high or too low

st.set_page_config(page_title="Demand planning report", page_icon=":material/monitoring:", layout="wide")
st.html("""<style>
header[data-testid="stHeader"] {display:none}
.block-container {padding:1.6rem 2.6rem 3rem; max-width:1440px}
.top {background:linear-gradient(100deg,#14213D,#1F5FBF); color:#fff; border-radius:16px; padding:20px 28px}
.top b {font-size:30px; line-height:1.15; display:block; letter-spacing:-.01em}
.top span {font-size:16px; color:#D6E2F6}
.kpis {display:grid; grid-template-columns:repeat(4,1fr); gap:16px}
.kpi {background:#fff; border:1px solid #DCE1EA; border-radius:14px; padding:16px 20px}
.kpi .l {font-size:15px; color:#52607A; font-weight:600}
.kpi .v {font-size:38px; font-weight:700; line-height:1.15; color:#14213D}
.kpi .n {font-size:14.5px; color:#52607A}
.kpi.act {background:#1F5FBF; border-color:#1F5FBF}
.kpi.act .l,.kpi.act .n {color:#DCE8FB} .kpi.act .v {color:#fff}
.msg {background:#EEF4FD; border-left:5px solid #1F5FBF; border-radius:8px; padding:14px 18px; font-size:17px; color:#14213D}
.msg.high {background:#FDF3EA; border-color:#D9730D}
[class*="st-key-card"] {background:#fff; border-radius:14px !important}
h3 {font-size:21px !important; padding-bottom:0 !important}
</style>""")


@st.cache_resource
def conn():
    c = duckdb.connect(DB, read_only=False)
    c.execute(open(os.path.join(ROOT, "src", "metrics.sql")).read())
    return c


con = conn().cursor()  # one cursor per session, so several people can use the app at once


def style(fig, height, **kw):
    fig.update_layout(height=height, margin=dict(l=8, r=8, t=8, b=8), paper_bgcolor="rgba(0,0,0,0)", plot_bgcolor="rgba(0,0,0,0)",
                      font=dict(size=15, color=INK), hovermode=kw.pop("hovermode", "x unified"), separators=".,",
                      legend=dict(orientation="h", y=1.12, x=0, font=dict(size=15)), **kw)
    fig.update_xaxes(gridcolor=GRID, zeroline=False, tickfont=dict(color=MUTED))
    fig.update_yaxes(gridcolor=GRID, zeroline=False, tickfont=dict(color=MUTED))
    return fig


def two_lines(df, height):
    fig = go.Figure()
    fig.add_scatter(x=df.target_week, y=df.actual, name="Really sold", mode="lines", line=dict(color=SOLD, width=2.5),
                    fill="tozeroy", fillcolor="rgba(20,33,61,.07)")
    fig.add_scatter(x=df.target_week, y=df.forecast, name="Forecast", mode="lines", line=dict(color=PLAN, width=3, dash="dot"))
    fig.update_yaxes(tickformat=",.0f", rangemode="tozero", title=None)
    fig.update_xaxes(tickformat="%b %Y", dtick="M2")
    return style(fig, height)


st.html('<div class="top"><b>Demand planning report</b><span>How good are our forecasts, and which products need a planner today?</span></div>')

f1, f2, f3, f4 = st.columns([1.28, 1.95, 1.1, .8], gap="small")
market = f1.segmented_control("Market", MARKETS, default="All", key="market") or "All"
label = f2.segmented_control("Forecast method", list(METHODS), default="Last 8 weeks average", key="method") or "Last 8 weeks average"
groups = f3.segmented_control("Product group", list(GROUPS), default=["Top sellers"], selection_mode="multi", key="group",
                              help="Top sellers make 80% of revenue, the middle group the next 15%, slow products the last 5%.") or ["Top sellers"]
lag = f4.segmented_control("Weeks ahead", [1, 2, 3, 4], default=1, key="lag") or 1
method = METHODS[label]

where = "lag = ? AND abc IN (SELECT unnest(?))"
base = [lag, [GROUPS[g] for g in groups]]
if market != "All":
    where += " AND market = ?"
    base.append(market)
sel, args = "method = ? AND " + where, [method] + base

err, bias = con.execute(f"SELECT sum(abs_err)/sum(actual), sum(err)/sum(actual) FROM v_accuracy WHERE {sel}", args).fetchone()
naive = con.execute(f"SELECT sum(abs_err)/sum(actual) FROM v_accuracy WHERE {sel}", ["naive"] + base).fetchone()[0]
total, flagged = con.execute(f"SELECT count(*), count(*) FILTER (WHERE abs(bias) > {LIMIT}) FROM v_sku_bias WHERE {sel}", args).fetchone()
gain = (naive - err) * 100

direction = "too high in total" if bias > 0 else "too low in total"
versus = "this is that method" if method == "naive" else ("points less error" if gain >= 0 else "points more error")
st.html(f"""<div class="kpis">
<div class="kpi"><div class="l">Forecast error</div><div class="v">{err*100:.0f}%</div><div class="n">units missed, as a share of units sold</div></div>
<div class="kpi"><div class="l">{'Over-forecast' if bias > 0 else 'Under-forecast'}</div><div class="v">{abs(bias)*100:.0f}%</div><div class="n">{direction}</div></div>
<div class="kpi"><div class="l">Compared with copying last week</div><div class="v">{abs(gain):.0f}</div><div class="n">{versus}</div></div>
<div class="kpi act"><div class="l">Products to check</div><div class="v">{flagged:,}</div><div class="n">of {total:,}: forecast over 20% too high or too low</div></div>
</div>""")

with st.container(key="card1", border=True):
    st.subheader("Forecast against real sales, units per week")
    trend = con.execute(f"SELECT target_week, sum(actual) AS actual, sum(forecast) AS forecast FROM v_accuracy WHERE {sel} GROUP BY 1 ORDER BY 1", args).df()
    st.plotly_chart(two_lines(trend, 285), width="stretch", config={"displayModeBar": False}, key="trend")

left, right = st.columns([1, 1.55], gap="medium")
with left.container(key="card2", border=True):
    st.subheader("Error by type of demand")
    seg = con.execute(f"SELECT xyz, sum(abs_err)/sum(actual)*100 AS e FROM v_accuracy WHERE {sel} GROUP BY 1 ORDER BY 1", args).df()
    fig = go.Figure(go.Bar(x=[PATTERN[x] for x in seg.xyz], y=seg.e, text=[f"{v:.0f}%" for v in seg.e], textposition="outside", cliponaxis=False,
                           textfont=dict(size=20, color=INK), marker=dict(color=["#A9B4C6", "#7D9FD3", "#1F5FBF"][:len(seg)], cornerradius=6), width=.6,
                           hovertemplate="%{x}: %{y:.0f}% error<extra></extra>"))
    style(fig, 350, hovermode="closest")
    fig.update_yaxes(visible=False, range=[0, max(seg.e) * 1.18])
    fig.update_xaxes(tickfont=dict(size=17, color=INK), showgrid=False)
    st.plotly_chart(fig, width="stretch", config={"displayModeBar": False}, key="pattern")

ex = con.execute(f"""SELECT StockCode, description, market, xyz, actual::BIGINT AS actual, round(forecast)::BIGINT AS forecast, bias, wmape
                     FROM v_sku_bias WHERE {sel} AND abs(bias) > {LIMIT} ORDER BY abs(forecast - actual) DESC LIMIT 200""", args).df()
ex["product"] = ex.description.str.strip().str.capitalize().str.replace("christmas", "Christmas").str.replace("scandinavian", "Scandinavian") + ex.market.map({"United Kingdom": " (UK)", "Rest of Europe": " (EU)"})
with right.container(key="card3", border=True):
    st.subheader("Biggest misses, in units")
    top = ex.head(8).iloc[::-1]
    gap = top.forecast - top.actual
    fig = go.Figure()
    for name, mask, color in (("Forecast too low", gap < 0, LOW), ("Forecast too high", gap >= 0, HIGH)):
        fig.add_bar(y=top["product"][mask], x=gap[mask], orientation="h", name=name, marker=dict(color=color, cornerradius=5),
                    text=[f"{v:+,.0f}" for v in gap[mask]], textposition="outside", cliponaxis=False, hovertemplate="%{y}: %{x:+,.0f} units<extra></extra>")
    style(fig, 350, hovermode="closest", bargap=.35)
    m = max(abs(gap)) * 1.22 if len(gap) else 1
    fig.update_xaxes(range=[-m, m], showticklabels=False, showgrid=False, zeroline=True, zerolinecolor="#8A97AE")
    fig.update_yaxes(categoryorder="array", categoryarray=top["product"].tolist(), tickfont=dict(size=14, color=INK), showgrid=False)
    st.plotly_chart(fig, width="stretch", config={"displayModeBar": False}, key="misses")

with st.container(key="card4", border=True):
    st.subheader("Look at one product")
    if len(ex):
        pick = st.selectbox("Product to check", ex["product"].tolist(), key="product", help="Sorted by the number of units missed.")
        r = ex[ex["product"] == pick].iloc[0]
        low = r.forecast < r.actual
        st.html(f"""<div class="msg {'' if low else 'high'}"><b>{html.escape(pick)}</b>: {r.actual:,} units sold, {r.forecast:,} forecast.
                The forecast was <b>{abs(r.bias)*100:.0f}% too {'low' if low else 'high'}</b>, so the risk is {'empty shelves' if low else 'extra stock'}.</div>""")
        one = con.execute("""SELECT target_week, actual, forecast FROM forecast_snapshots
                             WHERE StockCode = ? AND market = ? AND method = ? AND lag = ? ORDER BY 1""", [r.StockCode, r.market, method, lag]).df()
        st.plotly_chart(two_lines(one, 300), width="stretch", config={"displayModeBar": False}, key="one")
    else:
        st.success("No product is more than 20% too high or too low for this selection.")

with st.container(key="card5", border=True):
    st.subheader("Full list to check")
    table = ex.assign(pattern=ex.xyz.map(PATTERN), off=ex.bias * 100, error=ex.wmape * 100)[["StockCode", "product", "pattern", "actual", "forecast", "off", "error"]]
    st.dataframe(table, width="stretch", hide_index=True, height=320, column_config={
        "StockCode": "Code", "product": st.column_config.TextColumn("Product", width="large"), "pattern": "Demand",
        "actual": st.column_config.NumberColumn("Sold", format="localized"), "forecast": st.column_config.NumberColumn("Forecast", format="localized"),
        "off": st.column_config.NumberColumn("Too high (+) or low (-)", format="%+.0f%%"),
        "error": st.column_config.NumberColumn("Error", format="%.0f%%")})
    st.download_button("Download the list (CSV)", ex.drop(columns="product").to_csv(index=False), "forecast_exceptions.csv", icon=":material/download:")
st.caption("Real weekly demand: UCI Online Retail II, December 2009 to December 2011. Each forecast uses only what was known at the time, including cancellations and top sellers. The list to check uses today's top sellers. "
           "Definitions: docs/METRICS.md. Data checks: tests/. Refresh steps: docs/RUNBOOK.md.")
