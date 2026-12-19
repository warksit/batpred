"""Score the exact settings being deployed (rounded) against live, all nights."""
import os

HERE = os.path.dirname(os.path.abspath(__file__))
DATA = os.environ.get("PREDHEAT_BACKTEST_DATA", os.path.join(HERE, "data"))
import sys

sys.path.insert(0, HERE)
import backtest as bt, fit2

DEPLOY = {**bt.LIVE, "cop_a": 3.74, "cop_b": 0.051, "heat_loss_watts": 236, "heat_loss_degrees": 0.053, "heat_gain_static": 765}
for name, p in (("LIVE", bt.LIVE), ("DEPLOY t18.9", {**DEPLOY, "day_target": 18.9}), ("DEPLOY t19.0", {**DEPLOY, "day_target": 19.0}), ("DEPLOY t18.5", {**DEPLOY, "day_target": 18.5})):
    print(name, "all", fit2.fmt(fit2.summarise_rows([(n, b) for n, b, t in bt.score(fit2.ALL, p)])))
    print("   hold-out", fit2.fmt(fit2.summarise_rows([(n, b) for n, b, t in bt.score(fit2.TEST, p)])))
