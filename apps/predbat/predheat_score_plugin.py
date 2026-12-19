# -----------------------------------------------------------------------------
# PredHeat Score Plugin for Predbat (Mum's GSHP)
# Observe-only: once each morning, scores last night's PredHeat forecast against
# the heat pump's CH meter and alerts when the misses show a PATTERN (drift).
#
# Score: the 00-08 forecast PredHeat published just after local midnight
# (predheat.heat_energy_h8 — heat_energy resets at midnight, so +8 h is the
# whole 00-08 block) against the CH-only meter delta 00:00 -> 08:00. That is
# the hand method used since 2026-12-17, now automated.
#
# Drift: a 7-night MEDIAN miss beyond DRIFT_MEAN_KWH (needs >= 4 nights), or the
# last 3 nights all missing the same way by more than DRIFT_STREAK_KWH. One bad
# night is noise: the 2026-12-19 back-test's own error is ~0.7 kWh/night.
#
# Stateless across deploys: every morning it scores the last 8 nights again from
# recorder history, and reads its previous drift/alert state back from the
# sensor it published, so a deploy neither loses the window nor re-alerts.
#
# It never changes a setting. Retuning stays a human decision: the 50-night
# back-test showed heat loss and static gain are not separately identifiable
# (tools/predheat_backtest/rolling.py).
# -----------------------------------------------------------------------------

from datetime import datetime, timedelta

from plugin_system import PredBatPlugin
from utils import str2time

FORECAST_ENTITY = "predheat.heat_energy_h8"
METER_ENTITY = "sensor.gshp_heating_electrical_energy"  # CH only (Modbus split), cumulative kWh
OUTDOOR_ENTITY = "sensor.gw1200a_outdoor_temperature"
NOTIFY_SERVICE = "notify/mobile_app_andrew_iphone"
SENSOR_SUFFIX = "predheat_score"

# Drift only counts nights scored under the CURRENT settings. Move this forward at every retune:
# nights before it ran different physics, so mixing them in would raise a false alarm (or hide one).
# 2026-12-21 is the first night with both the 2026-12-19 COP-curve set and target 19 (24 h lag).
SETTINGS_SINCE = "2026-12-21"

SCORE_AFTER_MINUTES = 8 * 60 + 15  # local; the 07:00-08:00 meter statistics are in by then
FORECAST_PUBLISH_WINDOW = timedelta(minutes=20)  # first PredHeat run after midnight
NIGHT_HOURS = 8
HISTORY_DAYS = 9  # 8 nights + the evening before the first
WINDOW_NIGHTS = 7
DRIFT_MEAN_KWH = 0.7
DRIFT_MIN_NIGHTS = 4
DRIFT_STREAK_KWH = 1.0
DRIFT_STREAK_NIGHTS = 3
REMIND_DAYS = 7
COLD_BELOW_C = 4.0
MILD_FROM_C = 8.0


def parse_time(value):
    """Parse an HA timestamp (ISO, or Predbat's history-cache format) into an aware datetime."""
    if isinstance(value, datetime):
        return value
    try:
        return datetime.fromisoformat(str(value).replace("Z", "+00:00"))
    except ValueError:
        return str2time(str(value))


def _numeric(history):
    """(time, float) pairs for the records whose state is a number, in time order."""
    out = []
    for record in history or []:
        try:
            out.append((parse_time(record["last_updated"]), float(record["state"])))
        except (KeyError, TypeError, ValueError):
            continue
    out.sort(key=lambda p: p[0])
    return out


def value_at(history, when):
    """The last numeric state at or before `when`, or None."""
    value = None
    for t, v in _numeric(history):
        if t > when:
            break
        value = v
    return value


def first_in(history, start, end):
    """The first numeric state recorded in [start, end), or None."""
    for t, v in _numeric(history):
        if start <= t < end:
            return v
    return None


def time_weighted_mean(history, start, end):
    """Mean of a step series over [start, end), each state weighted by how long it held."""
    points = _numeric(history)
    current = value_at(history, start)
    t_prev, total, weight = start, 0.0, 0.0
    for t, v in points:
        if t <= start:
            continue
        if t >= end:
            break
        if current is not None:
            total += current * (t - t_prev).total_seconds()
            weight += (t - t_prev).total_seconds()
        current, t_prev = v, t
    if current is not None:
        total += current * (end - t_prev).total_seconds()
        weight += (end - t_prev).total_seconds()
    return round(total / weight, 1) if weight else None


def band(outdoor):
    """Temperature band, as the back-test reports it."""
    if outdoor < COLD_BELOW_C:
        return "cold"
    if outdoor >= MILD_FROM_C:
        return "mild"
    return "mid"


def score_night(forecast_history, meter_history, outdoor_history, midnight):
    """Score the 00-08 block starting at `midnight`; None when the data cannot support a score."""
    end = midnight + timedelta(hours=NIGHT_HOURS)
    forecast = first_in(forecast_history, midnight, midnight + FORECAST_PUBLISH_WINDOW)
    start_kwh = value_at(meter_history, midnight)
    end_kwh = value_at(meter_history, end)
    meter_alive = any(t >= end for t, _ in _numeric(meter_history))
    outdoor = time_weighted_mean(outdoor_history, midnight, end)
    if forecast is None or start_kwh is None or end_kwh is None or not meter_alive or outdoor is None:
        return None
    actual = round(end_kwh - start_kwh, 2)
    return {
        "date": midnight.date().isoformat(),
        "forecast": round(forecast, 2),
        "actual": actual,
        "miss": round(forecast - actual, 2),
        "outdoor": outdoor,
        "band": band(outdoor),
    }


