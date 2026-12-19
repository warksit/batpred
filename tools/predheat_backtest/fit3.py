"""Which physics change closes the cold-night gap? COP curve vs weather-compensation curve, each refit."""
import os

HERE = os.path.dirname(os.path.abspath(__file__))
DATA = os.environ.get("PREDHEAT_BACKTEST_DATA", os.path.join(HERE, "data"))
import sys, json

sys.path.insert(0, HERE)
import backtest as bt, fit2

COP = dict(cop_a=3.74, cop_b=0.051)  # measured night COP vs outdoor (derived heat / meter)
WC = dict(wc_a=29.5, wc_b=-0.45)  # measured flow temp vs outdoor (cold 28.3, mild 23.9)
VARIANTS = {"A live physics": {}, "B + COP curve": COP, "C + heat curve": WC, "D + both": {**COP, **WC}}

if __name__ == "__main__":
    out = {}
    for name, extra in VARIANTS.items():
        base = {**bt.LIVE, **extra}

        # refit loss params with this physics: train-only (hold-out) and all-nights
        def fit_with(nights, seed):
            saved = dict(bt.LIVE)
            bt.LIVE.clear()
            bt.LIVE.update(base)
            try:
                return fit2.fit(nights, fit2.FREE, seed=seed)
            finally:
                bt.LIVE.clear()
                bt.LIVE.update(saved)

        ptr = fit_with(fit2.TRAIN, 5)
        pall = fit_with(fit2.ALL, 6)
        test = fit2.summarise_rows([(n, b) for n, b, t in bt.score(fit2.TEST, ptr)])
        alls = fit2.summarise_rows([(n, b) for n, b, t in bt.score(fit2.ALL, pall)])
        tb = bt.summarise(bt.score(fit2.ALL, pall))["temp_bias"]
        print(name, "| params", {k: round(pall[k], 3) for k in fit2.FREE}, flush=True)
        print("   all-nights", fit2.fmt(alls), "temp_bias", round(tb, 2), flush=True)
        print("   hold-out  ", fit2.fmt(test), flush=True)
        out[name] = dict(params=pall, all=alls, test=test, temp_bias=tb)
    json.dump(out, open(DATA + "/fit3.json", "w"), indent=1, default=str)
