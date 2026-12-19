"""Replay PredHeat.run_simulation (the live code, unmodified) over past nights.

Each night: forecast made at 00:00 UTC with the real hallway temperature, the real
outdoor temperatures as a perfect weather forecast, volume temp = gshp_volume_temp
mean of 23:00-24:00, heating off at 00:00 (22:00-00:00 timer block). Scored against
the CH-only meter in 4 h blocks.
"""
import os

HERE = os.path.dirname(os.path.abspath(__file__))
DATA = os.environ.get("PREDHEAT_BACKTEST_DATA", os.path.join(HERE, "data"))
import sys, datetime as dt

sys.path.insert(0, os.path.join(HERE, "..", "..", "apps", "predbat"))
sys.path.insert(0, HERE)
from predheat import PredHeat, DELTA_CORRECTION, PREDICT_STEP
from load import load

BLOCKS = [(0, 4), (4, 8), (8, 12), (12, 16), (16, 20), (20, 24)]


def make_nights(d, first=dt.date(2026, 10, 29), last=dt.date(2026, 12, 18), skip=(dt.date(2026, 11, 3),)):
    """Build per-night replay inputs between first and last (inclusive); last=None means the latest complete day."""
    if last is None:
        last = dt.datetime.fromtimestamp(max(d["elec_kwh"]), dt.timezone.utc).date()  # an incomplete last day is skipped below
    nights = []
    day = first
    while day <= last:
        if day not in skip:
            t0 = int(dt.datetime(day.year, day.month, day.day, tzinfo=dt.timezone.utc).timestamp())
            e = d["elec_kwh"]
            try:
                actual = [e[t0 + (b - 1) * 3600] - e[t0 + (a - 1) * 3600] for a, b in BLOCKS]
                ext = {}
                for h in range(25):
                    v0 = d["out"][t0 + h * 3600 - 3600] if h == 0 else d["out"][t0 + (h - 1) * 3600]
                    v1 = d["out"][t0 + h * 3600] if h < 24 else d["out"].get(t0 + 24 * 3600, v0)
                    # hourly means sit at the half-hour; linear interpolation between them
                    for m in range(0, 60, PREDICT_STEP):
                        ext[h * 60 + m - 30] = v0 + (v1 - v0) * m / 60.0
                hall0 = (d["hall"][t0 - 3600] + d["hall"][t0]) / 2
                vol0 = d["vol"].get(t0 - 3600, hall0 + 2)
                hall = [d["hall"].get(t0 + h * 3600) for h in range(24)]
                nights.append(dict(day=day, actual=actual, ext=ext, hall0=hall0, vol0=vol0, hall=hall, out_mean=sum(d["out"][t0 + h * 3600] for h in range(8)) / 8))
            except KeyError as exc:
                print("skip", day, exc, file=sys.stderr)
        day += dt.timedelta(days=1)
    return nights


class _Cap:
    def __init__(self):
        self.store = {}

    def __call__(self, name, state=None, attributes=None):
        self.store[name] = (state, attributes)


