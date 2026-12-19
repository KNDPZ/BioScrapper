## BioScrapper v0.1.8 — Identity-Aware Metadata & Catalogue Bank

BioScrapper now preserves distinct real artists beneath one legacy WASP name, without modifying MP3s, playlists, listening counts, or the running WASP server. Examples are **British Kyla vs Filipino Kyla**, and **Leo Moracchioli vs Korean Leo**.

In the administrator **Artists** editor, expand **Artist identity registry**:

1. Search the artist's real-world identities via MusicBrainz and Deezer, or enter an exact MBID/Deezer artist ID obtained from a track's ISRC/Deezer track ID. The *name alone is not enough*.
2. Save each verified identity with a disambiguation description. Multiple identities may share exactly the same public display name.
3. Select **Collect catalogue**. The manual-priority queue retrieves up to `MAX_CATALOGUE_RECORDINGS` MusicBrainz recordings (default 1,000, maximum 2,000), and up to 100 ranked Deezer tracks for a verified Deezer artist ID. These are *metadata records*, not audio downloads; incomplete provider catalogues are not claimed to be complete discographies.
4. BioScrapper stores recording IDs, ISRCs, album titles and contributor credits in its existing `/download/state/bioscrapper.sqlite3` database. It also attempts verified Last.fm metadata, followed by MusicBrainz tags/facts, identity-linked Wikipedia biography, Wikidata factual details and Deezer popular/similar artist lists. Saved good records survive failures, upgrades, and restarts until deleted manually.
5. Use **Review WASP tracks** after a normal WASP scan to compare stored title/album metadata with candidate identities. The scan now saves a *bounded-memory, on-disk-staged* local track-metadata snapshot in the same SQLite database without reading audio files or rescanning music folders. Ambiguous matches stay suggestions; you can approve or remove individual track assignments manually.

The Deezer example `Do You Mind (Remix)` can be inspected by entering ID `3997559611` or ISRC `EEHU32600841`. The MP3 may contain `TXXX:SOURCEID`, `TSRC`, title, artist credits and a barcode. Existing WASP `/api/tracks` does not expose all embedded identifiers, so current automatic comparisons are often **suggested**, not **verified**. The later WASP update should pass those identifiers from WASP's existing metadata cache where available.

**Future WASP integration contract (not installed in this release):** A WASP deployer without BioScrapper continues to use existing embedded tags, MusicBrainz, Wikidata, Wikipedia/Last.fm and HIVE metadata as before. With BioScrapper configured and reachable, WASP should prefer verified BioScrapper identities and saved information, and fall back to its current providers for missing fields, outages and unresolved names. Do not block or redirect playback based on an unresolved identity. HIVE play counts remain separate from provider popularity rankings.

### Operations & safety

- Only the administrator may register identities, trigger catalogue collection, look up provider credits, approve matches or delete a decision.
- Public visitors see only previously scraped artist photo profiles, exactly as before. They cannot view the complete WASP track snapshot or admin identity registry.
- The BioScrapper read API remains authenticated using the existing key; no new username, password or external API key is required.
- Identity metadata and catalogue collection is **manual/on-demand**, not a new automatic network sweep over thousands of artists. Regular WASP discovery still compares catalogue revisions and only saves its existing public track records.
- Metadata provider requests use fixed HTTPS endpoints, a 1+ second MusicBrainz rate limit, bounded response sizes, and follow no HTTP redirects. Failure cannot delete previously saved data.
- Upgrade by uploading the **full ZIP contents into the GitHub repository root**, verifying GitHub Actions passes, and in Portainer choosing **Re-pull image and redeploy**. Preserve `BIOSCRAPPER_DOWNLOAD_HOST` and `/download`; do not recreate the volume or reset admin credentials. The database migration is additive.
- Neither WASP code nor its stable deployed version is altered by BioScrapper v0.1.8.

# BioScrapper

An independent, self-hosted artist information bank with a WebUI, persistent gallery collection, and REST API. Designed to run alongside WASP without modifying WASP.

## Features

- Detects an existing WASP installation at the Docker host's port `8080`.
- WebUI can override the WASP server URL and trigger a fresh read-only scan.
- Discovers unique artists from the WASP public catalogue once per revision; does **not** rescan audio folders.
- Queues artist gallery collection automatically; stores at most **50 images per artist** by default.
- Stores Last.fm artist biography, top-track rankings, tags, similar artists and verified identities in a durable information bank (through the HTML scraping workflow used by the original gallery collector; no Last.fm API key required).
- **Overview** shows the active artist scrape, catalogue discovery state, and paginated waiting queue.
- **Completed Artists** lists scraped artists, saved photo counts, and links to their galleries.
- Manual **Collect images & information** requests jump to the top of the waiting queue (newest first); in-progress downloads are allowed to finish safely.
- Runs one collection job at a time with rate limits; respects access denials and robots policies.
- Stores image files, metadata, and the SQLite database beneath a dedicated `/download` mount.
- Search artists, correct an automatically matched identity, and pin an exact gallery URL.
- Provides an authenticated JSON API, a scraped-artists-only public profile API, and signed links for retrieved images.
- Includes a GitHub Actions workflow that builds a multi-platform image on a push to `main`.

