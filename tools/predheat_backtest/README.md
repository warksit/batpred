# PredHeat back-test (Mum's GSHP)

Replays the live `PredHeat.run_simulation` (unmodified, imported from `apps/predbat/predheat.py`)
once per night from 00:00 over the recorder's hourly history, and scores it against the CH-only
meter (`sensor.gshp_heating_electrical_energy`) in 4 h blocks and for 00-08.

- `./pull.sh` — read-only pull of hourly long-term statistics from the box into `data/` (gitignored).
- `backtest.py` — harness + `LIVE` settings; `simulate(night, params)` is the one entry point.
- `fit2.py` — refit of heat loss / gain / cooling / target, chronological hold-out, linear baseline.
- `physics.py` — per-night decomposition: heat vs (indoor-outdoor), derived COP, heat curve, brine.
- `fit3.py` — which physics change closes the cold-night gap (COP curve vs heat curve).
- `verify_deploy.py` — scores the exact rounded settings being deployed against live.
- `test_backtest.py` — harness self-checks (COP wiring).

Limits: outdoor temperature is used as a perfect forecast and every forecast starts at midnight, so
live error is somewhat larger. Derived COP has no heat meter behind it (flow/return dT x assumed
flow). Two fits of the same model differ by up to ~0.2 kWh.

- `score_night.py [YYYY-MM-DD]` — scores the LIVE published 00-08 forecast for one night against the
  meter (exit 2 on a miss over `--tolerance`). Run after 08:00 UTC.
- `rolling.py [N]` — refits on the last N nights and compares against the old and deployed sets.
- `weekly_report.py` — weekly refit REPORT: replays the deployed settings (read from the
  `mum-apps.yaml` mirror) and two refit candidates, scores them on the held-out last week and
  only ever suggests. Scheduled by `com.predheat.weekly.plist` (Sundays 09:17, launchd).

Live daily score and drift alert: `apps/predbat/predheat_score_plugin.py` on the box publishes
`sensor.predbat_predheat_score`. Move its `SETTINGS_SINCE` forward at every retune.
