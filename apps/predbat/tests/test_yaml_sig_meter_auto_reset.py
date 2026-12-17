#!/usr/bin/env python3
# SIG Meter Auto Reset — household-message harness.
#
# Since 2026-11-22 this automation, not sig_inverter_fault_alert, owns a dead grid
# meter and is the only thing that tells the household. The household rules that
# used to be tested on the fault alert's own branch (2026-08-10) moved here with it:
#   - only someone on site can fix a meter that will not reset, so they must be told
#     when they have to act (Shelly unreachable, or dead again within the hour);
#   - never on the critical channel: it can fire at 03:00 and nothing is at risk;
#   - name the thing she operates and where it is: the SWITCH IN the tack room.
#     An earlier message sent her to the meter's consumer unit above the tack room
#     roof - the wrong thing in the wrong place.
#
# Run: cd apps/predbat && python3 tests/test_yaml_sig_meter_auto_reset.py
import os
import sys

import yaml

HERE = os.path.dirname(__file__)
YAML_PATH = os.path.join(HERE, "..", "ha", "sig_meter_auto_reset.yaml")
HOUSEHOLD_SERVICES = ("notify.mobile_app_iphone", "notify.mobile_app_shona_s_ipad")
SHELLY = "switch.shed_sig_grid_meter"


def _load():
    """Parse the automation YAML."""
    with open(YAML_PATH) as f:
        return yaml.safe_load(f)


def _branch(auto, alias):
    """The top-level action step with this alias."""
    return next(s for s in auto["actions"] if s.get("alias") == alias)


def _walk(steps):
    """Every action step, descending into if/then/else."""
    for s in steps:
        yield s
        for key in ("then", "else"):
            if isinstance(s.get(key), list):
                yield from _walk(s[key])


def _household_notifies(steps):
    """Household notify steps among these steps."""
    return [s for s in _walk(steps) if s.get("action") in HOUSEHOLD_SERVICES]


def test_household_told_when_they_must_act():
    """Shelly unreachable, or dead again within the hour: the household is asked to
    cycle the switch by hand, on both devices, and the branch then stops."""
    auto = _load()
    for alias in ("Shelly unreachable - ask household to cycle the FCU", "Rate limit - already auto-reset within the hour"):
        then = _branch(auto, alias)["then"]
        targets = sorted(s["action"] for s in _household_notifies(then))
        assert targets == sorted(HOUSEHOLD_SERVICES), f"{alias}: household targets {targets}"
        assert "stop" in then[-1], f"{alias}: must stop after asking, got {then[-1]}"
    unreachable = _branch(auto, "Shelly unreachable - ask household to cycle the FCU")["if"][0]
    assert unreachable["entity_id"] == SHELLY and sorted(unreachable["state"]) == ["unavailable", "unknown"], unreachable
    print("PASS  household: asked to act when the Shelly cannot fix it")


def test_household_never_critical():
    """Critical overrides silent mode and Do Not Disturb; a meter that cannot count is
    not an emergency and this can fire at 03:00."""
    for step in _household_notifies(_load()["actions"]):
        crit = str(step["data"]["data"]["push"]["sound"]["critical"])
        assert crit == "0", f"household alert must not be critical, got {crit}: {step['data']['title']}"
    print("PASS  household: never critical")


def test_household_messages_name_the_tack_room_switch():
    """Every ask-to-act message names the switch and where it is, and never the roof
    or the consumer unit. No jargon she cannot act on."""
    auto = _load()
    asks = [s for s in _household_notifies(auto["actions"]) if "What to do" in s["data"]["message"]]
    assert len(asks) == 4, f"expected 4 ask-to-act messages (2 branches x 2 devices), got {len(asks)}"
    for step in asks:
        msg = step["data"]["message"]
        low = msg.lower()
        assert "switch" in low and "tack room" in low, f"must name the switch and its place: {msg}"
        assert "roof" not in low and "consumer unit" not in low, f"wrong thing / wrong place: {msg}"
        for jargon in ("Sub1G", "CT", "FCU", "Shelly", "Modbus", "kW"):
            assert jargon not in msg, f"household message must not contain {jargon!r}: {msg}"
        assert "Andrew" in msg, f"must say Andrew already knows: {msg}"
    print("PASS  household: names the tack-room switch, plain language")


def main():
    """Run every test in this harness."""
    for t in (
        test_household_told_when_they_must_act,
        test_household_never_critical,
        test_household_messages_name_the_tack_room_switch,
    ):
        t()
    print("test_yaml_sig_meter_auto_reset: ALL PASSED")


if __name__ == "__main__":
    try:
        main()
    except AssertionError as e:
        print(f"FAIL — {e}")
        sys.exit(1)
