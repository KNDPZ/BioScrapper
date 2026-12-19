# BioScrapper deployment and storage reference

## Portainer stack

The Docker image is published to `ghcr.io/kndpz/bioscrapper:latest` when this repository's GitHub Actions build succeeds. The stack binds host port 8787 and mounts host storage under `/download`.

The default host-side mount is an **example path**, not a forced storage location. The Compose/Portainer variable controls the host mount:

```yaml
volumes:
  - ${BIOSCRAPPER_DOWNLOAD_HOST:-/DATA/AppData/bioscrapper/download}:/download
```

In Portainer, enter the **stack variable** `BIOSCRAPPER_DOWNLOAD_HOST=/media/250/BioScrapper`, or change the LEFT side. For example:

```yaml
volumes:
  - ${BIOSCRAPPER_DOWNLOAD_HOST}:/download
```

You can optionally separate image storage and metadata onto different drives by adding two further bind mounts:

```yaml
volumes:
  - ${BIOSCRAPPER_DOWNLOAD_HOST:-/DATA/AppData/bioscrapper/download}:/download
  - /media/photos/artist-photos:/download/images
  - /media/metadata/bioscrapper-state:/download/state
```

Ensure all mapped folders are writable by UID/GID `10001`. Existing data should be copied before changing paths; doing otherwise creates a fresh empty database and admin credentials.

## Environment variables

| Variable | Default | Purpose |
|---|---|---|
| `BIOSCRAPPER_DOWNLOAD_HOST` | `/DATA/AppData/bioscrapper/download` | **Stack variable**: bind-mounted host folder for `/download` (Compose substitution, not a container environment variable) |
| `WASP_SERVER_URL` | blank | Override default Docker-host 8080 autodetection |
| `AUTO_DISCOVER` | `true` | Periodic WASP artist discovery |
| `AUTO_COLLECT` | `true` | Queue galleries for new artists |
| `WASP_SCAN_HOURS` | `6` | Catalogue revision check interval |
| `SOURCE_REQUEST_INTERVAL` | `2.0` | Minimum seconds between source requests per worker |
| `MAX_IMAGES_PER_ARTIST` | `50` | First images per gallery (hard cap 50) |
| `MAX_IMAGE_MB` | `8` | Maximum individual image payload size |
| `MAX_STORAGE_GB` | `20` | Total image storage safety limit |
| `BIOSCRAPPER_ADMIN_PASSWORD` | generated | Optional initial WebUI password |
| `BIOSCRAPPER_PUBLIC_BASE_URL` | blank | Optional externally reachable base URL for signed image links |
| `PORT` | `8787` | Internal service port; normally leave unchanged |

Password rotation: sign in and open **Connections & Settings → Administrator password**. Changes require the current password and a new password of at least 12 characters; all admin sessions are revoked afterward. This does not rotate the API key and does not delete artist records or gallery files. Changing `BIOSCRAPPER_ADMIN_PASSWORD` in Portainer does not update a password that has already been initialized.

WebUI changes to WASP URL, auto collection or maximum image count are persisted in `/download/state` and take precedence over defaults after first initialization. Auto-detection is evaluated on startup and at the configured interval; collection jobs are processed sequentially.

## API contract

All JSON read endpoints require `X-API-Key` or an active administrator session. The key is in **API Access** in the WebUI.

- `GET /health` — public lightweight health check
- `GET /api/v1/artists?query=Leo&limit=50&offset=0` — verified and automatic artist records
- `GET /api/v1/artists/{artist_id}` — artist identity, administrator biography, job status
- `GET /api/v1/artists/{artist_id}/gallery` — up to 50 saved images with signed links
- `GET /api/v1/artists/{artist_id}/information` — cached biography, rankings, tags, similar artists and source dates; missing data is queued once for background collection
- `POST /api/admin/artists/{artist_id}/information/refresh` — administrator-triggered priority refresh
- `DELETE /api/admin/artists/{artist_id}/information` — administrator-only deletion of stored metadata; images and manual biography stay intact

Additional admin endpoints: `GET /api/admin/queue?limit=40&offset=0` returns the active scrape and ordered pending queue; `GET /api/admin/completed?query=&limit=50&offset=0` returns scraped artists with current-identity images or a successful collection job. Admin WebUI endpoints handle scanning, identity pinning, credentials and collection queues. The API remains independent of WASP until a future explicit WASP update enables it.

Keep the service behind a private network or authenticated HTTPS reverse proxy. Image links can expire and require refreshing the gallery JSON manifest.

## HTML-based Artist Information Bank (v0.1.5)

In Portainer > Stacks > BioScrapper > Environment variables, no Last.fm key is needed; leave `BIOSCRAPPER_DOWNLOAD_HOST` unchanged. Both Compose files retain the same download mount and require no Last.fm API key. Pull and redeploy the updated image after changing variables.

