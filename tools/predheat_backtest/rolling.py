"""Rolling-window refit: fit the loss params (with the COP curve) on the last N nights, score each candidate on them."""
import sys
import os

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import backtest as bt  # noqa: E402
import fit2  # noqa: E402

COP = dict(cop_a=3.74, cop_b=0.051)


def fit_recent(nights, base, seed=7):
    """Fit fit2.FREE on the given nights starting from base physics."""
    saved = dict(bt.LIVE)
    bt.LIVE.clear()
    bt.LIVE.update(base)
    try:
        return fit2.fit(nights, fit2.FREE, seed=seed)
    finally:
        bt.LIVE.clear()
        bt.LIVE.update(saved)


if __name__ == "__main__":
    window = int(sys.argv[1]) if len(sys.argv) > 1 else 21
    recent = fit2.ALL[-window:]
    deployed = {**bt.LIVE, **COP, "heat_loss_watts": 236, "heat_loss_degrees": 0.053, "heat_gain_static": 765, "day_target": 19.0}
    p = fit_recent(recent, {**bt.LIVE, **COP})
    p_flat = fit_recent(recent, dict(bt.LIVE))
    print("window", recent[0]["day"], "-", recent[-1]["day"])
    for name, q in (("LIVE(12-17)", bt.LIVE), ("DEPLOYED", deployed), ("RECENT+COP", p), ("RECENT flat", p_flat)):
        print(f"{name:12}", {k: round(q[k], 3) for k in fit2.FREE}, fit2.fmt(fit2.summarise_rows([(n, b) for n, b, t in bt.score(recent, q)])))
