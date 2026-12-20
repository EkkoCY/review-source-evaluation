"""Steam retrieval probe using IUserReviewsService/GetAppReviews/v1.

Docs: https://partner.steamgames.com/doc/webapi/IUserReviewsService
No API key is used. Rate-limit responses (HTTP 429) are counted, not hidden.
"""
from __future__ import annotations

import json
import time
import urllib.error
import urllib.parse
import urllib.request

from common import analyze, repeatability

ENDPOINT = "https://api.steampowered.com/IUserReviewsService/GetAppReviews/v1/"
FILTER_RECENT = 1  # EUserReviewsAppReviewsFilter: Helpful=0, Recent=1, Updated=2, Funny=3
UA = "review-source-evaluation/0.1 (research; contact via repo)"

FIELDS = ["recommendationid", "review", "timestamp_created", "timestamp_updated", "voted_up",
          "votes_up", "votes_funny", "weighted_vote_score", "comment_count", "language",
          "steam_purchase", "received_for_free", "written_during_early_access"]
AUTHOR_FIELDS = ["num_reviews", "playtime_forever", "playtime_at_review", "last_played"]


def _get(appid: int, cursor: str, per_page: int, language: str) -> tuple[dict | None, dict]:
    payload = {"appid": appid, "filter": FILTER_RECENT, "cursor": cursor, "num_per_page": per_page,
               "languages": [language], "review_type": 0, "purchase_type": 1}
    url = ENDPOINT + "?" + urllib.parse.urlencode({"input_json": json.dumps(payload)})
    t0 = time.time()
    meta = {"status": None, "latency_s": None, "error": None}
    try:
        with urllib.request.urlopen(urllib.request.Request(url, headers={"User-Agent": UA}), timeout=30) as r:
            meta["status"] = r.status
            body = json.loads(r.read().decode("utf-8"))
    except urllib.error.HTTPError as e:
        meta["status"], meta["error"] = e.code, str(e)
        body = None
    except Exception as e:  # network, JSON, timeout
        meta["error"] = f"{type(e).__name__}: {e}"
        body = None
    meta["latency_s"] = round(time.time() - t0, 3)
    return body, meta


def collect(appid: int, *, max_pages: int, per_page: int = 100, language: str = "english",
            delay_s: float = 1.0) -> dict:
    """Page through reviews with the cursor. Returns raw records plus page-level telemetry."""
    cursor, pages, records, seen_cursors = "*", [], [], set()
    stop_reason = "max_pages"
    for page_no in range(1, max_pages + 1):
        body, meta = _get(appid, cursor, per_page, language)
        meta["page"] = page_no
        if body is None:
            pages.append(meta)
            stop_reason = f"error_status_{meta['status']}" if meta["status"] else "network_error"
            break
        # The Web API wraps service responses in a top-level "response" object.
        body = body.get("response", body)
        batch = body.get("reviews") or []
        meta["returned"] = len(batch)
        pages.append(meta)
        for r in batch:
            a = r.get("author") or {}
            flat = {k: r.get(k) for k in FIELDS}
            flat.update({f"author_{k}": a.get(k) for k in AUTHOR_FIELDS})
            records.append(flat)
        nxt = body.get("cursor")
        if not batch:
            stop_reason = "empty_page"
            break
        if not nxt or nxt in seen_cursors:
            stop_reason = "cursor_missing_or_repeated"
            break
        seen_cursors.add(nxt)
        cursor = nxt
        time.sleep(delay_s)
    return {"records": records, "pages": pages, "stop_reason": stop_reason}


def evaluate(appid: int, *, max_pages: int, language: str = "english", delay_s: float = 1.0) -> tuple[dict, list[dict]]:
    run_a = collect(appid, max_pages=max_pages, language=language, delay_s=delay_s)
    time.sleep(delay_s)
    run_b = collect(appid, max_pages=max_pages, language=language, delay_s=delay_s)
    recs = run_a["records"]
    summary = {
        "platform": "steam",
        "endpoint": "IUserReviewsService/GetAppReviews/v1",
        "appid": appid,
        "language": language,
        "requested_pages": max_pages,
        "run_a": {"stop_reason": run_a["stop_reason"], "pages": run_a["pages"]},
        "run_b": {"stop_reason": run_b["stop_reason"]},
        "quality": analyze(recs, id_key="recommendationid", ts_key="timestamp_created", text_key="review",
                           rating_key="voted_up", field_list=FIELDS + [f"author_{k}" for k in AUTHOR_FIELDS]),
        "repeatability": repeatability([r["recommendationid"] for r in recs],
                                       [r["recommendationid"] for r in run_b["records"]]),
        "rate_limit_429_count": sum(1 for p in run_a["pages"] if p.get("status") == 429),
    }
    return summary, recs
