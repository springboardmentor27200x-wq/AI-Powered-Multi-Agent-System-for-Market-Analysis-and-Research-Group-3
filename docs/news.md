# News and sentiment

After migrating and seeding the database, run from `backend/`:

```sh
uv run python -m app.cli news AAPL --exchange NASDAQ
uv run python -m app.cli news RELIANCE --exchange NSE
```

With an adapter, the app requests the [licensed news feed](feed-specialists.md).
For local testing the app queries Google News RSS
for the registered company name and ticker using the corresponding market edition.
AAPL also reads direct announcements from Apple Newsroom. Items retain the source URL,
publisher and retrieval time. Apple can supply an update date without a publication
date. The dashboard labels that date as an update.

A plain-text feed description supplies the event summary when available. Headline-only
items retain their attributed title. Event labels identify earnings, guidance, acquisitions
and regulatory developments. Sentiment describes explicit wording in the headline.
Opposing tones on the same date and event type are flagged for review. A failed source
leaves the other feed usable. CLI exit code 2 means no dated items were available.
