import os

HERE = os.path.dirname(os.path.abspath(__file__))
DATA = os.environ.get("PREDHEAT_BACKTEST_DATA", os.path.join(HERE, "data"))
import sys, datetime as dt

sys.path.insert(0, HERE)
import backtest as bt
from load import load

d = load(DATA + "/hourly.csv")
t0 = int(dt.datetime(2026, 12, 19, tzinfo=dt.timezone.utc).timestamp())
ext = {}
for h in range(25):
    v = d["out"].get(t0 + min(h, 9) * 3600, 7.9)
    for m in range(0, 60, 5):
        ext[h * 60 + m - 30] = v
n = dict(day=dt.date(2026, 12, 19), ext=ext, hall0=(d["hall"][t0 - 3600] + d["hall"][t0]) / 2, vol0=d["vol"][t0 - 3600])
b, t = bt.simulate(n, bt.LIVE)
print("12-19 sim 00-04", round(b[0], 2), "04-08", round(b[1], 2), "00-08", round(b[0] + b[1], 2), "hall0", round(n["hall0"], 2), "vol0", round(n["vol0"], 2))
