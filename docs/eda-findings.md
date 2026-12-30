# EDA Findings (milestone 2)

Run date: 2026-12-30 UTC, from a personal Mac. 19,600 reviews, 21 apps, 10
categories, one session of under 10 minutes. All measurements are in
[eda-tables.md](eda-tables.md); the design is in [eda-methodology.md](eda-methodology.md).

## Summary

- **Collection was stable.** All 98 pages returned 200 reviews, up to page 10, with no errors, retries or duplicate IDs.
- **Reviews arrive about 24 hours late.** No app returned a review less than 24 hours old, in this run or in milestone 1.
- **Instagram returned stale data.** The request succeeded, but 599 of its 600 reviews were from a few hours on December 2. A successful request is not proof of current data.
- **The library does not cut text at 500 characters.** The evidence points to a limit in Google's review form.
- **Little cleaning is needed.** Timestamps, missing versions and stale results matter most.

## 1. The 500-character limit

**It is not introduced by the retrieval library.**

- In versions 1.2.7 and 1.4.0 the library copies review text unchanged. It has no 500-character constant and does not slice text.
- One review in this sample has 524 characters, so longer text does pass through.
- No response held a longer copy of any review (8,615 reviews of 50 or more characters checked).

**The pattern fits people writing up to a limit, not text being cut afterwards.**

- Counts climb gradually towards the limit: 19 reviews have 490 characters, 32 have 494, 50 have 497 and 63 have exactly 500.
- 57% of reviews with 490-500 characters end with sentence punctuation. Only about 6% of words inside long reviews do, so cutting at an arbitrary word would rarely end that way.

