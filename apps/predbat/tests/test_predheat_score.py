# -----------------------------------------------------------------------------
# Tests for predheat_score_plugin — nightly PredHeat forecast score + drift alert
#
# Locks:
#   - the 00-08 score is the forecast PUBLISHED just after midnight against the
#     CH meter delta 00:00 -> 08:00 (the method used by hand since 2026-12-17)
#   - outdoor mean is time-weighted, so a burst of samples cannot skew the band
#   - drift needs a PATTERN (7-night median, or 3 same-sign big misses), never a
#     single bad night: the back-test's own error is ~0.7 kWh/night
#   - the alert fires on the transition into drift (or weekly while drifting),
#     read back from the published sensor so a deploy does not re-alert
#
# Run: cd apps/predbat && python3 tests/test_predheat_score.py
# -----------------------------------------------------------------------------

import os
import sys
from datetime import datetime, timedelta, timezone
from unittest.mock import MagicMock

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

import predheat_score_plugin as psp  # noqa: E402

MIDNIGHT = datetime(2026, 12, 19, 0, 0, tzinfo=timezone.utc)


def rec(t, state):
    """One HA history record."""
    return {"state": str(state), "last_updated": t.isoformat()}


def at(h, m=0, day=0):
    """A time relative to MIDNIGHT."""
    return MIDNIGHT + timedelta(days=day, hours=h, minutes=m)


def night_histories(day, forecast, actual, outdoor=8.0):
    """Histories for one night: forecast published at 00:04, meter rising by `actual` 00:00 -> 08:00."""
    base_kwh = 600.0 + 10 * day
    fc = [rec(at(23, 50, day - 1), 16.2), rec(at(0, 4, day), forecast), rec(at(0, 10, day), forecast - 0.2)]
    meter = [rec(at(23, 0, day - 1), base_kwh - 1.0), rec(at(0, 0, day) - timedelta(minutes=20), base_kwh), rec(at(3, 0, day), base_kwh + actual / 2), rec(at(7, 40, day), base_kwh + actual), rec(at(9, 0, day), base_kwh + actual + 1)]
    out = [rec(at(23, 0, day - 1), outdoor), rec(at(4, 0, day), outdoor)]
    return fc, meter, out


def test_scores_published_forecast_against_meter_delta():
    """12-19 by hand: forecast 6.83 published 00:04, meter +4.86 00-08 -> miss +1.97."""
    fc, meter, out = night_histories(0, 6.83, 4.86, outdoor=7.9)
    s = psp.score_night(fc, meter, out, MIDNIGHT)
    assert s["forecast"] == 6.83, s
    assert s["actual"] == 4.86, s
    assert s["miss"] == 1.97, s
    assert s["outdoor"] == 7.9, s
    assert s["band"] == "mid", s
    assert s["date"] == "2026-12-19", s


def test_forecast_before_midnight_is_not_used():
    """The 23:50 value is yesterday's whole-day forecast (16.2), never tonight's."""
    fc = [rec(at(23, 50, -1), 16.2)]
    _, meter, out = night_histories(0, 6.83, 4.86)
    assert psp.score_night(fc, meter, out, MIDNIGHT) is None


def test_missing_meter_after_eight_is_not_scored():
    """Without a meter reading at or after 08:00 there is no actual yet."""
    fc, meter, out = night_histories(0, 6.83, 4.86)
    # The 07:40 reading is the last one before 08:00, but nothing proves the meter was still alive at 08:00
    meter = [r for r in meter if psp.parse_time(r["last_updated"]) < at(8)]
    assert psp.score_night(fc, meter, out, MIDNIGHT) is None


def test_outdoor_mean_is_time_weighted():
    """1 h at 0 C then 7 h at 8 C is 7.0 C, however many samples the first hour holds."""
    hist = [rec(at(0, m), 0.0) for m in range(0, 60, 5)] + [rec(at(1), 8.0)]
    assert psp.time_weighted_mean(hist, at(0), at(8)) == 7.0


def test_band_thresholds():
    """Bands match the back-test: cold < 4 C, mild >= 8 C."""
    assert psp.band(3.9) == "cold"
    assert psp.band(4.0) == "mid"
    assert psp.band(8.0) == "mild"


def test_single_bad_night_is_not_drift():
    """One 3 kWh miss among good nights is noise, not drift."""
    misses = [0.1, -0.2, 0.3, 3.0]
    assert psp.drift(misses) == (False, "")


def test_seven_night_mean_drift():
    """A steady +0.8 kWh over 7 nights is drift (median rule)."""
    flagged, reason = psp.drift([0.8, 0.9, 0.7, 0.8, 0.6, 0.9, 0.9])
    assert flagged is True
    assert reason == "7-night median miss +0.80 kWh", reason


def test_mean_needs_four_nights():
    """Three nights cannot trip the median rule, however large."""
    assert psp.drift([0.9, 0.9, 0.9])[0] is False


def test_three_same_sign_big_misses_is_drift():
    """Three in a row over 1 kWh low is drift even if the week's mean is small."""
    flagged, reason = psp.drift([1.5, 1.4, 0.2, -1.2, -1.1, -1.3])
    assert flagged is True
    assert reason == "3 nights in a row over 1.0 kWh low", reason