def drift(misses):
    """(flagged, reason) over the misses, oldest first. Needs a pattern, never one night."""
    recent = misses[-WINDOW_NIGHTS:]
    if len(recent) >= DRIFT_MIN_NIGHTS:
        # Median, not mean: one 3 kWh night must not trip it on its own
        ordered = sorted(recent)
        mid = len(ordered) // 2
        median = ordered[mid] if len(ordered) % 2 else (ordered[mid - 1] + ordered[mid]) / 2
        if abs(median) > DRIFT_MEAN_KWH:
            return True, "{}-night median miss {:+.2f} kWh".format(len(recent), median)
    streak = misses[-DRIFT_STREAK_NIGHTS:]
    if len(streak) == DRIFT_STREAK_NIGHTS and all(abs(m) > DRIFT_STREAK_KWH for m in streak):
        if all(m > 0 for m in streak) or all(m < 0 for m in streak):
            return True, "{} nights in a row over {:.1f} kWh {}".format(DRIFT_STREAK_NIGHTS, DRIFT_STREAK_KWH, "high" if streak[0] > 0 else "low")
    return False, ""


class PredheatScorePlugin(PredBatPlugin):
    """Publish a nightly PredHeat score sensor and notify on drift. Observe-only."""

    def __init__(self, base):
        """Remember the base; nothing scored yet this process."""
        super().__init__(base)
        self._scored_date = None

    def register_hooks(self, plugin_system):
        """Score from the regular update cycle."""
        plugin_system.register_hook("on_update", self.on_update, plugin=self)

    def _history(self, entity_id):
        """Recorder history for one entity, or None on failure."""
        try:
            history = self.base.get_history_wrapper(entity_id, days=HISTORY_DAYS, required=False)
        except (ValueError, TypeError) as e:
            self.base.log("Warn: predheat_score - history for {} failed: {}".format(entity_id, e))
            return None
        return history[0] if history else None

    def on_update(self):
        """Once per morning after 08:15 local: rescore the last 8 nights, publish, alert on drift."""
        now = self.base.now_utc
        midnight = now.replace(hour=0, minute=0, second=0, microsecond=0)
        today = midnight.date().isoformat()
        if self._scored_date == today or (now - midnight) < timedelta(minutes=SCORE_AFTER_MINUTES):
            return
        histories = [self._history(e) for e in (FORECAST_ENTITY, METER_ENTITY, OUTDOOR_ENTITY)]
        if any(h is None for h in histories):
            return
        nights = []
        for back in range(HISTORY_DAYS - 2, -1, -1):
            s = score_night(*histories, midnight - timedelta(days=back))
            if s:
                nights.append(s)
        self._scored_date = today
        if not nights or nights[-1]["date"] != today:
            self.base.log("Warn: predheat_score - no score for {} (data incomplete)".format(today))
            return
        self._publish(nights, today)

    def _publish(self, nights, today):
        """Publish the sensor and send the drift notification when due."""
        last = nights[-1]
        current = [n for n in nights if n["date"] >= SETTINGS_SINCE]
        flagged, reason = drift([n["miss"] for n in current])
        window = current[-WINDOW_NIGHTS:] or [last]
        # Read back what this plugin published last time (survives a Predbat restart; HA keeps the state)
        previous = self.base.get_state_wrapper("sensor.{}_{}".format(self.base.prefix, SENSOR_SUFFIX), raw=True)
        previous = previous.get("attributes", previous) if isinstance(previous, dict) else {}
        last_alert = previous.get("last_alert")
        was_drifting = bool(previous.get("drift"))
        alert = flagged and (not was_drifting or not last_alert or (datetime.fromisoformat(today) - datetime.fromisoformat(last_alert)).days >= REMIND_DAYS)
        if alert:
            last_alert = today
            message = "PredHeat drift at Mum's: {}. Last night forecast {:.2f} vs actual {:.2f} kWh ({:+.2f}, {} {:.1f} C). Re-run tools/predheat_backtest before retuning.".format(
                reason, last["forecast"], last["actual"], last["miss"], last["band"], last["outdoor"]
            )
            self.base.call_service_wrapper(NOTIFY_SERVICE, title="PredHeat drift", message=message)
            self.base.log("predheat_score: drift alert sent - {}".format(reason))
        attributes = {
            "friendly_name": "PredHeat score (00-08 forecast minus actual)",
            "unit_of_measurement": "kWh",
            "icon": "mdi:thermometer-check",
            "date": last["date"],
            "forecast": last["forecast"],
            "actual": last["actual"],
            "outdoor": last["outdoor"],
            "band": last["band"],
            "mean_miss_7": round(sum(n["miss"] for n in window) / len(window), 2),
            "mean_abs_miss_7": round(sum(abs(n["miss"]) for n in window) / len(window), 2),
            "drift": flagged,
            "drift_reason": reason,
            "last_alert": last_alert,
            "settings_since": SETTINGS_SINCE,
            "nights_current_settings": len(current),
            "nights": nights,
        }
        self.base.dashboard_item("sensor.{}_{}".format(self.base.prefix, SENSOR_SUFFIX), last["miss"], attributes)
        self.base.log("predheat_score: {} forecast {:.2f} actual {:.2f} miss {:+.2f} ({}) drift={}".format(today, last["forecast"], last["actual"], last["miss"], last["band"], flagged))
