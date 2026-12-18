# BioScrapper v0.1.5 deployment verification

1. GitHub Actions test and build jobs succeed and a new `ghcr.io/kndpz/bioscrapper:latest` is published.
2. Portainer > Stacks > BioScrapper > Environment variables: `BIOSCRAPPER_DOWNLOAD_HOST` still maps to your original data. Remove obsolete `LASTFM_API_KEY`, since HTML collection needs no upstream key.
3. Portainer: explicitly **Re-pull image and redeploy**; leave Prune services disabled and retain `/download`.
4. Open `http://YOUR_SERVER_IP:8787/health`: expect `"version":"0.1.5"`.
5. Hard refresh with Ctrl+Shift+R; WebUI footer must show v0.1.5.
6. Select an artist: under identity fields, check Artist information bank (biography, popular, tags, similar); pictures remain to the right.
7. Missing data is queued; watch Overview > Collection queue; after completion, the editor should show saved sections. Test a verified artist such as System of a Down and inspect the source links.
8. Repeat lookup: saved sections return immediately without contacting Last.fm again. Manual Refresh fetches newer data; Delete removes only metadata.
9. Confirm existing password, settings, photos and gallery still work. The WASP server is not changed by this package.

Local automated unit tests passed, but this package has not been built by your CI or deployed to your Portainer here.

10. If any HTML section is missing, check the Overview collection error; upstream Last.fm page layouts/robots may have changed. A failed section must **not** replace an earlier saved section. A live page scrape was not testable in the authoring environment.
