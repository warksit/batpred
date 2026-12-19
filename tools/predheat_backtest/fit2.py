"""Restricted refit with a chronological hold-out, daily total in the objective, and an empirical baseline."""
import os

HERE = os.path.dirname(os.path.abspath(__file__))
DATA = os.environ.get("PREDHEAT_BACKTEST_DATA", os.path.join(HERE, "data"))
import sys, random, json, statistics as st

sys.path.insert(0, HERE)
import backtest as bt
from load import load
from multiprocessing import Pool

d = load(DATA + "/hourly.csv")
ALL = bt.make_nights(d)
TRAIN, TEST = ALL[:35], ALL[35:]
FREE = dict(heat_loss_watts=(150, 500), heat_gain_static=(0, 800), heat_loss_degrees=(0.01, 0.08), day_target=(17.0, 19.0))


def obj(nights, p):
    s = bt.summarise(bt.score(nights, p))
    return s["mae_block"] + 0.25 * s["mae08"] + 0.25 * s["mae_day"] / 3, s


def ev(args):
    nights, p = args
    o, s = obj(nights, p)
    return o, p


def fit(nights, free, seed=1):
    random.seed(seed)

    def rnd():
        p = dict(bt.LIVE)
        for k, (a, b) in free.items():
            p[k] = random.uniform(a, b)
        return p

    def pert(p, sc):
        q = dict(p)
        for k, (a, b) in free.items():
            q[k] = min(b, max(a, q[k] + random.gauss(0, (b - a) * sc)))
        return q

    with Pool(8) as pool:
        pop = sorted(pool.map(ev, [(nights, rnd()) for _ in range(300)]), key=lambda x: x[0])
        for sc in [0.1, 0.06, 0.04, 0.02, 0.01]:
            el = pop[:15]
            pop = sorted(el + pool.map(ev, [(nights, pert(e[1], sc)) for e in el for _ in range(10)]), key=lambda x: x[0])
    return pop[0][1]


def fmt(s):
    return {k: (round(v, 2) if isinstance(v, float) else v) for k, v in s.items()}


def baseline(train, test):
    """Per-4h-block linear fit kWh = a + b*(hall0 - out_block_mean), fitted on train."""

    def feats(n, i):
        a, b = bt.BLOCKS[i]
        outs = [n["ext"][m] for m in range(a * 60, b * 60, 60) if m in n["ext"]]
        return n["hall0"] - st.mean(outs)

    coefficients = []
    for i in range(6):
        xs = [feats(n, i) for n in train]
        ys = [n["actual"][i] for n in train]
        mx, my = st.mean(xs), st.mean(ys)
        slope = sum((x - mx) * (y - my) for x, y in zip(xs, ys)) / sum((x - mx) ** 2 for x in xs)
        coefficients.append((my - slope * mx, slope))
    rows = []
    for n in test:
        pred = [max(0.0, coefficients[i][0] + coefficients[i][1] * feats(n, i)) for i in range(6)]
        rows.append((n, pred))
    return coefficients, rows


def summarise_rows(rows):
    n08 = [(sum(b[:2]), sum(n["actual"][:2]), n["out_mean"]) for n, b in rows]
    out = dict(
        mae08=st.mean(abs(f - a) for f, a, _ in n08),
        bias08=st.mean(f - a for f, a, _ in n08),
        mae_day=st.mean(abs(sum(b) - sum(n["actual"])) for n, b in rows),
        bias_day=st.mean(sum(b) - sum(n["actual"]) for n, b in rows),
        mae_block=st.mean(abs(b[i] - n["actual"][i]) for n, b in rows for i in range(6)),
    )
    for name, lo, hi in (("cold<4", -99, 4), ("mid4-8", 4, 8), ("mild>=8", 8, 99)):
        v = [f - a for f, a, o in n08 if lo <= o < hi]
        out[name] = (round(st.mean(v), 2), len(v)) if v else None
    return out


if __name__ == "__main__":
    print("train", TRAIN[0]["day"], "-", TRAIN[-1]["day"], "test", TEST[0]["day"], "-", TEST[-1]["day"])
    live_rows = [(n, b) for n, b, t in bt.score(TEST, bt.LIVE)]
    print("LIVE   test", fmt(summarise_rows(live_rows)))
    p = fit(TRAIN, FREE)
    print("FIT params", {k: round(p[k], 3) for k in FREE})
    print("FIT    test", fmt(summarise_rows([(n, b) for n, b, t in bt.score(TEST, p)])))
    print("FIT   train", fmt(summarise_rows([(n, b) for n, b, t in bt.score(TRAIN, p)])))
    s = bt.summarise(bt.score(TEST, p))
    print("FIT test temp bias/mae", round(s["temp_bias"], 2), round(s["temp_mae"], 2))
    coefficients, brows = baseline(TRAIN, TEST)
    print("BASE   test", fmt(summarise_rows(brows)), "coefficients", [(round(a, 2), round(b, 3)) for a, b in coefficients])
    # full-data fit for the recommendation
    pall = fit(ALL, FREE, seed=2)
    print("ALL params", {k: round(pall[k], 3) for k in FREE})
    print("ALL   all", fmt(summarise_rows([(n, b) for n, b, t in bt.score(ALL, pall)])))
    print("LIVE  all", fmt(summarise_rows([(n, b) for n, b, t in bt.score(ALL, bt.LIVE)])))
    # residual driver: 00-08 residual vs (target - hall0) under LIVE
    res = [(18.0 - n["hall0"], sum(b[:2]) - sum(n["actual"][:2]), n["out_mean"]) for n, b, t in bt.score(ALL, bt.LIVE)]
    for name, idx in (("target-hall0", 0), ("outdoor", 2)):
        xs = [r[idx] for r in res]
        ys = [r[1] for r in res]
        mx, my = st.mean(xs), st.mean(ys)
        r = sum((x - mx) * (y - my) for x, y in zip(xs, ys)) / (sum((x - mx) ** 2 for x in xs) * sum((y - my) ** 2 for y in ys)) ** 0.5
        print("LIVE 00-08 residual corr with", name, round(r, 2))
    json.dump(dict(train_fit=p, all_fit=pall), open(DATA + "/best2.json", "w"), indent=1)
