# Collection and EDA Methodology (milestone 2)

## Collection design

| Choice | Setting | Reason |
|---|---|---|
| Apps | 21 apps, 10 categories | The five original apps and categories, plus 16 more apps |
| Depth | 10 pages for the original five, 3 pages for the rest | Tests pagination beyond the earlier 5-page limit |
| Planned size | 98 pages x 200 = 19,600 reviews | Inside the 10,000-20,000 target; apps with little history may return fewer |
| Pace | 2 s between pages; retries wait 10, 30, then 60 s | Low request rate; errors are recorded in the manifest |
| Re-read | Page 1 of every app again at the end | Shows whether an incremental job could reconnect with stored reviews |
| Language probe | 3 apps x 4 languages x 1 page, stored separately | The main sample is requested with `lang=en`, so it cannot show the overall language mix |

`google-play-scraper` is pinned to 1.4.0. Version 1.2.7 catches every page error
and returns as if history had ended, so a network failure would look like a
complete collection. Version 1.4.0 raises the error instead.

## Raw and processed data

- `data/raw/<run_id>/`: library fields plus the original Unix seconds, page,
  position and fetch time. User names and avatar URLs are not stored.
- `data/processed/<run_id>/`: UTC timestamps, cleaned text beside the original,
  and flags for short, empty, at-cap, repeated and detected language.
- The only rows removed are repeat copies of the same review ID.

## Reading the analysis

- **Pooled figures** use the newest 600 reviews per app, so apps collected more
  deeply do not dominate.
- **Review volume** is reviews per day over that same newest set. The number of
  rows collected is set by the plan and says nothing about an app's volume.
- **Stale results** are apps whose newest review is more than 72 hours old and far
  older than that app's usual gap between reviews. They get no volume figure.
- **Star ratings** describe people who wrote a review. The store's own rating
  histogram is shown beside them because it covers all raters.
- **Language** is detected only for texts with at least 20 letters, and only
  accepted at 0.90 confidence. Shorter texts are labelled `too_short`.
- **Topics** are English keyword matches. They indicate coverage, not accuracy.
- **Timestamps** are when a review was last modified, so an edited review can
  move back to the top of the newest-first list.

## Limits

One session from one location, English-query main sample, newest reviews only.
Stability over days needs repeated runs.
