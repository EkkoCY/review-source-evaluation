"""Collect Google Play reviews into data/raw/<run_id>/ (git-ignored).

    python src/pipeline/collect.py                    # full plan (~19,600 reviews)
    python src/pipeline/collect.py --smoke            # 2 apps, 1 page each
    python src/pipeline/collect.py --resume <run_id>  # skip files already complete

Raw files are write-once: later stages read them and never modify them.
User names and avatar URLs are dropped at collection time.
"""
from __future__ import annotations

import argparse
import json
import os
import platform
import sys
import time
from importlib.metadata import version
from pathlib import Path

import certifi

os.environ.setdefault("SSL_CERT_FILE", certifi.where())
HERE = Path(__file__).resolve()
sys.path[:0] = [str(HERE.parent), str(HERE.parents[1] / "probe")]

from google_play_scraper import Sort, app as app_details, reviews  # noqa: E402

from common import ROOT, now_iso  # noqa: E402
from gplay_raw import EXTRA_FIELDS, FIELDS, exhausted, install_raw_specs  # noqa: E402

RETRY_WAITS = (10, 30, 60)
META_FIELDS = ["title", "genre", "genreId", "score", "ratings", "reviews", "histogram",
               "installs", "realInstalls", "version", "updated", "released"]


def fetch_page(app_id, lang, country, per_page, token):
    """One page, with a few slow retries. Returns (batch, token, telemetry)."""
    errors, t0 = [], time.time()
    for wait in (*RETRY_WAITS, None):
        t1 = time.time()
        try:
            batch, nxt = reviews(app_id, lang=lang, country=country, sort=Sort.NEWEST,
                                 count=per_page, continuation_token=token)
            return batch, nxt, {"returned": len(batch), "latency_s": round(time.time() - t1, 3),
                                "retries": len(errors), "errors": errors}
        except Exception as e:  # recorded in the manifest, never hidden
            errors.append(f"{type(e).__name__}: {str(e)[:200]}")
            if type(e).__name__ == "NotFoundError" or wait is None:
                break
            time.sleep(wait)
    return None, token, {"returned": 0, "latency_s": round(time.time() - t0, 3),
                         "retries": len(errors) - 1, "errors": errors}


def collect_app(out: Path, app_id: str, *, lang, country, pages, per_page, delay_s) -> dict:
    """Stream pages to <out>.part and rename when finished."""
    out.parent.mkdir(parents=True, exist_ok=True)
    part = out.with_suffix(".part")
    token, telemetry, n, stop = None, [], 0, "reached_plan_limit"
    with part.open("w", encoding="utf-8") as fh:
        for page in range(1, pages + 1):
            batch, token, meta = fetch_page(app_id, lang, country, per_page, token)
            telemetry.append({"page": page, **meta})
            if batch is None:
                stop = "error"
                break
            fetched = now_iso()
            for pos, r in enumerate(batch):
                rec = {k: r.get(k) for k in FIELDS + EXTRA_FIELDS}
                rec.update(app_id=app_id, query_lang=lang, query_country=country,
                           page=page, position=pos, fetched_at_utc=fetched)
                fh.write(json.dumps(rec, ensure_ascii=False, default=str) + "\n")
            fh.flush()
            n += len(batch)
            time.sleep(delay_s)
            if not batch:
                stop = "empty_page"
                break
            if exhausted(token):
                stop = "history_exhausted"
                break
    part.replace(out)
    return {"file": str(out.name), "app_id": app_id, "lang": lang, "records": n,
            "requested_pages": pages, "stop_reason": stop, "pages": telemetry}


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--plan", default=str(ROOT / "config" / "collection_plan.json"))
    ap.add_argument("--raw-dir", default=str(ROOT / "data" / "raw"))
    ap.add_argument("--smoke", action="store_true")
    ap.add_argument("--resume")
    a = ap.parse_args()
    plan = json.loads(Path(a.plan).read_text(encoding="utf-8"))
    if a.smoke:
        plan["apps"] = [dict(x, pages=1) for x in plan["apps"][:2]]
        plan["language_probe"].update(app_ids=plan["language_probe"]["app_ids"][:1], langs=["es"])

    run_id = a.resume or now_iso().replace(":", "").replace("-", "").replace("+0000", "Z")
    run = Path(a.raw_dir) / run_id
    run.mkdir(parents=True, exist_ok=True)
    mpath = run / "manifest.json"
    if a.resume and mpath.exists():
        man = json.loads(mpath.read_text(encoding="utf-8"))
        plan = man["plan"]  # a resumed run keeps its original plan
    else:
        man = {"run_id": run_id, "started_utc": now_iso(), "plan": plan,
               "environment": {"python": sys.version.split()[0], "os": platform.platform(),
                               "google_play_scraper": version("google-play-scraper"),
                               "local_utc_offset_s": time.localtime().tm_gmtoff},
               "main": {}, "language_probe": {}, "recheck": {}, "app_metadata": {}}

    def save():
        man["updated_utc"] = now_iso()
        mpath.write_text(json.dumps(man, indent=2, ensure_ascii=False, default=str), encoding="utf-8")

    install_raw_specs()
    common = dict(country=plan["country"], per_page=plan["per_page"], delay_s=plan["delay_s"])

    def job(section, key, path, app_id, **kw):
        done = man[section].get(key)
        if done and done["stop_reason"] != "error" and path.exists():
            return
        res = collect_app(path, app_id, **common, **kw)
        man[section][key] = res
        save()
        print(f"[{section}] {key}: {res['records']} reviews, {len(res['pages'])} pages, {res['stop_reason']}", flush=True)

    for x in plan["apps"]:
        aid = x["app_id"]
        if "error" in man["app_metadata"].get(aid, {"error": 1}):
            try:
                d = app_details(aid, lang=plan["lang"], country=plan["country"])
                man["app_metadata"][aid] = {k: d.get(k) for k in META_FIELDS} | {"fetched_at_utc": now_iso()}
            except Exception as e:
                man["app_metadata"][aid] = {"error": f"{type(e).__name__}: {str(e)[:200]}"}
            time.sleep(plan["delay_s"])
        job("main", aid, run / "main" / f"{aid}.jsonl", aid, lang=plan["lang"], pages=x["pages"])

    lp = plan["language_probe"]
    for aid in lp["app_ids"]:
        for lang in lp["langs"]:
            job("language_probe", f"{aid}|{lang}", run / "language_probe" / f"{aid}__{lang}.jsonl",
                aid, lang=lang, pages=lp["pages"])

    # Re-read page 1 of every app: does the newest page reconnect with what we already hold?
    for x in plan["apps"]:
        aid = x["app_id"]
        job("recheck", aid, run / "recheck" / f"{aid}.jsonl", aid, lang=plan["lang"], pages=1)

    man["finished_utc"] = now_iso()
    save()
    total = sum(v["records"] for v in man["main"].values())
    bad = [k for s in ("main", "language_probe", "recheck") for k, v in man[s].items() if v["stop_reason"] == "error"]
    print(f"\nrun_id={run_id}  main reviews={total}")
    if bad:
        print("Stopped by errors:", ", ".join(bad), f"\nRetry just those: python src/pipeline/collect.py --resume {run_id}")
    return 1 if bad else 0


if __name__ == "__main__":
    raise SystemExit(main())
