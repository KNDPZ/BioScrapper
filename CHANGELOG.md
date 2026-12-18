## v0.1.4 — Permanent Artist Information Bank

- Store Last.fm biography and identity, top 100 globally ranked songs, top tags and similar artists as separate permanent identity-scoped SQLite records.
- Display these records in the artist editor beneath manual identity fields, next to the picture gallery, including attribution links and retrieval dates.
- Provide authenticated read API, on-demand queueing, manual refresh and confirmation-protected metadata deletion.
- Deduplicate repeated requests; keep manual priority, give WASP on-demand lookups priority over automatic gallery work, and preserve saved data through provider errors.
- Add an optional Portainer variable `LASTFM_API_KEY` to both Compose files without exposing a secret in the source.
- Keep all previously saved photos, credentials, settings and existing WASP behavior intact.
- Verified 32 automated tests offline; live Last.fm requests, Docker build and production redeploy remain unverified.

# Changelog

## v0.1.3a — Deployment and asset-cache correction
- Added Compose `pull_policy: always` for explicit redeploys and corrected JS/CSS cache versions.
- Synchronized app version display, FastAPI version and `/health` version to 0.1.3a.
- No database, password, collection, queue, API or storage changes.

## v0.1.3 — Searchable Scraped Artist Gallery
- Scraped Artists replaces the completed-row list with an alphabetically sorted gallery of circular artist images, names, and saved-image counts.
- Search input filters scraped artists by name, with debounce, pagination, and an empty-state message.
- Cover images use signed local media URLs for the current verified artist identity; completed jobs without images get an initials placeholder.
- Existing Scanned/Artists, Overview, connections, credentials, Portainer variables and downloaded images are unchanged.

## v0.1.2 — Completed Artists and Manual-Priority Queue
- Completed Artists tab: searchable list of current-identity artists with saved photos or successful collections, with a View gallery action.
- Overview shows WASP catalogue discovery, current running artist, provider cooldown, and the paginated collection queue.
- Manual Collect images requests jump ahead of all automatic jobs. Most recently manually requested artist runs first; earlier manual requests follow in reverse request order. Requests for already-queued artists are promoted without duplicates.
- The currently running download is never interrupted, avoiding partial image writes; manual jobs are processed at the next safe boundary.
- Manual artist collection now works even when automatic collection is disabled.
- Additive database migration for queue_kind and priority_at; existing `/download/state` credentials and images are preserved.
- Both Portainer and Compose YAML files support `${BIOSCRAPPER_DOWNLOAD_HOST:-/DATA/AppData/bioscrapper/download}`.

## v0.1.1 — Administrator Password Management
- Administrator password change form, backend verification and session invalidation.
