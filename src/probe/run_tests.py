"""Run the small-scale retrieval tests defined in config/test_plan.json.

Usage (from repo root):
    python src/probe/run_tests.py --platform steam
    python src/probe/run_tests.py --platform gplay
    python src/probe/run_tests.py --platform all --pages 3     # quicker smoke test
"""
from __future__ import annotations

import argparse
import json
import platform as _platform
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from common import ROOT, now_iso, save_raw, save_summary  # noqa: E402


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--platform", choices=["steam", "gplay", "all"], default="all")
    ap.add_argument("--pages", type=int, default=None, help="override pages per app")
    ap.add_argument("--plan", default=str(ROOT / "config" / "test_plan.json"))
    args = ap.parse_args()

    plan = json.loads(Path(args.plan).read_text())
    stamp = now_iso().replace(":", "").replace("-", "")
    env = {"run_at_utc": now_iso(), "python": sys.version.split()[0], "os": _platform.platform()}
    failures = 0

    if args.platform in ("steam", "all"):
        import steam_probe
        for app in plan["steam"]["apps"]:
            pages = args.pages or plan["steam"]["pages_per_app"]
            print(f"[steam] {app['name']} ({app['appid']}) pages={pages}")
            summary, recs = steam_probe.evaluate(app["appid"], max_pages=pages,
                                                 delay_s=plan["steam"]["delay_s"])
            summary.update({"label": app["name"], "category": app["category"], "environment": env})
            save_raw(f"steam_{app['appid']}_{stamp}", recs)
            save_summary(f"steam_{app['appid']}_{stamp}", summary)
            q = summary["quality"]
            print(f"   records={q['records']} dup={q['duplicate_ids_within_run']} "
                  f"stop={summary['run_a']['stop_reason']} repeat_overlap={summary['repeatability']['overlap_pct_of_smaller']}%")
            failures += q["records"] == 0

    if args.platform in ("gplay", "all"):
        import gplay_probe
        for app in plan["google_play"]["apps"]:
            pages = args.pages or plan["google_play"]["pages_per_app"]
            print(f"[gplay] {app['name']} ({app['app_id']}) pages={pages}")
            summary, recs = gplay_probe.evaluate(app["app_id"], max_pages=pages,
                                                 delay_s=plan["google_play"]["delay_s"])
            summary.update({"label": app["name"], "category": app["category"], "environment": env})
            save_raw(f"gplay_{app['app_id']}_{stamp}", recs)
            save_summary(f"gplay_{app['app_id']}_{stamp}", summary)
            q = summary["quality"]
            print(f"   records={q['records']} dup={q['duplicate_ids_within_run']} "
                  f"stop={summary['run_a']['stop_reason']} repeat_overlap={summary['repeatability']['overlap_pct_of_smaller']}%")
            failures += q["records"] == 0

    print("Done. Summaries in results/, raw records in data/ (git-ignored).")
    return 1 if failures else 0


if __name__ == "__main__":
    raise SystemExit(main())
