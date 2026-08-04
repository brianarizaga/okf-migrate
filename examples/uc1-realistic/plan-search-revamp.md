# Search Revamp Plan

Goal: move search from a client-side filter to a server-side full-text index.

## Milestone 1 — Indexing
- [x] Stand up a Postgres `tsvector` index over `title` and `body`
- [x] Backfill the index for all existing records

## Milestone 2 — API
- [x] Add `GET /search?q=` returning ranked results
- [x] Remove the old `GET /items?filter=` client-filter endpoint

## Milestone 3 — Frontend
- [x] Point the search bar at `GET /search?q=`

Search is now fully server-side: `GET /search?q=` ranks results from the `tsvector` index built
over `title`/`body`; the old client-filter endpoint is gone.
