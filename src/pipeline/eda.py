"""EDA over one collection run.

Writes aggregate-only outputs (no review text, names or review IDs):
  results/eda_<run_id>.json, results/figures/*.png, docs/eda-tables.md
"""
from __future__ import annotations

import argparse
import json
import re
import sys
from pathlib import Path

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402
import matplotlib.ticker  # noqa: E402
import pandas as pd  # noqa: E402

sys.path.insert(0, str(Path(__file__).resolve().parent))
from process import CAP, ROOT, build, latest_run, load_raw  # noqa: E402

BLUE, INK, MUTED, GRID = "#257de0", "#191919", "#666666", "#e7e7e7"
# 1 star -> 5 star: orange arm, neutral midpoint, blue arm
STARS = {1: "#c9500f", 2: "#f5a981", 3: "#c2c2c2", 4: "#84b9f3", 5: "#1b64be"}
TOPICS = {  # English keywords: a coverage indicator, not a classifier
    "bugs and crashes": r"\b(?:bug|crash|glitch|freez|froze|error|broken|not work|doesn'?t work|won'?t (?:open|load|work))",
    "login and account": r"\b(?:log ?in|sign ?in|password|account|verif|locked out)",
    "price and payment": r"\b(?:price|expensive|charg|refund|payment|subscri|fee|cost)",
    "ads": r"\b(?:ads?|advert\w*)\b",
    "customer support": r"\b(?:customer service|support|agent|representative|no response)",
    "updates and features": r"\b(?:update|feature|version|option|setting)",
    "ease of use": r"\b(?:easy|simple|intuitive|confus|complicat|user.?friendly|interface)",
}
STALE_HOURS = 72  # newest review older than this at fetch time: result set treated as stale
NEG = r"\b(?:worst|terrible|horrible|awful|useless|scam|garbage|trash|hate)\b"
POS = r"\b(?:excellent|amazing|awesome|love|perfect|fantastic|best)\b"


def pct(x) -> float | None:
    v = float(x)
    return None if v != v else round(100 * v, 2)


def dist(s: pd.Series, top: int | None = None) -> dict:
    v = s.value_counts(normalize=True)
    return {str(k): pct(x) for k, x in (v.head(top) if top else v).items()}


def filled(s: pd.Series) -> pd.Series:
    return s.notna() & s.astype(str).str.strip().ne("")


def lengths(s: pd.Series) -> dict:
    q = s.quantile([.25, .5, .75, .95])
    return {"p25": q[.25], "median": q[.5], "p75": q[.75], "p95": round(q[.95], 1),
            "max": int(s.max()), "mean": round(float(s.mean()), 1)}


