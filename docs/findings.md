# Findings: Steam vs Google Play (small-scale retrieval test)

> **Update, milestone 2.** Two statements below are superseded by
> [eda-findings.md](eda-findings.md): (1) the suggestion that the library cuts
> text at about 500 characters is not supported by its source code; (2) short
> and non-English reviews are flagged, not filtered, at this stage.

Run date: 2026-12-20 UTC (about 02:00 UTC), from a personal Mac on a home network.
Per app: 5 pages, newest-first, two back-to-back runs. Steam used 100 reviews
per page, Google Play 200 per page. Aggregate results are in `results/*.json`.

**Scope warning.** This is a feasibility test: 3 Steam games (500 reviews each)
and 5 Google Play apps (1,000 reviews each), one session, 5 pages deep. It says
nothing about stability over days or weeks, or about history beyond page 5.

## Issues met while testing (kept for transparency)

1. Python on the test machine lacked root certificates (`CERTIFICATE_VERIFY_FAILED`). Fixed by using `certifi`; certificate verification was never disabled.
2. The first Steam run returned 0 reviews because the harness read the top level of the JSON, while Steam wraps the payload in a `response` object. This was a harness bug, fixed in `steam_probe.py`, and not a platform limitation.
3. The deprecated Steam endpoint (`store.steampowered.com/appreviews/<appid>?json=1`) returned an empty response in a manual check. Ingestion should use `IUserReviewsService/GetAppReviews`.

## 1. Accessibility of review text and metadata

| | Steam (3 games) | Google Play (5 apps) |
|---|---|---|
| Records retrieved | 500 each | 1,000 each |
| Empty text | 0% (CS2, Terraria), 0.6% (Elden Ring) | 0% in all apps |
| Fields below 100% filled | none except `review` text (99.6% for Elden Ring) | `appVersion`, `reviewCreatedVersion`: 88-94%; developer reply: 0% in 4 apps, 97.9% in Booking.com |
| Rating signal | recommended / not recommended (binary) | 1-5 stars |
| Extra metadata | playtime at review, votes, language, purchase and early-access flags | thumbs-up count, app version, developer reply |

## 2. Identifiers and timestamps

| | Steam | Google Play |
|---|---|---|
| ID present | 100% | 100% |
| Duplicate IDs within a run | 0 | 0 |
| Timestamp valid | 100% | 100% |
| Newest-first order consistent | yes, all games | yes, all apps |

Timestamps are Unix seconds on Steam. On Google Play they come as datetime
objects and were converted to epoch for analysis.

## 3. Pagination and repeatability

| | Steam | Google Play |
|---|---|---|
| Pages obtained / requested | 5 / 5 for all | 5 / 5 for all |
| Cursor / token | `cursor` returned by the API | continuation token from the library |
| Run A vs Run B overlap | 100% in all games | 100% in 4 apps, 99.3% for Duolingo (7 reviews differ at the head) |

The small Duolingo difference is consistent with new reviews arriving between
the two runs (its 1,000 newest reviews span only about 29 hours). Pagination
beyond page 5 was **not** tested.

## 4. Completeness and analytical usefulness

| App | Median text length (chars) | Reviews under 20 chars | Rating mix |
|---|---|---|---|
| Steam: Counter-Strike 2 | 15 | 56.6% | 75% positive |
| Steam: Elden Ring | 34 | 35.8% | 92% positive |
| Steam: Terraria | 28 | 40.6% | 95% positive |
| Google Play: Chase Mobile | 50 | 22.6% | 1-star 37%, 5-star 48% |
| Google Play: Amazon Shopping | 65 | 18.9% | 1-star 34%, 5-star 49% |
| Google Play: Duolingo | 33 | 37.3% | 1-star 9%, 5-star 72% |
| Google Play: Booking.com | 29 | 38.8% | 1-star 26%, 5-star 61% |
| Google Play: Uber | 26 | 43.8% | 1-star 29%, 5-star 59% |

- Many reviews on both platforms are very short. Filtering by length and language will be needed before sentiment modelling.
- **Possible truncation on Google Play:** the longest review is 499-500 characters in all five apps, while Steam reviews reach 1,315 to 5,905 characters. This suggests the library returns text cut at about 500 characters. This is a suspicion from the length distribution and has not been confirmed.
- Steam's rating is binary, which gives less granularity than 1-5 stars. Google Play's star ratings include a meaningful share of middling (2-4 star) reviews.
- Steam content is all about games. Google Play spans retail, finance, travel, transportation and education in this sample.

## 5. Practical limits for recurring ingestion

| | Steam | Google Play |
|---|---|---|
| Median latency per page | 0.6-0.9 s (100 reviews) | 0.3-0.6 s (200 reviews) |
| HTTP 429 / errors | 0 / 0 | no errors |
| Access route | Official, documented Web API | Unofficial library parsing public pages |
| Documented rate limit | Yes: HTTP 429; anonymous responses may be cached up to 10 min | None published |
| Terms of service | Steamworks documentation covers the API | **Not yet reviewed** |
| Breakage risk | Low (versioned official API) | Higher (page format can change; a known issue reports new reviews appearing with up to a day of delay) |
| Time span of 1,000 / 500 newest reviews | 1 to 7 days (500 reviews) | 1.2 days (Duolingo) to about 6 weeks (Chase) (1,000 reviews) |

Review velocity matters for scheduling. High-traffic apps such as Duolingo
produce about 1,000 reviews in 1-2 days, so an incremental job would need to run
at least daily to avoid gaps; lower-traffic apps are easy to keep up with.

## Recommendation (provisional)

**Pursue Google Play as the primary working source, conditional on two checks;
keep Steam as the technically safest fallback.**

Why Google Play:
- It fits the stated business goal best: apps cover many industries relevant to existing clients, and 1-5 star ratings plus app version and developer replies are useful for downstream feedback analysis.
- In this test it was as clean and repeatable as Steam (100% IDs and timestamps, no duplicates, near-perfect repeatability) and slightly faster per review.

Why not simply Steam:
- It is the more robust and officially supported route, but its domain (games) is narrow for a client-facing pilot and its rating is binary. It remains a good fallback and a reference implementation.

Conditions before committing to Google Play:
1. Review Google Play's terms of service for automated collection. If the unofficial route is not acceptable, Steam becomes the primary source, or an official route (for example the Google Play Developer API, which only covers apps the account owns) would be needed.
2. Run a depth and stability test: pages well beyond 5, incremental fetch (stop at last seen ID), and a repeat of the test on several days. Also confirm whether review text is truncated at about 500 characters.

## Open questions for review

- Is the narrower access (unofficial library, ToS to be checked) acceptable for a pilot?
- Which app categories should the pilot focus on first?