BioScrapper uses the public Last.fm HTML pages `/music/Artist`, `/+tracks`, `/+tags`, and `/+similar`. Results are saved as **four independent records per verified artist identity** in `/download/state/bioscrapper.sqlite3`. Successful sections have no automatic expiry and are not overwritten unless the administrator explicitly selects **Refresh information**. Read requests return stored data immediately and queue missing sections in the background; repeated requests deduplicate waiting jobs. A provider outage cannot erase saved sections. The image gallery is stored separately and remains unaffected by metadata deletion.

The Artists editor now displays Biography & identity, Last.fm-ranked Popular tracks, Tags, and Similar artists beneath the identity controls, immediately to the left of the picture gallery. Each saved section includes a source link and retrieval date. Existing artists collected in earlier versions can be backfilled simply by opening their editor (without an API key), or by using Refresh information. No upstream API key is used.

**WASP is unchanged:** It must still be updated separately to match these Last.fm rankings against playable HIVE tracks, retain HIVE play counts, and enable the multi-image popup only for BioScrapper-scanned artists. The API is ready for that later work.

The database migration is additive, including queue type fields and the new `artist_information` table. Preserve the same mounted `/download` folder, and back up `/download/state` before upgrades. Do not run multiple container replicas against the same SQLite files.

### Scraping behavior

The metadata collector uses the existing image-provider's restricted HTML request pipeline. It reads the public Last.fm artist overview, top-track chart, tag list and similar-artist page with BeautifulSoup. There is **no `LASTFM_API_KEY` environment variable**. The read API presented in the WebUI still uses BioScrapper's own, separate credentials. A 403/429, robots denial, missing selector or invalid response will not erase previous stored artist information; check the Overview error and queue if collection cannot proceed.


## v0.1.5a Last.fm tag tile compatibility

Last.fm may render artist tags as cover-art tiles rather than `.tag-list` rows. The fixed parser recognizes `/tag/` links in either layout and can save names without visible link text. No new environment variables or mounts are needed. Existing tags and other information remain stored. To retry a previously missing section, open the artist editor and use **Refresh information**; a queued on-demand information request also fetches missing tags without overwriting successful sections. If the page returns HTTP 403/429 or an unfamiliar layout, the information job reports an error rather than persisting an empty tag list.


## v0.1.6 public gallery and account

- Public landing page: `/`, API docs tab accessible without login.
- Public saved-gallery index: `/api/public/artists?query=&limit=30&offset=0` (max 60 per page). Only artists with locally saved images are listed; the full WASP index remains protected.
- Public gallery details: `/api/public/artists/{id}`. Returns up to 50 time-limited image URLs.
- Admin sign-in: `/api/login` JSON `{ "username": "admin", "password": "..." }`. Older credentials default to username `admin` without changing password or read API key.
- Admin username: `GET /api/admin/account`, `PUT /api/admin/username` JSON `{ "current_password": "...", "new_username": "..." }`. Requires a bearer admin session, revokes all sessions on change, supports 3–32 characters starting with a letter.
- Admin password: unchanged `PUT /api/admin/password` endpoint, now behind a collapsed form.
- The persistent `/download/state/credentials.json` holds the admin username and password hash. Keep `/download` mounted during upgrades.


## v0.1.7 public profile routing

The public artist archive exposes only artists with locally saved current-identity images. Clicking a card opens `/#artist/ARTIST_ID`. Clicking a saved tag filters the archive at `/#tag/URL_ENCODED_TAG` (backed by `GET /api/public/artists?tag=...`). Similar artist names link only if a scraped artist matches exactly and unambiguously. No API key or automatic collection is exposed to public browsers. The public metadata response is read-only and derived from the same persistent `/download/state/bioscrapper.sqlite3` database as the admin panel.

## v0.1.8 Identity registry and metadata fallbacks

- `MAX_CATALOGUE_RECORDINGS`: maximum MusicBrainz recording metadata records fetched for one manually selected identity; defaults to 1000 and accepts 100–2000. Deezer top tracks are limited to 100 per identity and are not a complete discography.
- `METADATA_CONTACT`: optional contact URL or email in MusicBrainz API User-Agent; default `https://github.com/KNDPZ/BioScrapper`. No Last.fm API key is needed.
- External fallback sources: Last.fm HTML (only for explicitly pinned or MBID-verifiable identities), MusicBrainz artist and recordings JSON, identity-linked English Wikipedia summaries, verified Wikidata entity descriptions, and Deezer artist top/related tracks. The existing WASP player and its own metadata providers are not changed.
- `artist_identities`, `identity_information`, `identity_recordings`, `track_identity_matches` and `wasp_track_evidence` tables are added without altering earlier artist/photo/credentials tables.
- Artist identity changes and approved per-track assignments are stored permanently under `/download/state` (not in MP3 tags). Back up this directory before deploying the new Docker image.
- WASP public `/api/tracks` typically lacks ISRC and Deezer track IDs; title/album results stay review-only. Future WASP builds can supply verified metadata IDs through BioScrapper's read-only resolver.
- Existing volume and Portainer stack variable `BIOSCRAPPER_DOWNLOAD_HOST` are unchanged; both YAML files still use it.
