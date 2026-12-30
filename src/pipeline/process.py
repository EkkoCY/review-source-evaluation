"""Build data/processed/<run_id>/reviews.csv from raw files. Raw files are read-only here.

Nothing is dropped for being short or non-English; those become flag columns.
The only rows removed are repeat copies of the same reviewId (latest fetch kept).
"""
from __future__ import annotations

import argparse
import json
import re
import unicodedata
from pathlib import Path

import pandas as pd
from langdetect import DetectorFactory, detect_langs
from langdetect.lang_detect_exception import LangDetectException

ROOT = Path(__file__).resolve().parents[2]
DetectorFactory.seed = 0
SHORT_CHARS = 20
CAP = 500
MIN_LETTERS_FOR_LANG = 20
MIN_LANG_CONF = 0.90
_CTRL = re.compile(r"[\x00-\x08\x0b\x0c\x0e-\x1f\x7f\u200b\ufeff]")


def latest_run(raw_dir: Path) -> Path:
    runs = sorted(p.parent for p in raw_dir.glob("*/manifest.json"))
    if not runs:
        raise SystemExit(f"No collection run found in {raw_dir}. Run src/pipeline/collect.py first.")
    return runs[-1]


def load_raw(folder: Path) -> pd.DataFrame:
    rows = []
    for f in sorted(folder.glob("*.jsonl")):
        with f.open(encoding="utf-8") as fh:
            rows += [json.loads(line) for line in fh if line.strip()]
    return pd.DataFrame(rows)


def clean_text(s) -> str:
    """Unicode NFC, drop control/zero-width-space/BOM characters, collapse whitespace.
    Case, emoji, punctuation and emoji joiners are kept."""
    if not isinstance(s, str):
        return ""
    return re.sub(r"\s+", " ", _CTRL.sub("", unicodedata.normalize("NFC", s))).strip()


def letters(s: str) -> int:
    return sum(ch.isalpha() for ch in s)


def detect(s: str) -> tuple[str, float | None]:
    n = letters(s)
    if n == 0:
        return "no_letters", None
    if n < MIN_LETTERS_FOR_LANG:
        return "too_short", None
    try:
        best = detect_langs(s)[0]
    except LangDetectException:
        return "uncertain", None
    return (best.lang if best.prob >= MIN_LANG_CONF else "uncertain"), round(best.prob, 3)


def to_utc(epoch: pd.Series) -> pd.Series:
    return pd.to_datetime(pd.to_numeric(epoch, errors="coerce"), unit="s", utc=True)


def enrich(raw: pd.DataFrame, category: dict) -> pd.DataFrame:
    d = pd.DataFrame({
        "review_id": raw["reviewId"], "app_id": raw["app_id"],
        "category": raw["app_id"].map(category), "query_lang": raw["query_lang"],
        "score": pd.to_numeric(raw["score"], errors="coerce").astype("Int64"),
        "text_original": raw["content"], "text_clean": raw["content"].map(clean_text),
        "thumbs_up": pd.to_numeric(raw["thumbsUpCount"], errors="coerce").astype("Int64"),
        "app_version": raw["reviewCreatedVersion"].where(raw["reviewCreatedVersion"].notna(), None),
        "last_modified_utc": to_utc(raw["at_epoch_raw"]),
        "reply_text": raw["replyContent"], "replied_at_utc": to_utc(raw["replied_epoch_raw"]),
        "page": raw["page"], "position": raw["position"], "fetched_at_utc": raw["fetched_at_utc"],
    })
    orig = d["text_original"].fillna("").astype(str)
    d["char_len"] = orig.str.len()
    d["word_count"] = d["text_clean"].str.count(r"\w+")
    d["is_empty"] = d["text_clean"].eq("")
    d["is_short"] = d["text_clean"].str.len().lt(SHORT_CHARS) & ~d["is_empty"]
    d["at_length_cap"] = d["char_len"].ge(CAP - 1)
    d["has_reply"] = d["reply_text"].fillna("").astype(str).str.strip().ne("")
    lang = [detect(t) for t in d["text_clean"]]
    d["detected_lang"] = [x[0] for x in lang]
    d["lang_confidence"] = [x[1] for x in lang]
    return d


def dedupe(d: pd.DataFrame) -> pd.DataFrame:
    has_id = d["review_id"].notna() & d["review_id"].ne("")
    keep = d[has_id].sort_values("fetched_at_utc", kind="stable").drop_duplicates("review_id", keep="last")
    d = pd.concat([keep, d[~has_id]]).sort_values(["app_id", "page", "position"]).reset_index(drop=True)
    norm = d["text_clean"].str.casefold()
    d["repeated_text_in_app"] = d.assign(_n=norm).duplicated(["app_id", "_n"], keep=False) & ~d["is_empty"]
    return d


def build(run: Path, out_root: Path) -> tuple[pd.DataFrame, pd.DataFrame, pd.DataFrame]:
    """Returns (raw main rows, processed main rows, processed language-probe rows)."""
    man = json.loads((run / "manifest.json").read_text(encoding="utf-8"))
    cat = {a["app_id"]: a["category"] for a in man["plan"]["apps"]}
    raw = load_raw(run / "main")
    if raw.empty:
        raise SystemExit("The main sample is empty; check manifest.json for errors.")
    main = dedupe(enrich(raw, cat))
    pr = load_raw(run / "language_probe")
    probe = enrich(pr, cat) if len(pr) else pd.DataFrame()
    out = out_root / run.name
    out.mkdir(parents=True, exist_ok=True)
    main.to_csv(out / "reviews.csv", index=False)
    if len(probe):
        probe.to_csv(out / "language_probe.csv", index=False)
    return raw, main, probe


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("--run", help="run_id; default is the latest")
    a = ap.parse_args()
    base = ROOT / "data" / "raw"
    r = base / a.run if a.run else latest_run(base)
    raw, main, _ = build(r, ROOT / "data" / "processed")
    print(f"{r.name}: raw rows={len(raw)}, processed rows={len(main)}")
