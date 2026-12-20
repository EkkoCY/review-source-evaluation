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
| Recommendation | Provisional: Google Play, conditional on ToS review and a depth/stability test |
| Database / schema design | Deliberately deferred until the source is chosen |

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

## Data and privacy rules

- No credentials, API keys, raw review datasets, or personal information in this repository.
- Request rates are kept low (about 1 request/second) and rate-limit responses are recorded, not retried aggressively.

## Layout

```
config/test_plan.json     apps and page counts to test
src/probe/                probe scripts and metric helpers
docs/                     shortlist, methodology, findings
results/                  aggregate result summaries (committed)
data/                     raw records (git-ignored)
```
