"""Self-checks for the PredHeat back-test harness (run: python3 test_backtest.py)."""
import datetime as dt
import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import backtest as bt  # noqa: E402


def synthetic_night(outdoor):
    """A night at a constant outdoor temperature, hallway at 17.5 C, water at 20 C."""
    ext = {m: outdoor for m in range(-30, 25 * 60, bt.PREDICT_STEP)}
    return dict(day=dt.date(2026, 12, 1), ext=ext, hall0=17.5, vol0=20.0)


def energy(night, params):
    """Total simulated electrical kWh over the day."""
    blocks, _ = bt.simulate(night, params)
    return sum(blocks)


def test_heats_on_a_cold_night():
    """The live settings must draw energy on a 0 C night that starts below target."""
    assert energy(synthetic_night(0.0), bt.LIVE) > 1.0


def test_cop_scales_energy_exactly():
    """Halving a flat COP leaves the thermal model alone, so electricity exactly doubles."""
    night = synthetic_night(0.0)
    base = energy(night, {**bt.LIVE, "cop": 4.5})
    half = energy(night, {**bt.LIVE, "cop": 2.25})
    assert abs(half - 2 * base) < 0.02, (base, half)


def test_cop_curve_uses_the_table_value():
    """heat_cop = table max must make the table value the COP used: the curve at 0 C equals flat 3.74."""
    night = synthetic_night(0.0)
    curve = energy(night, {**bt.LIVE, "cop_a": 3.74, "cop_b": 0.051})
    flat = energy(night, {**bt.LIVE, "cop": 3.74})
    assert abs(curve - flat) < 0.02, (curve, flat)


if __name__ == "__main__":
    for name, fn in list(globals().items()):
        if name.startswith("test_"):
            fn()
            print("PASS", name)
