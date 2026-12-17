# BioScrapper

An independent, self-hosted artist information bank with a WebUI, persistent gallery collection, and REST API. Designed to run alongside WASP without modifying WASP.

## Features

- Detects an existing WASP installation at the Docker host's port `8080`.
- WebUI can override the WASP server URL and trigger a fresh read-only scan.
- Discovers unique artists from the WASP public catalogue once per revision; does **not** rescan audio folders.
- Queues artist gallery collection automatically; stores at most **50 images per artist** by default.
- Runs one collection job at a time with rate limits; respects access denials and robots policies.
- Stores image files, metadata, and the SQLite database beneath a dedicated `/download` mount.
- Search artists, correct an automatically matched identity, and pin an exact gallery URL.
- Provides an authenticated JSON API and signed links for retrieved images.
- Includes a GitHub Actions workflow that builds a multi-platform image on a push to `main`.

## Quick start

1. Create a repository named `BioScrapper` in your GitHub account and upload this folder's contents to its root.
2. Push to `main`. The included workflow tests and publishes `ghcr.io/kndpz/bioscrapper:latest` if successful.
3. Make the resulting package **Public** in the repository owner's GitHub Packages settings, or authenticate Portainer to GHCR.
4. In Portainer, create a stack using `PORTAINER-STACK.yml` or `docker-compose.yml`. Change the host-side `/DATA/AppData/bioscrapper/download` path to your desired drive/folder.
5. Ensure this host folder is writable by container **UID/GID 10001**, and deploy the stack.
6. Visit `http://YOUR_DOCKER_IP:8787`. The auto-generated first-run password appears once in the container logs. Optionally set `BIOSCRAPPER_ADMIN_PASSWORD` before first boot.
7. After signing in, open **Connections & Settings → Administrator password** to change the generated password. Enter the current password, a new password of at least 12 characters, and confirmation; the app signs out all admin sessions when saved.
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

- The first release collects artist image galleries and supports administrator-written biographies. It does not yet automatically import complete multi-source biographies, lineups, or events.
- WASP has no dedicated public artist-list endpoint in the examined stable source. Discovering artists requires one large read-only catalogue request per revision.
- An ambiguous WASP artist name must be manually matched to the correct artist identity in BioScrapper.
- No live external-source access or Docker build was possible in the authoring environment; review CI results and test on your own installation.

## Updating from v0.1.0 to v0.1.1

This update adds the password-change form; it is compatible with the existing `/download/state/credentials.json`, SQLite database, image gallery, and API key.

1. Back up your Portainer stack and `/download/state` data before updating.
2. Replace the source files in your BioScrapper GitHub repository with the contents of the v0.1.1 full package, or apply the changed files from the v0.1.1 patch package. Preserve the existing bind mount.
3. Push to `main` to trigger GitHub Actions. Verify the build succeeds and a newer `ghcr.io/kndpz/bioscrapper:latest` is published.
4. In Portainer, open the BioScrapper stack and use **Pull latest image** / **Re-deploy** (without removing the host-mounted data).
5. Open **Connections & Settings → Administrator password** and change the password. Reauthenticate.

**Do not delete** the host-mapped `/download` folder. The `BIOSCRAPPER_ADMIN_PASSWORD` environment variable only controls initialization if credentials do not exist; changing that variable on an existing installation does not rotate the password.
