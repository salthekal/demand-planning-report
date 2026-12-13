-- Planning metrics, one place for every definition (see docs/METRICS.md).
-- WMAPE = sum(|forecast - actual|) / sum(actual); bias = sum(forecast - actual) / sum(actual)
CREATE OR REPLACE VIEW v_accuracy AS
SELECT f.market, s.abc, s.xyz, f.method, f.lag, f.target_week,
       sum(abs(f.forecast - f.actual)) AS abs_err, sum(f.forecast - f.actual) AS err, sum(f.actual) AS actual, sum(f.forecast) AS forecast
FROM forecast_snapshots f JOIN dim_segment s USING (StockCode, market)
GROUP BY ALL;

CREATE OR REPLACE VIEW v_sku_bias AS
SELECT f.StockCode, d.description, f.market, s.abc, s.xyz, f.method, f.lag,
       sum(f.actual) AS actual, sum(f.forecast) AS forecast,
       sum(f.forecast - f.actual) / nullif(sum(f.actual), 0) AS bias,
       sum(abs(f.forecast - f.actual)) / nullif(sum(f.actual), 0) AS wmape
FROM forecast_snapshots f JOIN dim_segment s USING (StockCode, market) JOIN dim_sku d USING (StockCode)
GROUP BY ALL;
