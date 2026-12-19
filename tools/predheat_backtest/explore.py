import os

HERE = os.path.dirname(os.path.abspath(__file__))
DATA = os.environ.get("PREDHEAT_BACKTEST_DATA", os.path.join(HERE, "data"))
import sys, datetime as dt

sys.path.insert(0, HERE)
from load import load

d = load(DATA + "/hourly.csv")
start = int(dt.datetime(2026, 10, 28, tzinfo=dt.timezone.utc).timestamp())
for day in range(0, 53):
    t0 = start + day * 86400
    e = d["elec_kwh"]

    def blk(a, b):
        try:
            return e[t0 + (b - 1) * 3600] - e[t0 + (a - 1) * 3600]
        except KeyError:
            return None

    outs = [d["out"].get(t0 + h * 3600) for h in range(8)]
    halls = [d["hall"].get(t0 + h * 3600) for h in range(8)]
    miss = sum(1 for x in outs + halls if x is None)
    n8, d24 = blk(0, 8), blk(0, 24)
    om = sum(x for x in outs if x is not None) / max(1, len([x for x in outs if x is not None]))
    print(
        dt.datetime.utcfromtimestamp(t0).date(),
        "00-08",
        None if n8 is None else round(n8, 2),
        "day",
        None if d24 is None else round(d24, 2),
        "out",
        round(om, 1),
        "hall0",
        halls[0] and round(halls[0], 1),
        "vol23",
        d["vol"].get(t0 - 3600) and round(d["vol"][t0 - 3600], 1),
        "miss",
        miss,
    )
