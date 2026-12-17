# Changelog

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
