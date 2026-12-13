"""Reconciliation and logic checks. Run: pytest -q"""
import os
import duckdb
import pandas as pd

ROOT = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..")
con = duckdb.connect(os.path.join(ROOT, "data", "planning.duckdb"), read_only=True)


def test_weekly_totals_reconcile_to_lines():
    lines = con.execute("SELECT sum(Quantity) FROM sales_lines WHERE week BETWEEN DATE '2009-12-07' AND DATE '2011-12-05'").fetchone()[0]
    weekly = con.execute("SELECT sum(units) FROM fact_sales_weekly").fetchone()[0]
    assert lines == weekly


def test_no_duplicate_keys():
    dup = con.execute("SELECT count(*) FROM (SELECT StockCode, market, week, count(*) c FROM fact_sales_weekly GROUP BY ALL HAVING c > 1)").fetchone()[0]
    assert dup == 0


def test_no_cancellations_or_negative_lines():
    bad = con.execute("SELECT count(*) FROM sales_lines WHERE Invoice LIKE 'C%' OR Quantity <= 0 OR Price <= 0").fetchone()[0]
    assert bad == 0


def test_forecasts_use_only_past_data():
    bad = con.execute("SELECT count(*) FROM forecast_snapshots WHERE target_week <= origin_week").fetchone()[0]
    assert bad == 0


def test_forecast_actuals_match_weekly_fact():
    x = con.execute("""SELECT count(*) FROM (SELECT f.StockCode, f.market, f.target_week, max(f.actual) a, coalesce(max(w.units),0) u
                       FROM forecast_snapshots f LEFT JOIN fact_sales_weekly w ON w.StockCode=f.StockCode AND w.market=f.market AND w.week=f.target_week
                       WHERE f.method='naive' AND f.lag=1 GROUP BY 1,2,3) WHERE a <> u""").fetchone()[0]
    assert x == 0


def test_wmape_definition_on_toy_example():
    f, a = pd.Series([10, 0, 5]), pd.Series([8, 2, 5])
    assert abs((f - a).abs().sum() / a.sum() - 4 / 15) < 1e-9