**Conclusion:** a platform input limit of about 500 characters is very likely. No
Google page we found states it, and the 524-character review shows that it is not
absolute. Google does document a 350-character limit for developer replies
(https://developers.google.com/android-publisher/reply-to-reviews). Text at the
limit should be kept and flagged, not treated as corrupted.

## 2. Timestamps

The library converts Google's Unix seconds to local time without a timezone
label. We ran the same values in UTC, New York and Shanghai
(`results/timestamp_check.json`):

| Question | Result |
|---|---|
| Is the library's date text the same on every machine? | **No** |
| Error if that text is read as UTC | 4-5 hours (New York), 8 hours (Shanghai) |
| Is `.timestamp()` correct in the process that fetched the review? | Yes, so milestone 1's `at_epoch` values are valid |
| Can saved text always be converted back in its own timezone? | No: wrong by an hour in the repeated hour when US clocks go back |
| Is the raw Unix value converted to UTC the same everywhere? | **Yes** |

**Decision:** collection now stores the raw Unix value, and processed data uses UTC.

## 3. Silent page failures in the earlier library version

Version 1.2.7 treats any page error as the end of an app's history. Milestone 1
runs received every page they requested, so they are unaffected. Deeper
collection could have lost data without warning, so the version is now pinned to 1.4.0.

## 4. Completeness, consistency and duplicates

| Check | Result |
|---|---|
| Review ID, text, score, timestamp, thumbs-up count | 100% filled |
| Duplicate review IDs, within or across apps | 0 |
| Scores outside 1-5, future or out-of-order timestamps | 0 |
| App version | 84.9% filled; from 59% (Zoom) to 96% (Lyft) |
| `appVersion` and `reviewCreatedVersion` | Identical in every row |
| Version format | 486 values are not plain dotted numbers, 485 of them Netflix (such as `9.9.9 build 9 9`, digits masked) |
| Developer reply | 16.6% overall, but concentrated: Booking.com 99%, MyFitnessPal 94%, Walmart 88%; zero in 9 apps |
| Reviews modified after the developer replied | 146 |
| App details | Complete, except PayPal's release date |

Repeated text is common (14.8% of reviews) but is almost all short phrases. Only
0.2% of reviews repeat a text of 20 or more characters, so repeated text should
not be treated as duplication.

## 5. Freshness and time coverage

**A delay of about 24 hours.** The youngest review in any app was 24.0 hours old
when fetched, and 15 of 21 apps fell between 24 and 25 hours. Milestone 1 shows
the same cut-off: all five apps' newest reviews were at least 24 hours older than
that run. Two sessions suggest a consistent delay but do not prove it is permanent.

**Instagram.** Its newest review was from December 13, about 17.5 days old, and the
other 599 were from December 2. Re-reading it at the end of the run gave the same
result. We do not know the cause. Its rating and length figures describe a few
hours on one day, and it has no volume figure.

**Volume varies about 1,000-fold.** WhatsApp receives about 2,650 reviews a day,
Duolingo 1,100 and Spotify 550; Khan Academy and Coursera receive fewer than 3.
The newest 600 reviews therefore cover 5.5 hours of WhatsApp but 254 days of Khan
Academy. Comparisons between apps are not comparisons over the same period.

**Incremental collection looks feasible.** Re-reading page 1 reconnected with
stored reviews for all 21 apps, found 7 new ones, and none were changed or missing.

## 6. Ratings, length and language

**Ratings are polarised.** With equal weight per app, 53% of reviews are 5-star,
29% are 1-star and 18% fall between.

**Written reviews are more negative than the store score in all 21 apps.** Chase
Mobile averages 3.16 here against 4.75 in the store, and Uber Eats 2.61 against
4.66. Recent written reviews should not be presented as overall user satisfaction.

**Unhappy reviewers write more.** The median length is 118 characters for 1-star
and 20 for 5-star reviews. A third of all reviews have fewer than 20 characters,
and 85% of those are 4 or 5 stars, so removing short
reviews would skew the ratings downwards.

**Language depends on the request.** With `lang=en`, 97% of the reviews long
enough to classify are English. In the separate probe, Spanish, Portuguese and
German requests returned entirely different reviews, 92-98% in the requested
language. An English-only collection therefore misses other users.

- 37% of the balanced sample is too short for language detection.
- For Hindi requests, only 42% of classified reviews were detected as Hindi, and
  29% of all rows used a non-Latin script. Detected language needs care there.

## 7. Usefulness of the text

About 32% of English or very short reviews mention at least one of seven product
topics. Price and payment leads (10.6%), followed by ease of use and updates or
features (7.0% each), then login and account (6.4%).

Usefulness rises with length: 8% of reviews under 5 words mention a topic, against
75% of those with 40 or more. Short reviews still carry the star rating and
sentiment, so they are more useful for scoring than for finding causes.

These are keyword matches, not validated labels, and will miss some wording.

## 8. Cleaning needed before storage

| Step | Decision |
|---|---|
| Store time in UTC from the raw Unix value | **Needed** |
| Detect stale results by comparing the newest review with the fetch time | **Needed** |
| Allow a missing app version, store it as text, keep one version field | **Needed** |
| Keep original text beside normalised text | **Needed**, though only 12 texts changed |
| Flag reviews that are short, at the length limit, or of uncertain language | **Needed**; flag only |
| Deduplicate by review ID; check score range and empty text | Not needed in this sample; keep as safeguards |
| Remove short, repeated or non-English reviews | **No** |

## 9. Implications for schema and ingestion

- Use the review ID as the key and allow updates. The timestamp is the last modification, so an edited review can return with the same ID.
- Store fetch time, requested language and country with every review.
- Keep app details in a separate table with a snapshot time.
- Set collection frequency by app volume. WhatsApp needs about 13 pages a day; Coursera needs one page in several weeks.
- Expect data to be a day behind, and alert on stale results as well as on errors.

## 10. Limits of this study

- One session from one location. Stability over days is untested, and collection past page 10 is untested in the main sample.
- 21 well-known apps, newest reviews first, mainly English requests.
- Access is through an unofficial library, so Google can change it without notice. Usage conditions still need review before any wider or production use.

**Suggested next check:** repeat a small collection on several days, to see whether
the 24-hour delay holds and whether Instagram recovers.
