# Larpify — personal LAN music streaming

**Read HANDOFF.md first**: current status, debugging history, and next steps.

## Architecture (as built, 2026-12-04; ENDPOINTS.md is the source of truth for the laptop)
Server laptop at LARPIFY_LAN_HOST from `.env.local` (secrets live there, git-ignored; template `.env.example`) (set up by hand, not by server\install.ps1): media in `D:\media`, Navidrome :4533, **ytm-recs :4610**
(YouTube Music search/radio/mixes/downloads into the library, signed in), Lidarr :8686, Prowlarr :9697, Deluge web :8113.
Main PC: **Gateway** (Python, FastAPI) on 127.0.0.1:4600, installed by `gateway\install-local.ps1` into `%USERPROFILE%\Larpify\gateway`
(NOT AppData: this Claude session's writes to AppData\Local are redirected) and started/stopped in the background by the desktop app.
Desktop app (Tauri 2, `desktop\`) plays everything from Navidrome through the Gateway. A remote song is first downloaded on the
laptop by ytm-recs (user's choice: nothing is stored on the main PC), then mapped to its Navidrome id and streamed.

## Ports
Main PC: Gateway 127.0.0.1:4600 · Laptop: Navidrome 4533 · ytm-recs 4610 · Lidarr 8686 · Prowlarr 9697 · Deluge web 8113

## Folder layout (one NTFS volume, so imports are hardlinks)
```
C:\media\data\{torrents\music, slskd\complete, slskd\incomplete, ondemand\cache, music}
C:\media\config\<app>, config\secrets.json
C:\media\apps\<app>, C:\media\logs
```
Repo: `server\` (Phase 1 installer, superseded on the laptop), `gateway\` (Phase 2, runs on the main PC), `desktop\` (Phase 3). The laptop folder layout above is the original plan; the real one is in ENDPOINTS.md.

## API contract (Gateway v2; gateway/openapi.json is authoritative)
GET /health · /search?q=&limit= · /stream/{id} (Range; remote ids wait for the laptop download) · /art/{coverId} · /queue/next?after=&n=
POST /progress {id, position_ms, duration_ms} · /like/{id} (also likes on YouTube Music) · /skip/{id} · /wrong/{id}
GET /library/albums?sort= · /library/album/{id} · /home (recent, liked, YTM mixes) · /mix/{name} · /lyrics/{id} (LRCLIB) · /events (SSE: download) · /downloads
POST /prefetch {ids[]} (app's play order -> one ytm-recs /download/queue job) · /retry/{id} (one manual POST /download)
Ids: `lib:<navidrome id>` | `yt:<videoId>`. Track: {id, title, artist, album, duration, art_url, source: "library"|"remote", video_id?, mbid?}

## Desktop dev commands
`cd desktop; npm ci; powershell -File scriptsetch-libmpv.ps1; npm test; npm run check; npx tauri dev; npx tauri build`
Toolchain: Rust x86_64-pc-windows-gnu + MinGW gcc (no MSVC on this PC). reqwest uses native-tls (rustls pulls aws-lc-sys, needs cmake/nasm).

## Gateway dev commands
`cd gateway; python -m venv .venv; .venv\Scripts\pip install -r requirements-dev.txt; .venv\Scripts\python -m pytest -q`
Run: `$env:LARPIFY_GATEWAY_CONFIG='...\config.toml'; .venv\Scripts\python -m app.main`. Regenerate the spec: `python export_openapi.py`.

## Verified facts (2026-12-04)
- Servarr: `https://{lidarr|prowlarr}.servarr.com/v1/update/{branch}/updatefile?os=windows&runtime=netcore&arch=x64`. The Lidarr `plugins` artifact returns 404; `develop` 3.2.1 works.
- Lidarr plugin install: POST /api/v1/command {name:"InstallPlugin", githubUrl} (InstallPluginCommand.cs on develop and plugins).
- Navidrome: POST /auth/createAdmin, /ping. slskd yml keys: web.authentication.api_keys.<name>.{key,role,cidr}, soulseek.{username,password,listen_port}, directories.{incomplete,downloads}.
- winget IDs: yt-dlp.yt-dlp, Gyan.FFmpeg, NSSM.NSSM, Python.Python.3.12, DelugeTeam.Deluge, AcoustID.Chromaprint, DenoLand.Deno (yt-dlp JS runtime).
- ytmusicapi 1.12.4: search(filter="songs") -> videoId, title, artists[], album{}, duration_seconds, videoType (ATV = Topic audio); get_watch_playlist(videoId, radio=True) -> tracks[] with `length`, `thumbnail`.
- ListenBrainz: /1/explore/lb-radio requires a token (response shape UNVERIFIED); /1/user/{u}/playlists/createdfor + /1/playlist/{id} return JSPF (source_patch daily-jams / weekly-exploration).

## Rules
- Pin every dependency version. State exact build/run commands.
- Never invent APIs, endpoints, config keys, URLs or package IDs. Verify them, or mark them UNVERIFIED and gate them behind a check with a helpful error.
- Never claim something works unless it was run. After each phase report: files written, what was run and the result, what is untested, and the shortest manual check.
- Ask at most one question per phase.
- Small, testable steps; pure functions for parsing, matching, scoring.
- Installer is idempotent, fails loudly, and stops a service that fails its health check.
- ytm-recs (live 2026-12-04): track {video_id, title, artists[], album, duration_s, thumbnail_url}. Jobs: state queued|running|finished;
  items[] {video_id (may be swapped for the official song), title, artists, album, track_number, state queued|downloading|importing|done|skipped|failed, path, navidrome_id, error}.
  Ready = done OR skipped with navidrome_id (skipped items are complete since the 2026-12-04 server fix); the Gateway never searches Navidrome.
  Job priority "now"|"normal" (request field on /download and /download/queue, returned in every job). Gateway: clicked/streamed song -> "now";
  /prefetch sends the first 2 of the play order "now", the rest "normal"; radio jobs are "normal". A "now" job queued > 60 s is logged.
  Seen 2026-12-04: YouTube answered yt-dlp with "Sign in to confirm you're not a bot" (laptop needs cookies); downloads fail until fixed.
- Navidrome song `path` is a tidied virtual path ("Daft Punk/Homework/07 - x.opus" for folder "Homework (1997)"): match on artist folder + file name.
- libmpv2 7.0.1 + shinchiro mpv-dev (libmpv-2.dll, libmpv.dll.a); souvlaki 0.9.3 needs the HWND on Windows.
