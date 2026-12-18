# BioScrapper v0.1.7 deployment checklist

1. Confirm GitHub Actions publishes `ghcr.io/kndpz/bioscrapper:latest` after the new v0.1.7 commit.
2. Portainer must **re-pull image and redeploy** with the **same persistent `/download` mount**. Do not prune the data volume.
3. `GET http://YOUR_SERVER_IP:8787/health` must return `{"status":"ok","app":"BioScrapper","version":"0.1.7"}`.
4. Public landing page: only scraped artists appear, by photo and name. Clicking one opens a public artist profile with saved information and photo gallery.
5. Gallery modal: verify thumbnail strip appears on a solid dark background, click thumbs/arrows, press left/right/Escape.
6. Tag clicks filter the public scraped-artist index; artists merely discovered from WASP do not appear.
7. Similar-artist clicks link only to unique already-scraped public profiles. Unmatched similar names remain plain text.
8. API Documentation remains visible without signing in. Login, admin password, username and API key are unchanged.
9. A signed media URL expires in seven days, but the saved image remains on the host volume.
10. Test on phone and desktop. If old UI persists, inspect `/health`, verify Portainer re-pulled latest image, and hard-refresh browser cache.

Automated Python/API tests run in GitHub Actions. An offline headless Chromium UI check passed using mock API responses. Real-network Chromium navigation and live Docker/Portainer deployment were not verified in the package-generation environment.
