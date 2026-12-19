"""Score one night of the LIVE PredHeat forecast against the CH meter (default: last night).

Pulls, read-only from the box's recorder: predheat.heat_energy_h8 as published just after
00:00 (the 00-08 forecast; heat_energy resets at midnight) and sensor.gshp_heating_electrical_energy
at 00:00 and 08:00, plus the night's mean outdoor temperature. Prints one line and exits 2 when
the miss is outside the tolerance, so it can drive a nightly job.

    python3 score_night.py [YYYY-MM-DD] [--tolerance 1.0]
"""
import argparse
import datetime as dt
import subprocess
import sys

HOST = "hassio@100.110.70.80"
DB = 'sudo sqlite3 "file:/config/home-assistant_v2.db?mode=ro"'


def query(sql):
    """Run one read-only SQL query on the box and return stripped output lines."""
    out = subprocess.run(["ssh", HOST, DB], input=sql, capture_output=True, text=True, check=True).stdout
    return [line for line in out.splitlines() if line.strip()]


def score(day, tolerance):
    """Return (forecast, actual, outdoor, flagged) for the night starting 00:00 UTC on day."""
    t0 = int(dt.datetime(day.year, day.month, day.day, tzinfo=dt.timezone.utc).timestamp())
    forecast = query(
        f"select s.state from states s join states_meta m on s.metadata_id = m.metadata_id "
        f"where m.entity_id = 'predheat.heat_energy_h8' and s.last_updated_ts between {t0} and {t0 + 900} "
        f"and s.state not in ('unknown','unavailable') order by s.last_updated_ts limit 1;"
    )
    meter = query(f"select start_ts, sum from statistics where metadata_id = (select id from statistics_meta where statistic_id = " f"'sensor.gshp_heating_electrical_energy') and start_ts in ({t0 - 3600}, {t0 + 7 * 3600}) order by start_ts;")
    outdoor = query(f"select avg(mean) from statistics where metadata_id = (select id from statistics_meta where statistic_id = " f"'sensor.gw1200a_outdoor_temperature') and start_ts >= {t0} and start_ts < {t0 + 8 * 3600};")
    if not forecast or len(meter) != 2:
        raise SystemExit(f"{day}: incomplete data (forecast {forecast}, meter rows {len(meter)}) - is 08:00 past?")
    fc = float(forecast[0])
    actual = float(meter[1].split("|")[1]) - float(meter[0].split("|")[1])
    out = float(outdoor[0]) if outdoor and outdoor[0] else float("nan")
    return fc, actual, out, abs(fc - actual) > tolerance


def main():
    """Command-line entry point."""
    ap = argparse.ArgumentParser()
    ap.add_argument("day", nargs="?", default=str(dt.datetime.now(dt.timezone.utc).date()))
    ap.add_argument("--tolerance", type=float, default=1.0, help="kWh miss on 00-08 that counts as drift")
    a = ap.parse_args()
    day = dt.date.fromisoformat(a.day)
    fc, actual, out, flagged = score(day, a.tolerance)
    band = "cold" if out < 4 else "mild" if out >= 8 else "mid"
    print(f"{day} 00-08 forecast {fc:.2f} actual {actual:.2f} miss {fc - actual:+.2f} kWh | outdoor {out:.1f} C ({band}) | {'DRIFT' if flagged else 'ok'}")
    sys.exit(2 if flagged else 0)


if __name__ == "__main__":
    main()
