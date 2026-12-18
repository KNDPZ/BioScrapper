# BioScrapper API — v0.1.7

Base URL: `http://YOUR_SERVER_IP:8787` or your configured reverse-proxy address.

## Public, read-only gallery endpoints

- `GET /health`: service status and version.
- `GET /api/public/artists?query=Hatsune&limit=30&offset=0`: saved-gallery artist listing only. Case-insensitive search. Limit 1–60, default 30. Response: `{ "items": [{ "id": "...", "name": "...", "image_count": 7, "cover_url": "..." }], "total": 1, "limit": 30, "offset": 0 }`.
- `GET /api/public/artists/{artist_id}`: saved-gallery details only. Returns `{ "id": "...", "name": "...", "count": 7, "items": [{ "url": "...", "source_url": "..." }] }`. Signed image links expire automatically; saved image files do not.

These endpoints **do not** reveal the complete WASP artist catalogue, administrator account data, or API credentials. Only artists with saved gallery images for the current verified identity are visible. There is no public signup or write API.

## Protected read API (WASP and other trusted server integrations)

Supply `X-API-Key: YOUR_PRIVATE_API_KEY` on the server side. Obtain the key from Dashboard → API Access. Do not put a private key into client-side JavaScript or public URLs.

```http
GET /api/v1/artists?query=System%20of%20a%20Down&limit=50&offset=0
X-API-Key: YOUR_PRIVATE_API_KEY

GET /api/v1/artists/{artist_id}
X-API-Key: YOUR_PRIVATE_API_KEY

GET /api/v1/artists/{artist_id}/information?enqueue=false
X-API-Key: YOUR_PRIVATE_API_KEY

GET /api/v1/artists/{artist_id}/gallery
X-API-Key: YOUR_PRIVATE_API_KEY
```

The information response includes cached biography, popular tracks, tags, similar artists, source provenance and missing sections. Set `enqueue=true` to queue missing information in the background; the request does not scrape synchronously. The gallery returns up to 50 time-limited image URLs.

PowerShell example:

```powershell
$base = "http://YOUR_SERVER_IP:8787"
$key = "YOUR_PRIVATE_API_KEY"
Invoke-RestMethod -Uri "$base/api/v1/artists?query=Hatsune" -Headers @{ 'X-API-Key' = $key }
```

Public endpoints require no headers:

```powershell
Invoke-RestMethod -Uri "http://YOUR_SERVER_IP:8787/api/public/artists?query=Hatsune"
```

## Administrator endpoints (not public)

`POST /api/login` with JSON `{"username":"admin","password":"YOUR_CURRENT_PASSWORD"}` returns a bearer session. `GET /api/admin/account` returns current username. `PUT /api/admin/username` with JSON `{"current_password":"...","new_username":"..."}` changes username and revokes sessions. `PUT /api/admin/password` with `{"old_password":"...","new_password":"..."}` retains prior behavior. No account registration is available.

Never expose the admin session or read API key publicly. The initial administrator username is `admin` for both new and upgraded installations; previous password hashes and keys persist in `/download/state/credentials.json`.


## Public profile and tag browsing (v0.1.7)

No authentication is needed for these read-only public endpoints. The archive never includes artists discovered from WASP without saved images for the current verified identity.

```http
GET /api/public/artists?tag=Vocaloid&query=&limit=30&offset=0
GET /api/public/artists/{artist_id}
```

`tag` is an optional **exact, case-insensitive** filter against already-cached artist tags; `query` still filters names. The artist detail response includes the existing `id`, `name`, `count`, and signed `items` gallery URLs plus `information` and `similar_artists`:

```json
{
  "id": "ARTIST_ID",
  "name": "Example artist",
  "count": 3,
  "items": [{"url": "https://YOUR_SERVER/media/...", "source_url": "https://www.last.fm/..."}],
  "information": {
    "sections": {
      "biography": {"data": {"content": "...", "listeners": 100}, "source_url": "https://www.last.fm/...", "fetched_at": 1730000000},
      "popular_tracks": {"data": [{"rank": 1, "name": "Example track", "playcount": 1000}], "source_url": "https://www.last.fm/...", "fetched_at": 1730000000},
      "tags": {"data": [{"name": "rock"}], "source_url": "https://www.last.fm/...", "fetched_at": 1730000000},
      "similar_artists": {"data": [{"name": "Another artist"}], "source_url": "https://www.last.fm/...", "fetched_at": 1730000000}
    },
    "missing": [],
    "manual_biography": "",
    "manual_biography_source": ""
  },
  "similar_artists": [{"name": "Another artist", "artist_id": null}]
}
```

`similar_artists[].artist_id` is only populated when a unique matching artist already has saved images. A `null` value means no public profile link is available. These endpoints **never enqueue collection jobs**; the protected information API remains the supported way for WASP to request missing data. Signed media URLs can expire even though images are retained on disk.
