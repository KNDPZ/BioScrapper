# BioScrapper v0.1.8 — deployment verification

1. Confirm GitHub Actions publishes `ghcr.io/kndpz/bioscrapper:latest` after the v0.1.8 commit.
2. Portainer: **Re-pull image and redeploy**, retaining the **same persistent `/download` mount** and `BIOSCRAPPER_DOWNLOAD_HOST`. Do not prune or recreate the data volume.
3. Visit `GET http://YOUR_SERVER_IP:8787/health`; confirm `{"status":"ok","app":"BioScrapper","version":"0.1.8"}`.
4. Confirm public scraped-artist profiles, pictures, galleries, tag browsing, and read-only API docs still work; login and administrator account settings remain available.
5. Log in as the existing administrator. Under **Artists**, choose Kyla or Leo, expand **Artist identity registry**, and search verified MusicBrainz/Deezer candidates.
6. Register separate identities for each real performer using **exact verified MBID or Deezer artist ID**. Never use only a shared name for identity assignment.
7. Click **Collect catalogue**; check the prioritized queue and completed job before expecting results. Metadata collection is on-demand, not a full automatic upstream crawl.
8. Look up example Deezer track ID `3997559611` and/or ISRC `EEHU32600841`. Compare the resulting provider credits and manually verify the correct musician before assignment.
9. Run a normal WASP discovery scan if necessary. **Review WASP tracks** shows available title/album metadata from WASP's public `/api/tracks`; absent embedded provider identifiers may mean **suggested**, not **verified** matches.
10. Verify `GET /api/v1/artists/{artist_id}/identities` plus `/api/v1/identities/{identity_id}/information` and `/catalogue` using the **existing BioScrapper read API key**; verify the `/resolve` endpoint never changes WASP data.
11. Simulate a provider outage: stored Last.fm metadata, images, saved catalogues and approved assignments must still be readable. Existing WASP fallback metadata and playback remain unaffected.
12. Confirm v0.1.8 in the WebUI footer and `/health`. If the older UI persists, verify image re-pull and hard-refresh with Ctrl+Shift+R.

**Verification scope:** 53 automated Python/API tests and JS syntax checks passed in the authoring environment. Source HTTP calls, GitHub Actions image build, live Docker/Portainer deployment and real-browser interaction on your installation still need verification. No WASP source code is changed by this update.