def simulate(night, p):
    """Run the live run_simulation for one night; returns (block energies, hourly internal temps)."""
    ph = PredHeat.__new__(PredHeat)
    cap = _Cap()
    ph.log = lambda *a, **k: None
    ph.set_state = cap
    ph.prefix = "predheat"
    ph.forecast_days = 1
    ph.minutes_now = 0
    ph.midnight_utc = dt.datetime(night["day"].year, night["day"].month, night["day"].day, tzinfo=dt.timezone.utc)
    ph.internal_temperature = {0: night["hall0"]}
    ph.external_temperature = {0: night["ext"][0]}
    ph.temperatures = night["ext"]
    day_t, night_t, day_start = p["day_target"], p["night_target"], p.get("day_start_h", 0)
    ph.target_temperature = {0: day_t}
    ph.get_historical = lambda data, minute, default=0: (day_t if day_start * 60 <= minute < 22 * 60 else night_t)
    ph.heat_energy_today = 0
    ph.import_today_cost = 0
    ph.rate_import = {}
    ph.smart_thermostat = False
    ph.hysteresis_on = p.get("hysteresis", 0.5)
    ph.hysteresis_off = p.get("hysteresis_off", 0.1)
    ph.mode = "pump"
    ph.weather_compensation_enabled = "wc_a" in p
    ph.weather_compensation = {k: p["wc_a"] + p["wc_b"] * k for k in range(-20, 21)} if "wc_a" in p else {}
    if "cop_table" in p:
        ph.heat_pump_efficiency = PredHeat.fill_table_gaps(ph, {int(k): float(v) for k, v in p["cop_table"].items()})
    elif "cop_a" in p:
        ph.heat_pump_efficiency = {k: max(1.5, p["cop_a"] + p["cop_b"] * k) for k in range(-20, 21)}
    else:
        ph.heat_pump_efficiency = {k: p["cop"] for k in range(-20, 21)}
    ph.heat_pump_efficiency_max = max(ph.heat_pump_efficiency.values())
    ph.delta_correction = PredHeat.fill_table_gaps(ph, dict(DELTA_CORRECTION))
    ph.flow_temp = p["flow_temp"]
    ph.flow_difference_target = 5
    ph.heat_loss_watts = p["heat_loss_watts"]
    ph.heat_loss_degrees = p["heat_loss_degrees"]
    ph.watt_per_degree = ph.heat_loss_watts / ph.heat_loss_degrees
    ph.heat_gain_static = p["heat_gain_static"]
    ph.heat_output = p["heat_output"]
    ph.heat_volume = p["heat_volume"]
    ph.heat_max_power = p["heat_power"]
    ph.heat_min_power = p["heat_power"]
    ph.heat_cop = p.get("heat_cop", ph.heat_pump_efficiency_max)
    ph.run_simulation(night["vol0"], False, save="best")
    res = cap.store["predheat.heat_energy"][1]["results"]
    temps = cap.store["predheat.internal_temp"][1]["results"]
    vals = list(res.values())  # every 10 min, cumulative AFTER the step at that minute
    keys = list(temps.values())

    def at(h):
        i = h * 6 - 1
        return 0.0 if i < 0 else vals[min(i, len(vals) - 1)]

    blocks = [at(b) - at(a) for a, b in BLOCKS]
    hourly_temp = [keys[min(h * 6, len(keys) - 1)] for h in range(24)]
    return blocks, hourly_temp


LIVE = dict(day_target=18.0, night_target=12.0, heat_loss_watts=269, heat_loss_degrees=0.03, heat_gain_static=391, heat_output=55000, heat_volume=300, heat_power=9000, cop=4.5, flow_temp=35)


def score(nights, p):
    rows = []
    for n in nights:
        b, t = simulate(n, p)
        rows.append((n, b, t))
    return rows


def summarise(rows):
    import statistics as st

    n08 = [(sum(b[:2]), sum(n["actual"][:2]), n["out_mean"]) for n, b, t in rows]
    day = [(sum(b), sum(n["actual"])) for n, b, t in rows]
    blk = [abs(b[i] - n["actual"][i]) for n, b, t in rows for i in range(6)]
    temp_err = [t[h] - n["hall"][h] for n, b, t in rows for h in range(24) if n["hall"][h] is not None]
    mae08 = st.mean(abs(f - a) for f, a, _ in n08)
    bias08 = st.mean(f - a for f, a, _ in n08)
    mae_day = st.mean(abs(f - a) for f, a in day)
    bias_day = st.mean(f - a for f, a in day)
    cold = [f - a for f, a, o in n08 if o < 4]
    mild = [f - a for f, a, o in n08 if o >= 8]
    mid = [f - a for f, a, o in n08 if 4 <= o < 8]
    return dict(
        mae08=mae08,
        bias08=bias08,
        mae_day=mae_day,
        bias_day=bias_day,
        mae_block=st.mean(blk),
        cold=st.mean(cold) if cold else None,
        mid=st.mean(mid) if mid else None,
        mild=st.mean(mild) if mild else None,
        n_cold=len(cold),
        n_mild=len(mild),
        temp_bias=st.mean(temp_err),
        temp_mae=st.mean(abs(x) for x in temp_err),
    )


if __name__ == "__main__":
    d = load(DATA + "/hourly.csv")
    nights = make_nights(d)
    print("nights", len(nights))
    s = summarise(score(nights, LIVE))
    print("LIVE", {k: (round(v, 2) if isinstance(v, float) else v) for k, v in s.items()})