def analyse(run: Path, processed_root: Path) -> tuple[dict, pd.DataFrame]:
    man = json.loads((run / "manifest.json").read_text(encoding="utf-8"))
    names = {a["app_id"]: a["name"] for a in man["plan"]["apps"]}
    raw, d, probe = build(run, processed_root)
    d["app"] = d["app_id"].map(names)
    n_bal = man["plan"]["balanced_n_per_app"]
    # Newest N per app, so apps collected more deeply do not dominate pooled figures
    bal = d.sort_values(["app_id", "last_modified_utc"], ascending=[True, False]).groupby("app_id").head(n_bal)
    R: dict = {"run_id": man["run_id"], "started_utc": man["started_utc"], "finished_utc": man.get("finished_utc"),
               "environment": man["environment"], "balanced_n_per_app": n_bal,
               "rows_raw": len(raw), "rows_processed": len(d), "rows_balanced": len(bal),
               "apps": int(d.app_id.nunique()), "categories": int(d.category.nunique())}

    # --- Collection stability
    pages = pd.DataFrame([{"app_id": k, **p} for k, v in man["main"].items() for p in v["pages"]])
    pages["errors_n"] = pages["errors"].map(len)
    ok = pages[pages.returned > 0]
    band = pd.cut(ok.page, [0, 3, 5, 100], labels=["pages 1-3", "pages 4-5", "pages 6+"])
    raw_ord = raw.sort_values(["app_id", "page", "position"])
    step = raw_ord.groupby("app_id")["at_epoch_raw"].diff()
    R["collection"] = {
        "pages_requested": sum(v["requested_pages"] for v in man["main"].values()),
        "pages_with_reviews": len(ok), "max_page_reached": int(ok.page.max()),
        "stop_reasons": pd.Series([v["stop_reason"] for v in man["main"].values()]).value_counts().to_dict(),
        "pages_needing_retry": int((pages.retries > 0).sum()), "errors_seen": int(pages.errors_n.sum()),
        "pages_below_requested_size": int((ok.returned < man["plan"]["per_page"]).sum()),
        "latency_median_s": {str(k): round(float(v), 3) for k, v in ok.groupby(band, observed=True).latency_s.median().items()},
        "out_of_order_steps": int((step > 0).sum()),
        "apps_with_errors": [names[k] for k, v in man["main"].items() if v["stop_reason"] == "error"],
        "apps_missing": [names[a] for a in names if a not in set(d.app_id)]}

    # --- Completeness, consistency, duplicates
    cols = ["reviewId", "content", "score", "thumbsUpCount", "at_epoch_raw", "reviewCreatedVersion", "appVersion",
            "replyContent", "replied_epoch_raw"]
    R["fill_pct"] = {c: pct(filled(raw[c]).mean()) for c in cols}
    ts = pd.to_numeric(raw.at_epoch_raw, errors="coerce")
    fetched = pd.to_datetime(raw.fetched_at_utc, utc=True)
    offs = man["environment"]["local_utc_offset_s"]
    naive_as_utc = pd.to_datetime(raw["at"], utc=True, errors="coerce", format="mixed")
    drift = (naive_as_utc - pd.to_datetime(ts, unit="s", utc=True)).dt.total_seconds() / 3600
    has_reply = filled(raw.replyContent)
    rep_ts = pd.to_numeric(raw.replied_epoch_raw, errors="coerce")
    ver = raw.reviewCreatedVersion.dropna().astype(str)
    R["consistency"] = {
        "score_outside_1_5": int((~raw.score.isin([1, 2, 3, 4, 5])).sum()),
        "timestamp_missing": int(ts.isna().sum()),
        "timestamp_in_future": int((pd.to_datetime(ts, unit="s", utc=True) > fetched + pd.Timedelta(minutes=5)).sum()),
        "naive_text_minus_utc_hours": {str(round(k, 2)): int(v) for k, v in drift.value_counts().items()},
        "collector_utc_offset_h": offs / 3600,
        "version_fields_disagree": int((raw.reviewCreatedVersion.fillna("") != raw.appVersion.fillna("")).sum()),
        "version_not_numeric_dotted": int((~ver.str.fullmatch(r"\d+(\.\d+)+")).sum()),
        "reply_without_time": int((has_reply & rep_ts.isna()).sum()),
        "review_modified_after_reply": int((has_reply & (rep_ts < ts)).sum()),
        "text_changed_by_cleaning": int((d.text_original.fillna("") != d.text_clean).sum())}
    ids = raw.reviewId[filled(raw.reviewId)]
    g = raw[filled(raw.reviewId)].groupby("reviewId")
    R["duplicates"] = {
        "missing_ids": int((~filled(raw.reviewId)).sum()), "extra_copies_of_an_id": int(ids.duplicated().sum()),
        "ids_in_more_than_one_app": int((g.app_id.nunique() > 1).sum()),
        "ids_with_conflicting_text_or_score": int(((g.content.nunique() > 1) | (g.score.nunique() > 1)).sum()),
        "repeated_text_in_app_pct": pct(d.repeated_text_in_app.mean()),
        "repeated_text_of_20plus_chars_pct": pct((d.repeated_text_in_app & ~d.is_short).mean())}

    # --- Per app
    per = {}
    for aid, x in d.groupby("app_id"):
        t = x.last_modified_utc.dropna().sort_values(ascending=False)
        head = t.head(n_bal)
        span = (head.iloc[0] - head.iloc[-1]).total_seconds() / 86400 if len(head) > 1 else 0
        days = t.dt.floor("D")
        # First and last day are partial, so only whole days between them can count as gaps
        full = pd.date_range(days.min(), days.max(), freq="D")[1:-1] if len(t) else []
        lag = (pd.to_datetime(x.fetched_at_utc, utc=True).min() - t.max()).total_seconds() / 3600
        stale = lag > STALE_HOURS and len(t) > 1 and lag > 10 * float((-t.diff().dropna().dt.total_seconds()).median()) / 3600
        m = man["app_metadata"].get(aid, {})
        h = m.get("histogram") or []
        per[aid] = {
            "app": names[aid], "category": x.category.iloc[0], "reviews": len(x),
            "stop_reason": man["main"][aid]["stop_reason"],
            "oldest_utc": str(t.min()), "newest_utc": str(t.max()),
            "span_days": round((t.max() - t.min()).total_seconds() / 86400, 2) if len(t) else None,
            "newest_review_age_h": round(lag, 2), "stale": bool(stale),
            "reviews_per_day": round((len(head) - 1) / span, 1) if span and not stale else None,
            "whole_days_without_reviews": sum(1 for q in full if q not in set(days)),
            "mean_score": round(float(x.score.mean()), 2),
            "stars_pct": {str(s): pct((x.score == s).mean()) for s in range(1, 6)},
            "store_1star_pct": pct(h[0] / sum(h)) if len(h) == 5 and sum(h) else None,
            "store_score": m.get("score"),
            "median_chars": float(x.char_len.median()), "short_pct": pct(x.is_short.mean()),
            "at_cap_pct": pct(x.at_length_cap.mean()), "version_filled_pct": pct(filled(x.app_version).mean()),
            "reply_pct": pct(x.has_reply.mean()), "metadata_ok": "error" not in m and bool(m),
            "metadata_missing_fields": [k for k, v in m.items() if v in (None, "", [])]}
    R["per_app"] = per
    P = pd.DataFrame(per.values())
    fresh = P[~P.stale]
    R["freshness"] = {"youngest_review_age_h_min": float(P.newest_review_age_h.min()),
                      "youngest_review_age_h_median": float(P.newest_review_age_h.median()),
                      "apps_with_a_review_under_24h_old": int((P.newest_review_age_h < 24).sum()),
                      "apps_within_24_to_25h": int(P.newest_review_age_h.between(24, 25).sum()),
                      "stale_apps": P[P.stale].app.tolist(),
                      "days_covered_by_balanced_sample_min_max": [float(bal.groupby("app_id").last_modified_utc.agg(lambda v: (v.max() - v.min()).total_seconds() / 86400).loc[lambda v: v.index.isin([k for k, q in per.items() if not q["stale"]])].agg(f).round(2)) for f in ("min", "max")] if len(fresh) else None}
    P["reviews_per_day"] = pd.to_numeric(P.reviews_per_day)
    R["volume"] = {"fastest": P.dropna(subset="reviews_per_day").sort_values("reviews_per_day", ascending=False)[["app", "reviews_per_day"]].head(3).to_dict("records"),
                   "slowest": P.dropna(subset="reviews_per_day").sort_values("reviews_per_day")[["app", "reviews_per_day"]].head(3).to_dict("records")}

    # --- Ratings, length, 500-character question
    R["ratings_balanced_pct"] = {str(s): pct((bal.score == s).mean()) for s in range(1, 6)}
    R["ratings_all_rows_pct"] = {str(s): pct((d.score == s).mean()) for s in range(1, 6)}
    R["length_balanced"] = lengths(bal.char_len)
    R["length_by_score"] = {str(int(s)): lengths(x.char_len) for s, x in bal.groupby("score")}
    R["short_pct_balanced"], R["empty_pct_balanced"] = pct(bal.is_short.mean()), pct(bal.is_empty.mean())
    L = d.char_len
    ends = d.text_original.fillna("").astype(str).str.rstrip().str.contains(r"[.!?…。！？]$")
    longer = raw.payload_has_longer_text
    words = d.text_original[L.between(300, 450)].astype(str).str.findall(r"\S+").explode()
    R["length_cap"] = {
        "max_code_points": int(L.max()),
        "max_utf16_units": int(d.text_original.fillna("").map(lambda s: len(s.encode("utf-16-le")) // 2).max()),
        "over_500": int((L > CAP).sum()), "exactly_500": int((L == CAP).sum()),
        **{f"n_{a}_{b}": int(L.between(a, b).sum()) for a, b in ((470, 479), (480, 489), (490, 500))},
        "ends_with_punctuation_300_450_pct": pct(ends[L.between(300, 450)].mean()),
        "reviews_at_each_length_485_to_500": {str(k): int((L == k).sum()) for k in range(485, 501)},
        "any_word_ends_with_sentence_punctuation_pct": pct(words.dropna().str.contains(r"[.!?…]$").mean()),
        "ends_with_punctuation_490_500_pct": pct(ends[L.between(490, 500)].mean()),
        "ends_with_punctuation_499plus_pct": pct(ends[L >= CAP - 1].mean()),
        "payload_checked": int(longer.notna().sum()), "payload_has_longer_copy": int((longer == True).sum())}  # noqa: E712

    # --- Language
    R["language_main_balanced_pct"] = dist(bal.detected_lang)
    known = bal[~bal.detected_lang.isin(["too_short", "no_letters", "uncertain"])]
    R["language_among_detectable_pct"] = dist(known.detected_lang, 10)
    R["language_probe"] = {}
    if len(probe):
        for lang, x in probe.groupby("query_lang"):
            k = x[~x.detected_lang.isin(["too_short", "no_letters", "uncertain"])]
            R["language_probe"][lang] = {"rows": len(x), "detectable": len(k),
                                         "matches_requested_pct": pct((k.detected_lang == lang).mean()),
                                         "non_latin_script_pct": pct(x.text_clean.str.contains(r"[\u0370-\u1fff\u3040-\uffef]").mean()),
                                         "oldest_utc": str(x.last_modified_utc.min())[:10],
                                         "ids_also_in_main": int(x.review_id.isin(d.review_id).sum())}

    # --- Usefulness of the text
    en = bal[bal.detected_lang.isin(["en", "too_short"])]
    low = en.text_clean.str.lower().str.replace("’", "'")
    hits = pd.DataFrame({k: low.str.contains(v, regex=True) for k, v in TOPICS.items()})
    band = pd.cut(en.word_count, [-1, 4, 14, 39, 10**6], labels=["0-4 words", "5-14 words", "15-39 words", "40+ words"])
    R["usefulness"] = {
        "rows_considered": len(en), "topic_pct": {k: pct(v.mean()) for k, v in hits.items()},
        "any_topic_pct": pct(hits.any(axis=1).mean()),
        "any_topic_pct_by_length": {str(k): pct(v) for k, v in hits.any(axis=1).groupby(band, observed=True).mean().items()},
        "share_by_length_pct": {str(k): pct(v) for k, v in band.value_counts(normalize=True, sort=False).items()},
        "any_topic_pct_in_short_reviews": pct(hits.any(axis=1)[en.is_short].mean()),
        "negative_words_in_5star_pct": pct(low[en.score == 5].str.contains(NEG).mean()),
        "positive_words_in_1star_pct": pct(low[en.score == 1].str.contains(POS).mean()),
        "no_letters_pct": pct((bal.detected_lang == "no_letters").mean())}

    # --- Re-read of page 1
    rc = load_raw(run / "recheck")
    if len(rc):
        old = raw.drop_duplicates("reviewId").set_index("reviewId")
        both = rc[rc.reviewId.isin(old.index)]
        prev = old.loc[both.reviewId]
        changed = (both.content.fillna("").values != prev.content.fillna("").values) | (both.score.values != prev.score.values)
        joined = rc.assign(seen=rc.reviewId.isin(old.index)).groupby("app_id").seen.any()
        missing = 0
        for aid, x in rc.groupby("app_id"):  # held reviews inside the re-read time window that did not come back
            o = raw[(raw.app_id == aid) & (raw.at_epoch_raw > x.at_epoch_raw.min())]
            missing += int((~o.reviewId.isin(x.reviewId)).sum())
        R["recheck"] = {"rows": len(rc), "already_held": len(both), "new": len(rc) - len(both),
                        "text_or_score_changed": int(changed.sum()), "held_but_absent_from_reread": missing,
                        "apps_reconnected": int(joined.sum()), "apps_checked": len(joined),
                        "apps_not_reconnected": [names[a] for a in joined.index[~joined]]}
    return R, bal


# ---------------------------------------------------------------- figures
def style(ax, title):
    ax.set_title(title, loc="left", fontsize=12, color=INK, pad=22 if ax.get_legend_handles_labels()[0] else 10)
    ax.tick_params(colors=MUTED, labelsize=9, length=0)
    for s in ("top", "right", "left"):
        ax.spines[s].set_visible(False)
    ax.spines["bottom"].set_color("#c2c2c2")
    ax.set_axisbelow(True)
    ax.xaxis.label.set_color(MUTED)
    ax.yaxis.label.set_color(MUTED)


def figures(R: dict, bal: pd.DataFrame, out: Path) -> None:
    out.mkdir(parents=True, exist_ok=True)
    P = pd.DataFrame(R["per_app"].values())

    def save(fig, name):
        fig.savefig(out / name, dpi=150, bbox_inches="tight", facecolor="white")
        plt.close(fig)

    p = P.sort_values("mean_score", ascending=False)  # barh draws from the bottom up
    fig, ax = plt.subplots(figsize=(9, 0.32 * len(p) + 1.6))
    left = pd.Series(0.0, index=p.index)
    for s, c in STARS.items():
        v = p.stars_pct.map(lambda x: x[str(s)] or 0)
        ax.barh(p.app, v, left=left, color=c, edgecolor="white", linewidth=1.5, height=.72, label=f"{s} star")
        left += v
    ax.set_xlim(0, 100)
    ax.set_xlabel("% of collected reviews")
    style(ax, "Star ratings by app, lowest average first")
    ax.legend(ncols=5, loc="lower left", bbox_to_anchor=(0, 1), frameon=False, fontsize=8, labelcolor=MUTED,
              handlelength=1, borderaxespad=0.2)
    save(fig, "ratings_by_app.png")

    fig, ax = plt.subplots(figsize=(9, 3.6))
    ax.hist(bal.char_len, bins=range(0, max(CAP, int(bal.char_len.max())) + 11, 10), color=BLUE, edgecolor="white", linewidth=.8)
    ax.grid(axis="y", color=GRID, linewidth=.8)
    ax.set_xlabel("Characters (bins of 10)")
    ax.set_ylabel("Reviews")
    style(ax, f"Review length, newest {R['balanced_n_per_app']} per app")
    save(fig, "review_length.png")

    P["reviews_per_day"] = pd.to_numeric(P.reviews_per_day)
    p = P.dropna(subset=["reviews_per_day"]).sort_values("reviews_per_day")
    if p.empty:
        p = P.assign(reviews_per_day=1.0)
    fig, ax = plt.subplots(figsize=(9, 0.32 * len(p) + 1.4))
    ax.hlines(p.app, p.reviews_per_day.min() * .7, p.reviews_per_day, color=GRID, linewidth=2)
    ax.plot(p.reviews_per_day, p.app, "o", color=BLUE, markersize=8)
    for y, v in zip(p.app, p.reviews_per_day):
        ax.annotate(f"{v:,.0f}" if v >= 10 else f"{v:.1f}", (v, y), xytext=(8, 0), textcoords="offset points", va="center", fontsize=8, color=MUTED)
    ax.set_xscale("log")
    ax.xaxis.set_major_formatter(lambda v, _: f"{v:,.0f}" if v >= 1 else f"{v:g}")
    ax.xaxis.set_minor_locator(matplotlib.ticker.NullLocator())
    ax.set_xlim(p.reviews_per_day.min() * .7, p.reviews_per_day.max() * 2)
    ax.set_xlabel("Reviews per day (log scale)")
    style(ax, f"Review arrival rate, from the newest {R['balanced_n_per_app']} per app")
    save(fig, "review_volume.png")

    t = pd.Series(R["usefulness"]["topic_pct"]).sort_values()
    fig, ax = plt.subplots(figsize=(9, 3.2))
    ax.barh(t.index, t.values, color=BLUE, height=.6)
    for i, v in enumerate(t.values):
        ax.annotate(f"{v:.1f}%", (v, i), xytext=(5, 0), textcoords="offset points", va="center", fontsize=9, color=MUTED)
    ax.set_xlabel("% of English or very short reviews")
    style(ax, "Reviews mentioning each topic (keyword match)")
    save(fig, "topics.png")


# ---------------------------------------------------------------- tables
def table(head, rows) -> str:
    f = lambda v: "n/a" if v is None or v != v else (f"{v:,}" if isinstance(v, int) else str(v))  # noqa: E731
    return "\n".join(["| " + " | ".join(head) + " |", "|" + "---|" * len(head)] +
                     ["| " + " | ".join(f(v) for v in r) + " |" for r in rows]) + "\n"


def kv(d: dict) -> str:
    return table(["Measure", "Value"], [[k.replace("_", " "), json.dumps(v, ensure_ascii=False) if isinstance(v, (dict, list)) else v] for k, v in d.items()])


def cleaning(R: dict) -> list:
    c, u, f = R["consistency"], R["duplicates"], R["fill_pct"]
    need = lambda n: "Needed" if n else "Not needed in this sample; keep as a check"  # noqa: E731
    return [
        ["Store UTC time from the raw epoch", "Needed", "library text depends on the collecting machine (results/timestamp_check.json)"],
        ["Remove repeat copies of a review ID", need(u["extra_copies_of_an_id"]), f"{u['extra_copies_of_an_id']} extra copies"],
        ["Unicode, control-character and whitespace normalisation", need(c["text_changed_by_cleaning"]), f"{c['text_changed_by_cleaning']} texts change; original kept alongside"],
        ["Allow missing app version", need(f["reviewCreatedVersion"] < 100), f"{f['reviewCreatedVersion']}% filled"],
        ["Store one version field, not two", need(c["version_fields_disagree"] == 0), f"{c['version_fields_disagree']} rows disagree"],
        ["Treat version as text, not a number", need(c["version_not_numeric_dotted"]), f"{c['version_not_numeric_dotted']} values are not plain dotted numbers"],
        ["Reject scores outside 1-5", need(c["score_outside_1_5"]), f"{c['score_outside_1_5']} rows"],
        ["Quarantine stale result sets", need(R["freshness"]["stale_apps"]), f"stale: {', '.join(R['freshness']['stale_apps']) or 'none'}"],
        ["Handle empty text", need(R["empty_pct_balanced"]), f"{R['empty_pct_balanced']}% empty"],
        ["Remove short reviews", "No", f"{R['short_pct_balanced']}% are under 20 characters; flagged, not removed"],
        ["Remove non-English reviews", "No", "flagged with detected language and confidence"],
    ]


def markdown(R: dict) -> str:
    P = sorted(R["per_app"].values(), key=lambda x: (x["category"], x["app"]))
    b = R["balanced_n_per_app"]
    s = [f"# EDA tables: run {R['run_id']}\n",
         "Generated by `src/pipeline/eda.py`; do not edit by hand. Interpretation belongs in `docs/eda-findings.md`.\n",
         f"{R['rows_raw']:,} raw reviews, {R['rows_processed']:,} after removing repeat IDs, {R['apps']} apps, {R['categories']} categories. "
         f"Pooled figures use the newest {b} reviews per app ({R['rows_balanced']:,} rows) so deeper apps do not dominate.\n",
         "## Collection stability\n", kv(R["collection"])]
    if "recheck" in R:
        s += ["Re-reading page 1 of each app at the end of the run:\n", kv(R["recheck"])]
    s += ["## Completeness\n", table(["Field", "% filled"], [[k, v] for k, v in R["fill_pct"].items()]),
          "## Consistency\n", kv(R["consistency"]), "## Duplicates\n", kv(R["duplicates"]),
          "## Ratings\n", "![Ratings](../results/figures/ratings_by_app.png)\n",
          table(["App", "Category", "Reviews", "Mean", "1-star %", "5-star %", "Store score", "Store 1-star %"],
                [[x["app"], x["category"], x["reviews"], x["mean_score"], x["stars_pct"]["1"], x["stars_pct"]["5"],
                  round(x["store_score"], 2) if x["store_score"] else None, x["store_1star_pct"]] for x in P]),
          "## Review length\n", "![Length](../results/figures/review_length.png)\n",
          table(["Group", "p25", "Median", "p75", "p95", "Max", "Mean"],
                [["All (balanced)", *R["length_balanced"].values()]] + [[f"{k} star", *v.values()] for k, v in R["length_by_score"].items()]),
          "### 500-character question\n", kv(R["length_cap"]),
          "## Time coverage and volume\n", kv(R["freshness"]), "![Volume](../results/figures/review_volume.png)\n",
          table(["App", "Oldest (UTC)", "Newest (UTC)", "Newest review age (h)", "Days covered", "Reviews/day", "Whole days with none"],
                [[x["app"], x["oldest_utc"][:16], x["newest_utc"][:16], x["newest_review_age_h"], x["span_days"], "stale result" if x["stale"] else x["reviews_per_day"], x["whole_days_without_reviews"]] for x in P]),
          "## Metadata by app\n",
          table(["App", "Version filled %", "Developer reply %", "App details fetched", "Missing app details"],
                [[x["app"], x["version_filled_pct"], x["reply_pct"], "yes" if x["metadata_ok"] else "no", ", ".join(x["metadata_missing_fields"]) or "none"] for x in P]),
          "## Language\n",
          "The main sample was requested with `lang=en`, so this describes that query, not the apps' whole user base. Texts with fewer than 20 letters are not classified.\n",
          table(["Detected", "% of balanced sample"], list(R["language_main_balanced_pct"].items())),
          "Language probe (separate sample):\n",
          table(["Requested", "Rows", "Classified", "Match request %", "Non-Latin script %", "Oldest review", "Also in main sample"],
                [[k, v["rows"], v["detectable"], v["matches_requested_pct"], v["non_latin_script_pct"], v["oldest_utc"], v["ids_also_in_main"]] for k, v in R["language_probe"].items()]),
          "## Usefulness of the text\n", "![Topics](../results/figures/topics.png)\n", kv(R["usefulness"]),
          "## Cleaning needed before storage\n", table(["Step", "Decision", "Evidence"], cleaning(R))]
    return "\n".join(s)


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--run")
    ap.add_argument("--root", default=str(ROOT), help="repository root (tests use a temporary one)")
    a = ap.parse_args()
    root = Path(a.root)
    run = root / "data/raw" / a.run if a.run else latest_run(root / "data/raw")
    R, bal = analyse(run, root / "data/processed")
    (root / "results").mkdir(exist_ok=True)
    (root / "docs").mkdir(exist_ok=True)
    (root / "results" / f"eda_{R['run_id']}.json").write_text(json.dumps(R, indent=2, ensure_ascii=False, default=str), encoding="utf-8")
    figures(R, bal, root / "results/figures")
    (root / "docs/eda-tables.md").write_text(markdown(R), encoding="utf-8")
    print(f"Wrote results/eda_{R['run_id']}.json, results/figures/, docs/eda-tables.md")


if __name__ == "__main__":
    main()
