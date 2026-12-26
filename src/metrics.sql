-- Planning metrics, one place for every definition (see docs/METRICS.md).
-- WMAPE = sum(|forecast - actual|) / sum(actual); bias = sum(forecast - actual) / sum(actual)

-- How good are the methods? Uses the product class known when the forecast was made.
CREATE OR REPLACE VIEW v_accuracy AS
SELECT market, abc, xyz, method, lag, target_week,
       sum(abs(forecast - actual)) AS abs_err, sum(forecast - actual) AS err, sum(actual) AS actual, sum(forecast) AS forecast
FROM forecast_snapshots
GROUP BY ALL;

-- Which products need a planner now? Uses today's product class.
CREATE OR REPLACE VIEW v_sku_bias AS
SELECT f.StockCode, d.description, f.market, s.abc, s.xyz, f.method, f.lag,
       sum(f.actual) AS actual, sum(f.forecast) AS forecast,
       sum(f.forecast - f.actual) / nullif(sum(f.actual), 0) AS bias,
       sum(abs(f.forecast - f.actual)) / nullif(sum(f.actual), 0) AS wmape
FROM forecast_snapshots f JOIN dim_segment s USING (StockCode, market) JOIN dim_sku d USING (StockCode)
GROUP BY ALL;