## Quick start

1. Create a repository named `BioScrapper` in your GitHub account and upload this folder's contents to its root.
2. Push to `main`. The included workflow tests and publishes `ghcr.io/kndpz/bioscrapper:latest` if successful.
3. Make the resulting package **Public** in the repository owner's GitHub Packages settings, or authenticate Portainer to GHCR.
4. No Last.fm API key is needed: metadata is gathered from public artist pages using the supplied scraper approach. In Portainer, create a stack using `PORTAINER-STACK.yml` or `docker-compose.yml`. Set the **stack variable** `BIOSCRAPPER_DOWNLOAD_HOST` to your real host folder, for example `/media/250/BioScrapper`. Both compose files use that variable and default to `/DATA/AppData/bioscrapper/download` when unspecified.
5. Ensure this host folder is writable by container **UID/GID 10001**, and deploy the stack.
6. Visit `http://YOUR_DOCKER_IP:8787`. The auto-generated first-run password appears once in the container logs. Optionally set `BIOSCRAPPER_ADMIN_PASSWORD` before first boot.
7. After signing in, open **Connections & Settings → Administrator account → Change password** to change the generated password. Enter the current password, a new password of at least 12 characters, and confirmation; the app signs out all admin sessions when saved.
8. The server is auto-discovered using `host.docker.internal:8080`, Docker gateway port 8080, or host-network localhost. To change it, use **Connections & Settings** in the WebUI.

For troubleshooting mount permissions, from a Linux/ZimaOS terminal:

```sh
sudo mkdir -p /DATA/AppData/bioscrapper/download
sudo chown -R 10001:10001 /DATA/AppData/bioscrapper/download
```

Replace that example host path with the one you actually choose. Avoid changing ownership on a shared parent directory or an entire drive.

## Direct API use

Get the API key from the WebUI's **API Access** page. Send it in an `X-API-Key` header:

```sh
curl -H 'X-API-Key: YOUR_API_KEY' 'http://YOUR_DOCKER_IP:8787/api/v1/artists?query=Leo'
curl -H 'X-API-Key: YOUR_API_KEY' 'http://YOUR_DOCKER_IP:8787/api/v1/artists/ARTIST_ID'
curl -H 'X-API-Key: YOUR_API_KEY' 'http://YOUR_DOCKER_IP:8787/api/v1/artists/ARTIST_ID/gallery'
curl -H 'X-API-Key: YOUR_API_KEY' 'http://YOUR_DOCKER_IP:8787/api/v1/artists/ARTIST_ID/information'
```

Gallery response URLs are signed and expire after seven days. They serve downloaded images from this Docker app, not from WASP. The API is ready for future WASP integration; **WASP is not modified by this project**.

## Operational design

- Mounted folder: `/download/state/` for SQLite and credentials, `/download/images/ARTIST_ID/` for gallery files.
- Default collection: 50 photos per artist, maximum 20 GB overall and 8 MB per image. Adjust limits via environment or WebUI where offered.
- Automatic metadata scanning: every six hours. A catalogue revision check prevents unnecessary large downloads.
- The collector is sequential and can require substantial time for large catalogues. It does not flood the source with parallel requests.
- Changing an artist identity hides old-identity images from that artist's API; it does not silently erase files.
- One container worker only: avoid scaling replicas against the same SQLite and job files.
- Allow outbound HTTPS from this container for external sources, and inbound TCP 8787 for the local WebUI/API.

## Security & rights

Keep port 8787 private or behind an authenticated HTTPS reverse proxy. Keep your API key and admin password secret. Image files and metadata may have independent copyright and usage restrictions: only collect, store, and serve content where your use is permitted. A reachable page or downloadable file is not by itself permission to redistribute it. The collector does not bypass access controls or rate limits; access restrictions may make the collection unavailable.

## Limitations

- The artist information bank collects supported Last.fm metadata on demand. Verified artist-specific Wikipedia biographies and MusicBrainz/Wikidata facts can now be used as fallbacks, while historical lineup rosters and events are not yet imported.
- WASP has no dedicated public artist-list endpoint in the examined stable source. Discovering artists requires one large read-only catalogue request per revision.
- Artist identity variants with identical names can now be registered separately. Exact IDs can verify matches; uncertain name/title matches require administrator review. WASP itself still groups artists by name until a later WASP update.
- No live external-source access or Docker build was possible in the authoring environment; review CI results and test on your own installation.

