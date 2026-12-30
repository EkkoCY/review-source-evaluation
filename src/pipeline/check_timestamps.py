"""Does timestamp conversion give the same answer on machines in different timezones?

Converts fixed Unix times through the real library spec in child processes with
different TZ values. No network needed. Writes results/timestamp_check.json.
"""
from __future__ import annotations

import json
import os
import subprocess
import sys
from datetime import datetime, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
ZONES = ["UTC", "America/New_York", "Asia/Shanghai"]
# Ordinary winter time; ordinary summer time; both passes of 01:30 when US clocks went back on 2026-11-01.
CASES = {"winter": 1797760800, "summer": 1782900000, "dst_first_0130": 1793511000, "dst_second_0130": 1793514600}

CHILD = """
import json, sys, time
from datetime import datetime, timezone
time.tzset()
from google_play_scraper.constants.element import ElementSpecs
spec = ElementSpecs.Review["at"]
out = {}
for name, e in json.loads(sys.argv[1]).items():
    dt = spec.extract_content([None]*5 + [[e]])
    out[name] = {"library_value": str(dt), "tzinfo": str(dt.tzinfo),
                 "same_process_epoch": dt.timestamp(),
                 "epoch_after_saving_as_text": datetime.fromisoformat(str(dt)).timestamp(),
                 "text_read_as_utc": datetime.fromisoformat(str(dt)).replace(tzinfo=timezone.utc).timestamp(),
                 "raw_epoch_to_utc": datetime.fromtimestamp(e, timezone.utc).isoformat()}
print(json.dumps(out))
"""


def run() -> dict:
    res = {}
    for tz in ZONES:
        p = subprocess.run([sys.executable, "-c", CHILD, json.dumps(CASES)], check=True,
                           capture_output=True, text=True, env={**os.environ, "TZ": tz})
        res[tz] = json.loads(p.stdout)
    rows = [(tz, c, res[tz][c], CASES[c]) for tz in ZONES for c in CASES]
    return {
        "zones": res,
        "checks": {
            "library_datetime_is_naive": all(r["tzinfo"] == "None" for _, _, r, _ in rows),
            "library_text_identical_across_zones": all(len({res[z][c]["library_value"] for z in ZONES}) == 1 for c in CASES),
            "in_process_timestamp_call_correct": all(r["same_process_epoch"] == e for _, _, r, e in rows),
            "saved_text_reparsed_same_zone_wrong": [f"{z}/{c}" for z, c, r, e in rows if r["epoch_after_saving_as_text"] != e],
            "saved_text_read_as_utc_wrong_hours": {f"{z}/{c}": (r["text_read_as_utc"] - e) / 3600 for z, c, r, e in rows if r["text_read_as_utc"] != e},
            "raw_epoch_to_utc_identical_across_zones": all(len({res[z][c]["raw_epoch_to_utc"] for z in ZONES}) == 1 for c in CASES),
        },
    }


if __name__ == "__main__":
    out = run()
    (ROOT / "results").mkdir(exist_ok=True)
    (ROOT / "results" / "timestamp_check.json").write_text(json.dumps(out, indent=2))
    print(json.dumps(out["checks"], indent=2))
