# BioScrapper release notes

## v0.1.1 — Change Administrator Password

- Adds a dedicated change-password form to the **Connections & Settings** WebUI tab.
- Requires current password, a new password (at least 12 characters), and matching confirmation.
- Shows clear validation errors, rejects reusing the existing password, and signs out all admin sessions after a successful update.
- Keeps persistent credentials and the existing API key, artist database, settings, and images unchanged.
- Corrects the WebUI login error message so an incorrect password is not incorrectly described as an expired session.
- Adds endpoint and UI smoke tests for password rotation, failed changes, session invalidation, and persistent state.

Compatibility: Update directly from v0.1.0. No database migration, WASP modification, or Portainer stack changes required. Existing `/download` storage must remain mounted.

## v0.1.0 — Independent Artist Information Bank

Initial standalone Docker and Portainer release.

- Automatically discovers a WASP service on the Docker host at port 8080.
- Validates WASP version/catalogue markers before retrieving read-only artist metadata.
- Streams a large catalogue with bounded parser memory and reuses the revision to avoid duplicate downloads.
- Creates a persistent artist list with local song counts and background collection jobs.
- Saves up to 50 gallery photos per artist, preserving original JPEG, PNG, WebP, and GIF formats when available.
- Runs one collection job at a time, rate-limits requests, honors robots policies and access denials.
- Provides a dark WebUI to search WASP artists, pin the correct external identity, preview saved images, and change the WASP URL.
- Stores data in a user-configurable `/download` Docker bind mount with 20 GB default safety cap.
- Exposes authenticated `/api/v1/artists` endpoints and expiring image links for future WASP integration.
- Adds test-and-publish GitHub Actions workflow for multi-platform GHCR images.
- Does not modify WASP, its database, music files, scanner, or playback.

Notes: Source website markup and access permissions may change; collection failures remain isolated from WASP. Full Docker deployment and live source collection require real-host verification.