## Updating from v0.1.1 to v0.1.2

The new queue information and Completed Artists tab are compatible with the existing `/download` volume, and the `jobs` table is migrated in place at startup. The earlier password-change feature remains available.

1. Back up your Portainer stack and `/download/state` before upgrading.
2. Apply the v0.1.2 update-only package to your existing v0.1.1 Git checkout, or replace the repository with the v0.1.2 full source package.
3. Push the changes to `main`, check GitHub Actions passes, and confirm it published the new image.
4. In Portainer, keep `BIOSCRAPPER_DOWNLOAD_HOST` pointing to the **same host folder** you already use and redeploy with **pull latest image**. Do not prune your mounted data.
5. Confirm **Overview → Current activity / Collection queue** and **Completed Artists** both load.

### Manual priority and automatic queue

A new manual click takes the first **waiting** position. If another artist is clicked manually afterward, it becomes first and the earlier manual request becomes second. Existing automatic jobs remain waiting and are processed after manual requests. Re-clicking an already queued artist moves it forward without making a duplicate. **The in-progress artist download is not aborted**. A manual click for the already running artist does not queue a second copy. This protects partial image downloads.

The collector remains single-threaded and honors external provider cooldown/rate-limit restrictions; when a provider blocks requests, manual items remain queued until the cooldown ends. This release does not modify WASP itself.

**Do not delete** the mounted `/download` folder or its `/download/state` contents. Existing administrator password changes are stored there; changing `BIOSCRAPPER_ADMIN_PASSWORD` in Portainer does not reset an initialized password.

## v0.1.3 — Scraped Artists gallery
Use **Scraped Artists** in the left sidebar to see only artists with locally saved images or a completed scrape. Artist cards show round photos from BioScrapper storage and artist names; cards open the artist editor and photo gallery. Use the search box at the top of the tab to filter by name. Scraped Artists is alphabetical and paginated, with up to 50 cards per page. The normal artist catalogue and automatic/manual collection queue are unchanged.

## v0.1.3a — Update deployment and stale assets

- Ensure the running Docker image is updated. In Portainer > Stacks > BioScrapper (Git), select **Pull and redeploy**, with **Re-pull image and redeploy** enabled. Source uploads on GitHub alone will not update an already-running Docker container.
- Both Compose files now declare `pull_policy: always` so explicit Compose redeploys fetch the current image.
- Browser asset versions match the visible app version; `/health` reports the currently installed version.
- Leave `BIOSCRAPPER_DOWNLOAD_HOST` unchanged and **do not remove your persistent /download data**.
- The full ZIP has files at repository root (no extra BioScrapper parent directory). Extract and upload the root contents; preserve `.github/workflows`.

## v0.1.5 — HTML artist information scraper beside the gallery

BioScrapper now stores independent Last.fm biography/identity, globally ranked top tracks, top tags, and similar artists records with source and retrieval date. They appear beneath the artist identity controls, immediately beside the existing image gallery. Missing sections are collected on demand when an artist editor is opened, when WASP uses the protected information endpoint, or during a new image collection job. Previously collected results are served from the persistent database on repeat requests; no automatic expiry, deletion, or replacement occurs.

Click **Refresh information** to update the saved information as a manual-priority queue item, or **Delete saved information** to clear just the four metadata sections. Deleting does not touch photos, manual biography, password, or settings. A provider error preserves older cached records. No Last.fm API key is required. The *separate BioScrapper read API key* for WASP remains unchanged. Keep `BIOSCRAPPER_DOWNLOAD_HOST` mapped to the original host directory.

For an upgrade from v0.1.3a, upload the full ZIP contents to the GitHub repository root or apply the update-only ZIP to an exact v0.1.3a clone, allow GitHub Actions to complete, then **Re-pull image and redeploy** in Portainer. Verify `/health` reports 0.1.5 and the WebUI footer reads v0.1.5. This release does not modify WASP.

### v0.1.5 upgrade: HTML scraper, no Last.fm API key

