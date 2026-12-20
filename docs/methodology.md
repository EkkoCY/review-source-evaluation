# Test Methodology

## Objective

Decide, from small-scale practical retrieval tests, which of Steam and Google
Play should be the primary working source for recurring ingestion. Both are
tested under their applicable access and usage conditions.

## Access and usage conditions

| | Steam | Google Play |
|---|---|---|
| Route | Official Web API (`GetAppReviews`) | Unofficial library parsing public pages |
| Credentials | None (optional publisher key raises limits) | None |
| Documented limits | HTTP 429 on rate limiting; anonymous responses may be cached up to 10 minutes; max 100 reviews/page | None published |
| Terms review | Steamworks documentation | **To be reviewed before any production use** |

## Test design

For each platform, several apps across different volume levels or industries
are sampled. For each app:

1. **Run A**: page through the newest reviews (default 5 pages).
2. **Run B**: repeat the identical query immediately after Run A.
3. Compute the metrics below from Run A, and compare Run A with Run B.

Request pacing: 1.0 s (Steam) and 1.5 s (Google Play) between pages.

## Metrics, mapped to the five requested criteria

| Criterion from John | Metrics |
|---|---|
| Accessibility of review text and metadata | Records returned; empty-text rate; fill rate of every metadata field; HTTP status and error counts |
| Identifier and timestamp availability and consistency | ID present rate; duplicate IDs within a run; timestamp valid rate; newest-first ordering holds; time span covered |
| Pagination and repeatability | Pages obtained vs requested; stop reason (cursor exhausted, empty page, error); overlap of Run A and Run B IDs |
| Completeness and analytical usefulness | Text length percentiles; share of very short (<20 chars) reviews; rating distribution; presence of language, version, helpfulness and reply fields |
| Practical limits for recurring ingestion | Latency per page; 429 / error counts; maximum depth reached; whether history is reachable beyond the newest pages; incremental-fetch feasibility (stop at last seen ID or timestamp) |

## Interpreting repeatability

Two back-to-back runs on a live source will differ at the head because new
reviews arrive. Overlap is therefore measured against the smaller set, and a
high but not perfect overlap is expected. Low overlap would signal unstable
ordering or caching effects.

## Limitations of this study

- Small samples (a few apps, a few pages each) measure feasibility, not long-run reliability.
- A single test session cannot reveal behavior under sustained or scheduled load. A recurring test (for example daily for a week) would be needed to assess stability and library breakage over time.
- Results depend on network location and time of day.
- Usage-condition review is a feasibility check, not legal advice.

## Data handling

Raw records stay in `data/` on the local machine (git-ignored). Only aggregate
metrics are committed.
