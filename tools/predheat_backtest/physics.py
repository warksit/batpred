"""Night-level decomposition: thermal heat vs (hall-out), COP vs outdoor/brine/flow."""
import os

HERE = os.path.dirname(os.path.abspath(__file__))
DATA = os.environ.get("PREDHEAT_BACKTEST_DATA", os.path.join(HERE, "data"))
import sys, csv, datetime as dt, statistics as st
import numpy as np

sys.path.insert(0, HERE)
from load import load

d = load(DATA + "/hourly.csv")
x = {}
for row in csv.DictReader(open(DATA + "/hourly2.csv")):
    k = {228: "gout", 231: "flow", 233: "rset", 235: "brine"}[int(row["metadata_id"])]
    if row["mean"]:
        x.setdefault(k, {})[int(float(row["start_ts"]))] = float(row["mean"])
rows = []
day = dt.date(2026, 10, 29)
while day <= dt.date(2026, 12, 18):
    t0 = int(dt.datetime(day.year, day.month, day.day, tzinfo=dt.timezone.utc).timestamp())
    try:
        for a, b, name in ((0, 8, "night"), (0, 24, "day")):
            el = d["elec_kwh"][t0 + (b - 1) * 3600] - d["elec_kwh"][t0 + (a - 1) * 3600]
            th = d["heat_kwh"][t0 + (b - 1) * 3600] - d["heat_kwh"][t0 + (a - 1) * 3600]
            hrs = range(a, b)
            out = st.mean(d["out"][t0 + h * 3600] for h in hrs)
            hall = st.mean(d["hall"][t0 + h * 3600] for h in hrs)

            def m(k):
                v = [x[k][t0 + h * 3600] for h in hrs if t0 + h * 3600 in x.get(k, {})]
                return st.mean(v) if v else float("nan")

            if el > 0.5:
                rows.append(dict(day=day, span=name, el=el, th=th, cop=th / el, out=out, dT=hall - out, rset=m("rset"), brine=m("brine"), flow=m("flow"), gout=m("gout")))
    except KeyError:
        pass
    day += dt.timedelta(days=1)

for span in ("night", "day"):
    R = [r for r in rows if r["span"] == span]
    dT = np.array([r["dT"] for r in R])
    th = np.array([r["th"] for r in R])
    el = np.array([r["el"] for r in R])
    out = np.array([r["out"] for r in R])
    cop = np.array([r["cop"] for r in R])
    print(f"== {span} n={len(R)}")
    for name, y in (("thermal", th), ("elec", el)):
        for deg in (1, 2):
            c = np.polyfit(dT, y, deg)
            res = y - np.polyval(c, dT)
            print(f"  {name} vs dT deg{deg}: coef {np.round(c, 3)} residual sd {res.std(ddof=deg + 1):.2f}")
        # residual of linear fit by outdoor band
        c = np.polyfit(dT, y, 1)
        res = y - np.polyval(c, dT)
        print(f"  {name} linear-fit residual: cold(<4) {res[out < 4].mean():+.2f}  mid {res[(out >= 4) & (out < 8)].mean():+.2f}  mild(>=8) {res[out >= 8].mean():+.2f}")
    c = np.polyfit(out, cop, 1)
    print(f"  COP vs outdoor: {np.round(c, 3)}  cold {cop[out < 4].mean():.2f} mid {cop[(out >= 4) & (out < 8)].mean():.2f} mild {cop[out >= 8].mean():.2f}")
    for k in ("rset", "brine", "flow"):
        v = np.array([r[k] for r in R])
        ok = ~np.isnan(v)
        if ok.sum() > 5:
            print(f"  {k}: cold {np.nanmean(v[out < 4]):.1f} mid {np.nanmean(v[(out >= 4) & (out < 8)]):.1f} mild {np.nanmean(v[out >= 8]):.1f}; vs outdoor slope {np.polyfit(out[ok], v[ok], 1)[0]:.2f}/C")
    if span == "night":
        for r in sorted(R, key=lambda r: r["out"])[:4] + sorted(R, key=lambda r: r["out"])[-3:]:
            print("   ", r["day"], f"out {r['out']:.1f} dT {r['dT']:.1f} el {r['el']:.2f} th {r['th']:.2f} cop {r['cop']:.2f} rset {r['rset']:.1f} brine {r['brine']:.1f}")
