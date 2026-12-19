"""Weekly PredHeat refit report for Mum's GSHP. REPORTS ONLY: it never changes a setting.

1. Pulls the hourly history from the box (read-only, pull.sh).
2. Reads the DEPLOYED settings from apps/predbat/ha/mum-apps.yaml (the mirror of the box
   apps.yaml) plus the live day target, and replays them over every night of the season.
3. Fits two candidates on nights the last 7 are NOT part of (whole season; last 3 weeks)
   and scores all three on those last 7 nights.
4. Recommends a candidate only if it beats the deployed set by RECOMMEND_GAIN_KWH on the
   held-out week AND makes no temperature band worse by more than BAND_SLACK_KWH.
   Otherwise: "keep". Heat loss and static gain are not separately identifiable
   (2026-12-19), so a refit is a suggestion for Andrew, never an action.

Writes data/reports/<date>.md and posts a macOS notification.

    coverage/venv/bin/python tools/predheat_backtest/weekly_report.py [--no-pull]
"""

import argparse
import datetime as dt
import os
import subprocess
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.abspath(os.path.join(HERE, "..", ".."))
DATA = os.environ.get("PREDHEAT_BACKTEST_DATA", os.path.join(HERE, "data"))
sys.path.insert(0, HERE)

import yaml  # noqa: E402

RECOMMEND_GAIN_KWH = 0.2
BAND_SLACK_KWH = 0.3
HOLDOUT_NIGHTS = 7
RECENT_FIT_NIGHTS = 21
HOST = "hassio@100.110.70.80"


class _AnyTagLoader(yaml.SafeLoader):
    """SafeLoader that turns unknown tags (!secret) into plain strings."""


_AnyTagLoader.add_multi_constructor("!", lambda loader, suffix, node: loader.construct_scalar(node) if isinstance(node, yaml.ScalarNode) else None)


def deployed_settings(day_target):
    """Back-test params for what the mirror says is deployed."""
    with open(os.path.join(ROOT, "apps", "predbat", "ha", "mum-apps.yaml")) as f:
        cfg = yaml.load(f, Loader=_AnyTagLoader)
    ph = cfg["pred_bat"]["predheat"]
    return {
        "day_target": day_target,
        "night_target": 12.0,
        "heat_loss_watts": float(ph["heat_loss_watts"]),
        "heat_loss_degrees": float(ph["heat_loss_degrees"]),
        "heat_gain_static": float(ph["heat_gain_static"]),
        "heat_output": float(ph["heat_output"]),
        "heat_volume": float(ph["heat_volume"]),
        "heat_power": float(ph["heat_max_power"]),
        "flow_temp": float(ph["flow_temp"]),
        "heat_cop": float(ph["heat_cop"]),
        "cop_table": ph["heat_pump_efficiency"],
        "cop": float(ph["heat_cop"]),
    }


def live_day_target():
    """Current input_number.predheat_day_target from the box recorder (read-only)."""
    sql = "select s.state from states s join states_meta m on s.metadata_id = m.metadata_id where m.entity_id = 'input_number.predheat_day_target' and s.state not in ('unknown','unavailable') order by s.last_updated_ts desc limit 1;"
    out = subprocess.run(["ssh", HOST, 'sudo sqlite3 "file:/config/home-assistant_v2.db?mode=ro"'], input=sql, capture_output=True, text=True, check=True).stdout.strip()
    return float(out)


def bands(summary):
    """{band: bias} from a fit2.summarise_rows result."""
    return {k: v[0] for k, v in summary.items() if k.startswith(("cold", "mid", "mild")) and v}


def main():
    """Pull, replay, refit, decide, report."""
    ap = argparse.ArgumentParser()
    ap.add_argument("--no-pull", action="store_true", help="use the data already in data/")
    args = ap.parse_args()
    if not args.no_pull:
        subprocess.run([os.path.join(HERE, "pull.sh")], check=True)
    import backtest as bt  # after the pull: fit2 loads the data at import
    import fit2
    from load import load

    nights = bt.make_nights(load(os.path.join(DATA, "hourly.csv")), last=None)
    train, hold = nights[:-HOLDOUT_NIGHTS], nights[-HOLDOUT_NIGHTS:]
    deployed = deployed_settings(live_day_target())

    def rows(ns, p):
        return fit2.summarise_rows([(n, b) for n, b, t in bt.score(ns, p)])

    def fit_on(ns, seed):
        saved = dict(bt.LIVE)
        bt.LIVE.clear()
        bt.LIVE.update(deployed)
        try:
            return fit2.fit(ns, fit2.FREE, seed=seed)
        finally:
            bt.LIVE.clear()
            bt.LIVE.update(saved)

    candidates = {"season refit": fit_on(train, 11), "last-3-weeks refit": fit_on(train[-RECENT_FIT_NIGHTS:], 12)}
    dep_hold = rows(hold, deployed)
    dep_season = rows(nights, deployed)
    lines = [
        "# PredHeat weekly report {}".format(dt.date.today()),
        "",
        "Nights {} to {} ({}); held-out week {} to {}. Deployed day target {:.1f} C.".format(nights[0]["day"], nights[-1]["day"], len(nights), hold[0]["day"], hold[-1]["day"], deployed["day_target"]),
        "",
        "| set | held-out 00-08 MAE | held-out bias | season 00-08 MAE | cold | mid | mild |",
        "|---|---|---|---|---|---|---|",
    ]

    def line(name, h, season):
        b = bands(season)
        return "| {} | {:.2f} | {:+.2f} | {:.2f} | {} | {} | {} |".format(name, h["mae08"], h["bias08"], season["mae08"], *("{:+.2f}".format(b[k]) if k in b else "-" for k in ("cold<4", "mid4-8", "mild>=8")))

    lines.append(line("deployed", dep_hold, dep_season))
    verdict = "KEEP the deployed settings."
    best = None
    for name, p in candidates.items():
        h, season = rows(hold, p), rows(nights, p)
        lines.append(line(name, h, season))
        gain = dep_hold["mae08"] - h["mae08"]
        worse = any(abs(bands(season).get(k, 0)) - abs(bands(dep_season).get(k, 0)) > BAND_SLACK_KWH for k in ("cold<4", "mid4-8", "mild>=8"))
        if gain >= RECOMMEND_GAIN_KWH and not worse and (best is None or gain > best[1]):
            best = (name, gain, p)
    if best:
        name, gain, p = best
        verdict = "SUGGEST the {} ({:.2f} kWh better on the held-out week): {}. Ask Andrew before applying.".format(name, gain, ", ".join("{} {}".format(k, round(p[k], 3)) for k in fit2.FREE))
    lines += ["", "**Verdict:** " + verdict, "", "Never auto-applied. Live drift alerts come from sensor.predbat_predheat_score on the box."]
    report = "\n".join(lines) + "\n"
    os.makedirs(os.path.join(DATA, "reports"), exist_ok=True)
    path = os.path.join(DATA, "reports", "{}.md".format(dt.date.today()))
    with open(path, "w") as f:
        f.write(report)
    print(report)
    subprocess.run(["osascript", "-e", 'display notification "{}" with title "PredHeat weekly report"'.format(verdict.replace('"', "'")[:200])], check=False)


if __name__ == "__main__":
    main()
