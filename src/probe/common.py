"""Shared metric helpers for the retrieval tests.

Everything written to results/ is aggregate-only: no review text, no user
names, no author identifiers. Raw records go to data/ (git-ignored).
"""
from __future__ import annotations

import json
import statistics
import time
from collections import Counter
from datetime import datetime, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
DATA_DIR = ROOT / "data"
RESULTS_DIR = ROOT / "results"


def now_iso() -> str:
    return datetime.now(timezone.utc).isoformat(timespec="seconds")


def pct(part: int, whole: int) -> float:
    return round(100.0 * part / whole, 2) if whole else 0.0


def percentiles(values: list[float]) -> dict:
    if not values:
        return {}
    s = sorted(values)

    def q(p: float) -> float:
        return s[min(len(s) - 1, int(p * (len(s) - 1)))]

    return {"min": s[0], "p25": q(0.25), "median": q(0.5), "p75": q(0.75),
            "p95": q(0.95), "max": s[-1], "mean": round(statistics.fmean(s), 1)}


def fill_rates(records: list[dict], fields: list[str]) -> dict:
    """Share of records where each field is present and non-empty."""
    out = {}
    for f in fields:
        filled = sum(1 for r in records if r.get(f) not in (None, "", [], {}))
        out[f] = pct(filled, len(records))
    return out


def analyze(records: list[dict], *, id_key: str, ts_key: str, text_key: str,
            rating_key: str, field_list: list[str], newest_first: bool = True) -> dict:
    """Quality metrics for one retrieval run. `ts_key` must hold epoch seconds."""
    n = len(records)
    ids = [r.get(id_key) for r in records]
    non_null_ids = [i for i in ids if i not in (None, "")]
    unique_ids = set(non_null_ids)
    ts = [r.get(ts_key) for r in records]
    valid_ts = [t for t in ts if isinstance(t, (int, float)) and 946684800 < t < time.time() + 86400]

    ordered = None
    if newest_first and len(valid_ts) > 1:
        ordered = all(a >= b for a, b in zip(valid_ts, valid_ts[1:]))

    texts = [(r.get(text_key) or "") for r in records]
    lengths = [len(t) for t in texts]
    ratings = Counter(r.get(rating_key) for r in records)

    return {
        "records": n,
        "id_present_pct": pct(len(non_null_ids), n),
        "unique_ids": len(unique_ids),
        "duplicate_ids_within_run": len(non_null_ids) - len(unique_ids),
        "timestamp_valid_pct": pct(len(valid_ts), n),
        "timestamp_order_consistent_with_sort": ordered,
        "oldest_ts": datetime.fromtimestamp(min(valid_ts), timezone.utc).isoformat() if valid_ts else None,
        "newest_ts": datetime.fromtimestamp(max(valid_ts), timezone.utc).isoformat() if valid_ts else None,
        "empty_text_pct": pct(sum(1 for t in texts if not t.strip()), n),
        "short_text_lt_20_chars_pct": pct(sum(1 for t in texts if 0 < len(t.strip()) < 20), n),
        "text_length_chars": percentiles(lengths),
        "rating_distribution": {str(k): v for k, v in sorted(ratings.items(), key=lambda kv: str(kv[0]))},
        "field_fill_pct": fill_rates(records, field_list),
    }


def repeatability(run_a_ids: list, run_b_ids: list) -> dict:
    """Compare two back-to-back runs over the same query."""
    a, b = set(run_a_ids), set(run_b_ids)
    inter = a & b
    return {
        "run_a_count": len(a), "run_b_count": len(b),
        "overlap": len(inter),
        "overlap_pct_of_smaller": pct(len(inter), min(len(a), len(b)) or 1),
        "only_in_a": len(a - b), "only_in_b": len(b - a),
    }


def save_raw(name: str, records: list[dict]) -> Path:
    DATA_DIR.mkdir(exist_ok=True)
    p = DATA_DIR / f"{name}.jsonl"
    with p.open("w", encoding="utf-8") as fh:
        for r in records:
            fh.write(json.dumps(r, ensure_ascii=False, default=str) + "\n")
    return p


def save_summary(name: str, summary: dict) -> Path:
    RESULTS_DIR.mkdir(exist_ok=True)
    p = RESULTS_DIR / f"{name}.json"
    p.write_text(json.dumps(summary, indent=2, ensure_ascii=False, default=str), encoding="utf-8")
    return p
