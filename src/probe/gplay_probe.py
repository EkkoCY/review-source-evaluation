"""Google Play retrieval probe using the open-source `google-play-scraper` library.

Library: https://github.com/JoMingyu/google-play-scraper
This is an UNOFFICIAL route that parses public Google Play responses. Terms of
service should be reviewed before any production use; this probe is a small,
rate-limited feasibility test only.
"""
from __future__ import annotations

import time

from google_play_scraper import Sort, reviews

from common import analyze, repeatability

FIELDS = ["reviewId", "content", "score", "thumbsUpCount", "reviewCreatedVersion", "appVersion",
          "at", "replyContent", "repliedAt"]


def _to_epoch(dt) -> float | None:
    try:
        return dt.timestamp()  # naive datetimes are interpreted as local time
    except Exception:
        return None


def collect(app_id: str, *, max_pages: int, per_page: int = 200, lang: str = "en",
            country: str = "us", delay_s: float = 1.5) -> dict:
    token, pages, records = None, [], []
    stop_reason = "max_pages"
    for page_no in range(1, max_pages + 1):
        t0 = time.time()
        meta = {"page": page_no, "error": None}
        try:
            batch, token = reviews(app_id, lang=lang, country=country, sort=Sort.NEWEST,
                                   count=per_page, continuation_token=token)
        except Exception as e:
            meta["error"] = f"{type(e).__name__}: {e}"
            meta["latency_s"] = round(time.time() - t0, 3)
            pages.append(meta)
            stop_reason = "error"
            break
        meta["latency_s"] = round(time.time() - t0, 3)
        meta["returned"] = len(batch)
        pages.append(meta)
        for r in batch:
            rec = {k: r.get(k) for k in FIELDS}
            rec["at_epoch"] = _to_epoch(r.get("at"))
            records.append(rec)
        if not batch:
            stop_reason = "empty_page"
            break
        if token is None:
            stop_reason = "no_continuation_token"
            break
        time.sleep(delay_s)
    return {"records": records, "pages": pages, "stop_reason": stop_reason}


def evaluate(app_id: str, *, max_pages: int, lang: str = "en", country: str = "us",
             delay_s: float = 1.5) -> tuple[dict, list[dict]]:
    run_a = collect(app_id, max_pages=max_pages, lang=lang, country=country, delay_s=delay_s)
    time.sleep(delay_s)
    run_b = collect(app_id, max_pages=max_pages, lang=lang, country=country, delay_s=delay_s)
    recs = run_a["records"]
    summary = {
        "platform": "google_play",
        "library": "google-play-scraper",
        "app_id": app_id,
        "lang": lang, "country": country,
        "requested_pages": max_pages,
        "run_a": {"stop_reason": run_a["stop_reason"], "pages": run_a["pages"]},
        "run_b": {"stop_reason": run_b["stop_reason"]},
        "quality": analyze(recs, id_key="reviewId", ts_key="at_epoch", text_key="content",
                           rating_key="score", field_list=FIELDS),
        "repeatability": repeatability([r["reviewId"] for r in recs],
                                       [r["reviewId"] for r in run_b["records"]]),
    }
    return summary, recs
