#!/usr/bin/env python3
# SIG CLS Fault Repeating Alert — integration-spelling harness.
#
# Sigenergy ESS 2.0 stores enum keys ("shutdown", "running") where 1.x stored
# English labels ("Shutdown", "Running"). A trigger on "Shutdown" alone would
# never fire under 2.x, and an until-condition on "Running" alone would never
# end the 15-minute critical repeat. Both must accept both spellings until the
# upgrade is done.
#
# Run: cd apps/predbat && python3 tests/test_yaml_sig_cls_fault_repeat.py
import os
import sys

import yaml

HERE = os.path.dirname(__file__)
YAML_PATH = os.path.join(HERE, "..", "ha", "sig_cls_fault_repeat_alert.yaml")
RUNNING_STATE = "sensor.sigen_plant_plant_running_state"


def _load(path=None):
    """Parse the automation YAML."""
    with open(path or YAML_PATH) as f:
        return yaml.safe_load(f)


def _as_list(value):
    """HA accepts a scalar or a list for state values; normalise to a list."""
    return value if isinstance(value, list) else [value]


def test_trigger_fires_on_both_shutdown_spellings():
    """The 4-minute Shutdown trigger must match 1.x 'Shutdown' and 2.x 'shutdown'."""
    auto = _load()
    triggers = auto.get("triggers", auto.get("trigger"))
    trig = next(t for t in triggers if t.get("entity_id") == RUNNING_STATE)
    assert sorted(_as_list(trig["to"])) == ["Shutdown", "shutdown"], trig["to"]
    assert trig["for"] == {"minutes": 4}, trig["for"]
    print("PASS  trigger: Shutdown / shutdown")


def test_repeat_ends_on_both_running_spellings():
    """The critical repeat must stop on 1.x 'Running' and 2.x 'running'."""
    auto = _load()
    actions = auto.get("actions", auto.get("action"))
    repeat = next(a["repeat"] for a in actions if "repeat" in a)
    until = next(c for c in repeat["until"] if c.get("entity_id") == RUNNING_STATE)
    assert sorted(_as_list(until["state"])) == ["Running", "running"], until["state"]
    print("PASS  until: Running / running")


def main():
    """Run every test in this harness."""
    for t in (
        test_trigger_fires_on_both_shutdown_spellings,
        test_repeat_ends_on_both_running_spellings,
    ):
        t()
    print("test_yaml_sig_cls_fault_repeat: ALL PASSED")


if __name__ == "__main__":
    try:
        main()
    except AssertionError as e:
        print(f"FAIL — {e}")
        sys.exit(1)
