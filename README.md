<p align="center"><img src="larpify_logo.svg" width="96" alt="Larpify"></p>

# Larpify

A personal music player for your home network. Your library lives on a server laptop; a Windows desktop app plays it
anywhere on the LAN. Songs you don't own yet are found on YouTube Music, downloaded **to the laptop's library** first,
then streamed, so nothing is stored on the PC you listen on.

- Home, Playlists, Albums, Artists, search across your library and YouTube Music
- Endless radio: recommendations keep the queue full
- Karaoke lyrics (word-by-word, from [LRCLIB](https://lrclib.net)), falling back to line-synced or plain lyrics
- Likes sync to YouTube Music
- **Download MP3** of any song, with title, artist, album and cover tags
- Discord Rich Presence with a live progress bar and the lyric line being sung
- Media keys and the Windows media overlay, gapless playback (mpv)

<p align="center"><img src="docs/screenshots/home.png" alt="Home" width="900"></p>

## Screenshots

| Playlist | Albums |
|---|---|
| <img src="docs/screenshots/playlist.png" alt="Playlist" width="440"> | <img src="docs/screenshots/albums.png" alt="Albums" width="440"> |
| **Search** | |
| <img src="docs/screenshots/search.png" alt="Search" width="440"> | |

## How it fits together

```
 Desktop app (Tauri)  ──►  Gateway (127.0.0.1:4600, this PC)  ──►  Server laptop on the LAN
   plays audio via mpv        search, queue, radio, lyrics          Navidrome :4533  (your library)
                                                                      ytm-recs  :4610  (YouTube Music search,
                                                                                        radio, downloads)
```

The desktop app only talks to the Gateway. The Gateway talks to the laptop. The app starts and stops the Gateway
for you in the background.

## Requirements

**Server laptop** (same network): Navidrome and ytm-recs running and reachable. Lidarr / Prowlarr / Deluge are optional.
The server side lives in the separate [Larp-Server](https://github.com/TheLarpCorp/Larp-Server) repo.

**This PC (Windows 10/11):**
- Python 3.12+ — `winget install Python.Python.3.12`
- To build the app yourself: Node 20+, Rust (`x86_64-pc-windows-gnu` toolchain) with MinGW gcc

## Setup

### 1. Configure secrets

Copy the template and fill it in. `.env.local` is git-ignored; never commit it.

```powershell
Copy-Item .env.example .env.local
notepad .env.local
```

| Key | What |
|---|---|
| `LARPIFY_LAN_HOST` | The server laptop's LAN IP. Navidrome and ytm-recs URLs are derived from it. |
| `NAVIDROME_USER` / `NAVIDROME_PASSWORD` | Your Navidrome login |
| `NAVIDROME_URL`, `YTM_RECS_URL` | Optional overrides (default `http://<LAN_HOST>:4533` / `:4610`) |
| `DISCORD_APP_ID` | Discord application id for Rich Presence (read at **build** time; empty = off) |
| `LISTENBRAINZ_*`, `LASTFM_API_KEY` | Optional |

### 2. Install the Gateway

```powershell
powershell -ExecutionPolicy Bypass -File gateway\install-local.ps1
```

This installs it to `%USERPROFILE%\Larpify\gateway` (venv, dependencies, and a copy of your `.env.local`).
Re-run it after pulling changes.

### 3. Install the app

Run the installer: `desktop\src-tauri\target\release\bundle\nsis\Larpify_0.1.0_x64-setup.exe`
(or build it, see below). Open **Larpify**; it starts the Gateway on its own.

## Using it

- **Search** (top bar): your library and YouTube Music together. Double-click or press Enter on a song to play it.
- **Remote songs**: a song from YouTube Music shows as a shimmering skeleton while the laptop downloads it, then plays.
  If a download fails, the row says why and offers **Retry**.
- **Radio**: when the queue runs low, recommendations based on what's playing are added. Upcoming songs are
  downloaded ahead of time.
- **Up next**: the `⋯` button in the top bar switches the right panel between Top Artists and the queue.
- **Song menu** (`⋯` on a row): Play next, Add to queue, Like, Go to artist, **Wrong song** (pick another YouTube match).
- **Lyrics**: open from the player bar. Click a line to jump there.
- **Download MP3** (download icon on the right of the player bar): saves the playing song as an MP3
  (about 245 kbps, tagged with title, artist, album, year, track number and cover). A Save dialog opens in your
  Downloads folder with the file named "Artist - Title.mp3".
  - Songs already in the library are ready in a second. Others are fetched to the laptop first, which takes 10–60 s
    (up to 5 minutes); a "Preparing MP3…" banner shows meanwhile and playback keeps going.
  - Library songs use the YouTube video they came from, otherwise the best YouTube Music match.
  - If it fails, the banner shows the server's reason.
- **Like** (heart in the player bar): saved in Larpify and on YouTube Music.
- **Discord**: your profile shows "Listening to Larpify" with the song, a live progress bar and, for songs with
  synced lyrics, the line being sung ("♪ …") in place of the artist. Long lines wrap onto the next row; the artist
  and album are on the cover's hover text. Discord allows an update only every few seconds, so very short lines can
  be skipped. Paused songs, plain (untimed) lyrics and instrumental parts show the artist.
- **Settings**: Gateway URL (keep `http://127.0.0.1:4600`), status of the Gateway and laptop services.

## Troubleshooting

| Problem | Fix |
|---|---|
| "Can't reach the gateway" | Check Settings → Gateway URL is `http://127.0.0.1:4600` (not a laptop address). Re-run `gateway\install-local.ps1`. |
| "The server laptop isn't answering" | The laptop is off or Navidrome / ytm-recs is stopped. Start them; the app rechecks every 20 s. |
| Remote songs always fail | Look at the error on the row. "Sign in to confirm you're not a bot" means yt-dlp on the laptop needs YouTube cookies. |
| No Discord status | Discord desktop must be running, and the app must have been built with `DISCORD_APP_ID` set. |
| No lyrics | LRCLIB has none for that song. |
| No lyrics on Discord | The song has no synced lyrics on LRCLIB (the Lyrics view shows plain text or nothing). |
| Download MP3 fails | The banner shows the laptop's reason; the bot-check error above applies here too. |

Gateway health: open <http://127.0.0.1:4600/health> in a browser.

## Development

**Gateway**
```powershell
cd gateway
python -m venv .venv
.venv\Scripts\pip install -r requirements-dev.txt
.venv\Scripts\python -m pytest -q
```
API spec: `gateway/openapi.json` (regenerate with `python export_openapi.py`).

**Desktop app**
```powershell
cd desktop
npm ci
powershell -File scripts\fetch-libmpv.ps1
npm test
npm run check
npx tauri dev      # run with hot reload
npx tauri build    # installer in src-tauri\target\release\bundle\nsis\
```
Quit Larpify from the tray before `tauri build`, or the build can't replace the exe.

Stack: Tauri 2 + Svelte 5 + Tailwind 4 (UI), Rust + libmpv (playback), Python FastAPI (Gateway).