- Keep the existing `/download` bind mount unchanged; prior metadata and images are not migrated or deleted.
- Remove the obsolete `LASTFM_API_KEY` Portainer variable if it was set. It is no longer used.
- The original `lastfm-p-dw.py` image-gathering approach is extended using the **existing BioScrapper HTML provider**: BeautifulSoup, same-host restrictions, robots checks, request pacing, no anti-bot bypass.
- Per-artist HTML pages: `/music/Artist`, `/+tracks`, `/+tags`, and `/+similar`. Stored sections remain in SQLite and are never automatically expired or removed.
- The Last.fm website can change its layout. The scraper rejects missing/unknown page structures rather than saving empty metadata; existing stored sections are preserved. Live upstream retrieval must be verified in your own deployment.
- The `X-API-Key` header used by **WASP to access BioScrapper** is still required; it is unrelated to the removed Last.fm upstream API key.


## v0.1.5a — Last.fm artist tags display hotfix

The v0.1.5 HTML parser looked for `.tag-list` elements, while some Last.fm `+tags` pages (including Hatsune Miku) display tags as image tiles. BioScrapper now reads the corresponding `/tag/` links from either tile or legacy list layouts, deduplicates tags, and saves them as the normal permanent `tags` section. Existing images, biographies, popular tracks, similar artists, database, credentials, and cache are untouched. No Last.fm API key is required.

**After upgrading**: In BioScrapper → Artists, open an affected artist and press **Refresh information** to prioritize a retry. Once the job finishes, re-open that artist or reload the page to view the saved tags. The button refreshes the metadata sections but does not delete the gallery. An artist with missing tags can also be queued automatically on a subsequent information request; the manual refresh is faster if the automatic queue is long.

Both Compose files retain `BIOSCRAPPER_DOWNLOAD_HOST` and `pull_policy: always`; pull the new image and redeploy in Portainer using the original `/download` volume. Verify `/health` reports `0.1.5a` and the WebUI footer shows `v0.1.5a`. Only local mock-page tests were possible during packaging; if a particular Last.fm page serves a different layout, review the collection error in Overview.


## v0.1.6 — Public artist archive

The root page `/` is now the public read-only BioScrapper landing page. It shows **only** artists with images already saved for their current verified identity—not the entire WASP catalogue. Browse and search the image gallery and open **API Documentation** for examples. **Log in** at top right to access the admin dashboard with username and password. There is no registration. Existing accounts from previous releases gain the username `admin` without changing their stored password or API key. In Dashboard → Connections & Settings, the *Change username* and *Change password* forms stay collapsed until requested; both require the current password and log out all sessions after successful changes.

Public routes: `GET /api/public/artists?query=&limit=30&offset=0`, `GET /api/public/artists/{id}`. These return only stored-image records and signed image URLs. Existing `/api/v1/artists`, `/api/v1/artists/{id}`, `/api/v1/artists/{id}/gallery`, and `/api/v1/artists/{id}/information` still require `X-API-Key` (or administrator bearer token). NEVER insert your actual API key into public pages.

Deploy by replacing GitHub repository root with the full ZIP contents, then re-pull and redeploy the Docker image in Portainer without changing the `BIOSCRAPPER_DOWNLOAD_HOST` mapping. Verify `/health` reports `0.1.6`; the public page shows the Artist Archive, Documentation, and top-right Log in.


## v0.1.7 — Public artist profiles and thumbnail gallery

The public homepage shows artists already scraped (current-identity images only). Selecting an artist now opens a **full public artist profile** with saved name, manually curated and scraped biography, Last.fm listeners/play counts where available, up to 100 cached top tracks, tags, similar artists and all saved photo thumbnails. No external scraping happens when a visitor views a profile. Missing information is shown as unavailable rather than fetched from the visitor's browser.

Selecting a photo (or **View photo gallery**) opens the dark fullscreen gallery with side arrows, keyboard navigation and a **solid bottom thumbnail strip**. The image area behind the photo remains subdued. The same viewer works in the admin panel.

Tags are clickable and filter the public archive to **only already-scraped artists** with an exact, case-insensitive match in their saved tag data. Similar artists link to public profiles only if a unique exact name matches an artist whose images are saved for the current identity. Uncollected/ambiguous similar artists remain unlinked. URL routes `#artist/ARTIST_ID` and `#tag/TAG_NAME` are shareable.

Public routes:

```http
GET /api/public/artists?query=&tag=Vocaloid&limit=30&offset=0
GET /api/public/artists/{artist_id}
```

The public artist detail now includes `information.sections`, `information.missing`, `information.manual_biography`, `similar_artists` (each with nullable `artist_id`), and the existing image gallery fields. Private `/api/v1` calls remain API-key protected. Metadata and images remain in the same `/download` volume.

Upgrade: upload the complete v0.1.7 ZIP's **contents to the GitHub repository root**, verify GitHub Actions succeeds, then choose **Re-pull image and redeploy** in Portainer, preserving `BIOSCRAPPER_DOWNLOAD_HOST` and the existing `/download` mount. Verify `/health` shows `0.1.7`.
