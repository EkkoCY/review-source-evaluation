# Review Source Evaluation: Steam vs Google Play

Phase I (Data Ingestion & Infrastructure) research repository. The goal is to
decide which public customer-feedback source should be the primary working
source for a continuously running ingestion pipeline.

## Status

| Item | State |
|---|---|
| Source shortlist and rationale | Done, see [docs/source-shortlist.md](docs/source-shortlist.md) |
| Test methodology | Written, see [docs/methodology.md](docs/methodology.md) |
| Test harness (Steam, Google Play) | Written and run |
| Live retrieval tests | Done (small scale), see [docs/findings.md](docs/findings.md) |
| Recommendation | Google Play, agreed for the pilot. Usage conditions of the unofficial route still apply |
| Larger collection (10,000-20,000 reviews) | Done: 19,600 reviews, 21 apps, 2026-12-30 |
| Exploratory data analysis | Done, see [docs/eda-findings.md](docs/eda-findings.md), [docs/eda-tables.md](docs/eda-tables.md) and [docs/eda-methodology.md](docs/eda-methodology.md) |
| Database / schema design | Deferred; to be informed by the EDA findings |

## What is being compared

- **Steam**: official `IUserReviewsService/GetAppReviews/v1` Web API, no key.
- **Google Play**: the unofficial open-source `google-play-scraper` library.
  Terms of service must be reviewed before production use.

Amazon Reviews 2023 (bulk dataset) is kept as a supplementary resource for
testing processing components, subject to its usage conditions. It is not part
of the live-collection comparison.

## Running the tests

```bash
python3 -m venv .venv && source .venv/bin/activate
pip install -r requirements.txt
python src/probe/run_tests.py --platform all --pages 2   # quick smoke test
python src/probe/run_tests.py --platform all             # full small-scale run
```

Outputs:
- `results/*.json`: aggregate metrics per app (committed). No review text, no user names, no author IDs.
- `data/*.jsonl`: raw records for local inspection only. **Git-ignored; never commit.**

## Milestone 2: larger collection and EDA

```bash
pip install -r requirements.txt
python -m pytest -q tests                  # offline, synthetic responses
python src/pipeline/check_timestamps.py    # offline timezone check
python src/pipeline/collect.py --smoke     # 2 apps, 1 page each
python src/pipeline/collect.py             # full plan, about 19,600 reviews
python src/pipeline/eda.py                 # analyses the latest run
```

If a collection stops on errors, it prints a `--resume <run_id>` command.
`data/raw/<run_id>/` is never modified after collection; cleaned data goes to
`data/processed/<run_id>/`. Both are git-ignored. Committed outputs are aggregate only.

## Data and privacy rules

- No credentials, API keys, raw review datasets, or personal information in this repository.
- Request rates are kept low (about 1 request/second) and rate-limit responses are recorded, not retried aggressively.

## Layout

```
config/test_plan.json     milestone 1: apps and page counts to test
config/collection_plan.json  milestone 2: apps, depth, language probe
src/probe/                probe scripts and metric helpers
src/pipeline/             collection, processing, EDA, timestamp check
tests/                    offline tests on synthetic responses
docs/                     shortlist, methodology, findings
results/                  aggregate result summaries (committed)
data/                     raw records (git-ignored)
```
