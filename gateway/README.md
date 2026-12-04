# Larpify Gateway (v2, runs on the main PC)

FastAPI on 127.0.0.1:4600. The desktop app starts it in the background. It combines the laptop's Navidrome (library and streaming) with ytm-recs (YouTube Music search, radio, mixes and downloads); see ../ENDPOINTS.md. Spec: [openapi.json](openapi.json), or `http://127.0.0.1:4600/docs`.

```powershell
.\install-local.ps1                         # -> %USERPROFILE%\Larpify\gateway (venv, config.toml; asks for the Navidrome password)
python -m venv .venv; .venv\Scripts\pip install -r requirements.txt pytest==9.2.0; .venv\Scripts\python -m pytest -q
.venv\Scripts\python export_openapi.py      # regenerate openapi.json
```

| | |
|---|---|
| `/stream/yt:<id>` | ytm-recs `/library/track` → if missing, `/download` and poll the job → find the file in Navidrome (artist folder + file name) → proxy Navidrome `stream.view` with Range. The mapping is kept in SQLite, so a second play starts immediately. |
| `/queue/next` | ytm-recs `/radio` (or ListenBrainz/Last.fm when configured), resolved library-first, then the session rules in `app/rules.py` |
| `/progress` | at 30 s or 40 %, starts laptop downloads for the next 2 remote songs; at 50 % or 4 min, ListenBrainz scrobble; when the next song starts, ytm-recs `/played` gets the previous song's play time |
| `/like` | local plus YouTube Music like via ytm-recs `/rate` |
| `/events` | SSE `download` {id, status: queued, downloading, indexing, ready or error} |