def test_mixed_sign_big_misses_are_not_drift():
    """Big misses that alternate in sign are noise."""
    assert psp.drift([1.5, -1.4, 1.2])[0] is False


def test_nights_before_the_retune_do_not_count():
    """Drift counts only nights since SETTINGS_SINCE: big misses under old settings must not alert."""
    plugin, base = _plugin(prev_attrs={"drift": False}, since="2026-12-19")
    plugin.on_update()
    attrs = base.dashboard_item.call_args[0][2]
    assert attrs["nights_current_settings"] == 1, attrs
    assert attrs["drift"] is False
    assert len(attrs["nights"]) == 8
    base.call_service_wrapper.assert_not_called()


def _plugin(prev_attrs=None, now=None, since="2026-12-01"):
    """Plugin with a mocked base whose history holds 8 nights."""
    base = MagicMock()
    base.log = MagicMock()
    base.prefix = "predbat"
    base.now_utc = now or (MIDNIGHT + timedelta(hours=8, minutes=20))
    fc, meter, out = [], [], []
    for day in range(-7, 1):
        f, m, o = night_histories(day, 6.0, 4.5)  # +1.5 every night: drift
        fc += f
        meter += m
        out += o
    histories = {psp.FORECAST_ENTITY: fc, psp.METER_ENTITY: meter, psp.OUTDOOR_ENTITY: out}
    base.get_history_wrapper = MagicMock(side_effect=lambda entity_id, days=30, required=True, tracked=True: [sorted(histories[entity_id], key=lambda r: r["last_updated"])])
    base.get_state_wrapper = MagicMock(return_value={"state": "0", "attributes": prev_attrs} if prev_attrs is not None else None)
    psp.SETTINGS_SINCE = since
    return psp.PredheatScorePlugin(base), base


def test_publishes_score_and_alerts_on_entering_drift():
    """First morning in drift: sensor published with the night's miss, one notification sent."""
    plugin, base = _plugin(prev_attrs={"drift": False})
    plugin.on_update()
    base.dashboard_item.assert_called_once()
    entity, state, attrs = base.dashboard_item.call_args[0]
    assert entity == "sensor.predbat_predheat_score"
    assert state == 1.5
    assert attrs["drift"] is True
    assert attrs["date"] == "2026-12-19"
    assert len(attrs["nights"]) == 8
    base.call_service_wrapper.assert_called_once()
    assert base.call_service_wrapper.call_args[0][0] == psp.NOTIFY_SERVICE


def test_no_second_alert_while_still_drifting():
    """Already drifting and alerted 2 days ago: publish, but do not notify again."""
    plugin, base = _plugin(prev_attrs={"drift": True, "last_alert": "2026-12-17"})
    plugin.on_update()
    base.dashboard_item.assert_called_once()
    base.call_service_wrapper.assert_not_called()


def test_weekly_reminder_while_drifting():
    """Still drifting a week after the last alert: remind once."""
    plugin, base = _plugin(prev_attrs={"drift": True, "last_alert": "2026-12-12"})
    plugin.on_update()
    base.call_service_wrapper.assert_called_once()


def test_scores_once_per_morning_and_not_before_0815():
    """Before 08:15 nothing happens; after, one score per day however many cycles run."""
    plugin, base = _plugin(prev_attrs={"drift": False}, now=MIDNIGHT + timedelta(hours=8, minutes=10))
    plugin.on_update()
    base.dashboard_item.assert_not_called()
    base.now_utc = MIDNIGHT + timedelta(hours=8, minutes=20)
    plugin.on_update()
    plugin.on_update()
    assert base.dashboard_item.call_count == 1


def test_history_failure_publishes_nothing():
    """A recorder failure must not publish a zero score or crash the cycle."""
    plugin, base = _plugin(prev_attrs={"drift": False})
    base.get_history_wrapper = MagicMock(side_effect=ValueError("no history"))
    plugin.on_update()
    base.dashboard_item.assert_not_called()
    base.call_service_wrapper.assert_not_called()


TESTS = [
    test_scores_published_forecast_against_meter_delta,
    test_forecast_before_midnight_is_not_used,
    test_missing_meter_after_eight_is_not_scored,
    test_outdoor_mean_is_time_weighted,
    test_band_thresholds,
    test_single_bad_night_is_not_drift,
    test_seven_night_mean_drift,
    test_mean_needs_four_nights,
    test_three_same_sign_big_misses_is_drift,
    test_mixed_sign_big_misses_are_not_drift,
    test_publishes_score_and_alerts_on_entering_drift,
    test_no_second_alert_while_still_drifting,
    test_weekly_reminder_while_drifting,
    test_scores_once_per_morning_and_not_before_0815,
    test_history_failure_publishes_nothing,
    test_nights_before_the_retune_do_not_count,
]

if __name__ == "__main__":
    failed = 0
    for t in TESTS:
        try:
            t()
            print("PASSED", t.__name__)
        except AssertionError as e:
            failed += 1
            print("FAILED", t.__name__, e)
    print("test_predheat_score: {}".format("ALL PASSED" if not failed else "{} FAILED".format(failed)))
    sys.exit(1 if failed else 0)
