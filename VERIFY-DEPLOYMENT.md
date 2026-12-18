# BioScrapper v0.1.6 deployment checklist

1. Confirm GitHub Actions publishes `ghcr.io/kndpz/bioscrapper:latest` after the v0.1.6 commit.
2. Portainer: re-pull image and redeploy; preserve the existing `BIOSCRAPPER_DOWNLOAD_HOST` variable and `/download` mount. Avoid pruning services and deleting volumes.
3. GET `http://YOUR_SERVER_IP:8787/health` must return `{"status":"ok","app":"BioScrapper","version":"0.1.6"}`.
4. Visit `/`: the public landing page shows Artists and API Documentation tabs and a top-right Log in button.
5. The public Artists list contains only artists with *saved* current-identity images. An artist known to WASP but not yet scraped must not appear.
6. Open a saved artist gallery: thumbnails and signed media URLs should load without signing in.
7. Open API Documentation: public gallery routes require no key; `/api/v1/*` and `/api/admin/*` remain authenticated. The actual API key must never be shown in the public page.
8. Log in using username `admin` and the EXISTING password. This applies to upgraded databases without usernames.
9. Dashboard → Connections & Settings → Administrator account: username and password forms remain collapsed until their corresponding buttons are clicked.
10. Change username, then verify previous sessions are signed out and the new username plus existing password work. Confirm original API key and downloaded photos remain unchanged.
11. Test a full /api/v1/artists lookup with your stored API key, then check the original collection and queue views in the admin dashboard.

Automated code tests: 41 passed locally; live GitHub image build, Portainer deployment and real browser interaction were not validated here.
