# Runbook

## Refresh
1. Run `python src/get_data.py` to download the raw file, then `python src/build_db.py`.
2. Run `python src/forecast.py` to rebuild the forecast snapshots and segments.
3. Run `pytest -q`. Do not publish if any test fails.
4. Start the app: `streamlit run src/app.py`.

## Checks that must pass (tests/test_data.py)
- Weekly totals equal the cleaned invoice lines (reconciliation to source).
- No duplicate SKU x market x week rows.
- No cancellations, negative quantities or zero prices in the clean lines.
- Every forecast was made before its target week (no look-ahead).
- Forecast actuals equal the weekly fact table.
- A cancelled sale stays in the history until the week it was cancelled, and not longer.
- Product classes use only revenue up to the forecast week.
- WMAPE formula checked on a hand-worked example.

## If something breaks
| Symptom | Likely cause | Fix |
|---|---|---|
| `Could not set lock on file` | The app is still running and holds the database | Stop the app, rerun the refresh |
| Reconciliation test fails | A new cleaning rule touches the lines but not the weekly table, or the reverse | Rerun both scripts in order; check the rule in both places |
| Error spikes in late Dec and early Jan | Christmas closure weeks with almost no sales | Expected; read those weeks with care |

## Hosting
The app runs locally. For a team, it would move to an approved platform (for example Snowflake with Streamlit) with IT-managed access and credentials; this repo does not cover that.
