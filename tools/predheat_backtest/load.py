"""Load hourly HA statistics into per-hour arrays keyed by UTC hour timestamp."""
import csv
from collections import defaultdict

IDS = {176: "out", 177: "hall", 229: "ret", 239: "heat_kwh", 240: "elec_kwh", 269: "vol"}


def load(path):
    data = defaultdict(dict)
    with open(path) as f:
        for row in csv.DictReader(f):
            key = IDS[int(row["metadata_id"])]
            ts = int(float(row["start_ts"]))
            if key in ("heat_kwh", "elec_kwh"):
                if row["sum"] != "":
                    data[key][ts] = float(row["sum"])  # cumulative at END of hour starting ts
            elif row["mean"] != "":
                data[key][ts] = float(row["mean"])
    return data
