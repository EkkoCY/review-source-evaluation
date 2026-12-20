# Source Shortlist

Evaluated against the project brief's criteria: sufficient user-generated
content, public access without login, stable structure, and relevance to
sentiment analysis, while respecting terms of service.

| Source | Role | Notes |
|---|---|---|
| Steam reviews (official API) | Candidate primary live source | Structured JSON, cursor pagination, rich metadata. Domain is games, so narrower commercial applicability. |
| Google Play reviews | Candidate primary live source | Apps span retail, finance, education, travel, transportation and entertainment, so broader commercial applicability. Access is unofficial. |
| Amazon Reviews 2023 (bulk) | Supplementary, for testing processing components | Historical dataset, not continuous. Usage conditions to be confirmed. https://amazon-reviews-2023.github.io/ |
| Amazon live scraping | Not pursued | Full review pages appear to require login since late 2024, which conflicts with the brief's access criteria. |
| Yelp Open Dataset | Not pursued | Terms appear to restrict commercial use. |

References:
- Steam: https://partner.steamgames.com/doc/webapi/IUserReviewsService
- Google Play library: https://github.com/JoMingyu/google-play-scraper
