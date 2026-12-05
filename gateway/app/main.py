"""Larpify Gateway: runs on the main PC, one API over the laptop's Navidrome + ytm-recs."""
from __future__ import annotations

import asyncio
import logging
from contextlib import asynccontextmanager
from typing import Optional

import httpx
from fastapi import FastAPI, HTTPException, Query, Request
from fastapi.responses import JSONResponse, Response, StreamingResponse
from pydantic import BaseModel
from starlette.background import BackgroundTask

from . import config
from .clients import LastFm, ListenBrainz, Navidrome, YtmRecs, lrclib_get
from .db import DB
from .health import HealthChecker
from .library_link import EventBus, LibraryLink
from .matching import track_key
from .models import Track, parse_id
from .recs import Recommender
from .rules import is_skip, should_scrobble

log = logging.getLogger("gateway")


class TrackOut(BaseModel):
    id: str
    title: str
    artist: str
    album: str = ""
    duration: int = 0
    art_url: str = ""
    source: str
    video_id: Optional[str] = None
    mbid: Optional[str] = None


class ProgressIn(BaseModel):
    id: str
    position_ms: int
    duration_ms: int




class State:
    """Everything the endpoints share; built in lifespan()."""
    lyrics_cache: dict = {}


S = State()


@asynccontextmanager
async def lifespan(app: FastAPI):
    s = config.load()
    S.s = s
    S.http = httpx.AsyncClient(timeout=httpx.Timeout(15, read=60), follow_redirects=True)
    S.db = DB(s.db_path)
    S.bus = EventBus()
    S.nd = Navidrome(s, S.http)
    S.recs = YtmRecs(s, S.http)
    S.lb = ListenBrainz(s, S.http)
    S.rec = Recommender(s, S.db, S.nd, S.recs, S.lb, LastFm(s, S.http))
    S.link = LibraryLink(s, S.db, S.recs, S.nd, S.bus)
    S.rec.on_radio = S.link.register_radio
    S.queue: list[Track] = []
    S.health = HealthChecker(s.navidrome_url, s.navidrome_user, s.navidrome_password, s.recs_url)
    log.info("gateway up on %s:%s: navidrome=%s (user %s, password %s) ytm-recs=%s recs=%s listenbrainz=%s lastfm=%s",
             s.host, s.port, s.navidrome_url, s.navidrome_user, "set" if s.navidrome_password else "MISSING",
             s.recs_url, s.recs_source, "on" if s.listenbrainz_token else "off", "on" if s.lastfm_api_key else "off")
    S.health.start()
    yield
    await S.health.stop()
    await S.http.aclose()


app = FastAPI(title="Larpify Gateway", version="2.0.0", lifespan=lifespan,
              description="Runs on the main PC. Library from the laptop's Navidrome; search, recommendations and "
                          "downloads from the laptop's ytm-recs. Remote songs are downloaded into the laptop library "
                          "before they play.")


async def _track(track_id: str) -> Track:
    try:
        source, raw = parse_id(track_id)
    except ValueError as e:
        raise HTTPException(400, str(e))
    t = S.db.get_track(track_id)
    if t:
        return t
    if source == "library":
        t = await S.nd.get_song(raw)
        if t:
            S.db.save_tracks([t])
            return t
        raise HTTPException(404, f"unknown track {track_id}")
    t = Track(id=track_id, title=raw, artist="", source="remote", video_id=raw)
    S.db.save_tracks([t])
    return t


async def _video_id(t: Track) -> Optional[str]:
    """YouTube id of any track (library songs: the one they were downloaded from, else the best search match)."""
    if t.video_id:
        return t.video_id
    known = S.db.video_for_lib(t.id[4:])
    if known:
        return known
    try:
        m = await S.rec.resolver.youtube(t.title, t.artist, t.duration)
    except Exception:
        return None
    return m.video_id if m else None


# ------------------------------------------------------------------ health
@app.get("/health")
async def health() -> dict:
    """Answers instantly from the background check (re-run every 15 s, 5 s timeout, own connection).
    `navidrome` / `ytm_recs` stay booleans for the desktop app; details: {ok, url, error, age_s}."""
    h = S.health
    return {"ok": True, "navidrome": h.navidrome.ok, "ytm_recs": h.ytm_recs.ok, "recs_source": S.s.recs_source,
            "listenbrainz": S.lb.enabled, "deps": {"navidrome": h.navidrome.to_api(), "ytm_recs": h.ytm_recs.to_api()}}


# ------------------------------------------------------------------ search
@app.get("/search", response_model=list[TrackOut])
async def search(q: str = Query(..., min_length=1), limit: int = Query(20, ge=1, le=50)):
    lib, rem = await asyncio.gather(S.nd.search(q, limit), S.recs.search(q, limit), return_exceptions=True)
    if isinstance(lib, Exception):
        log.warning("library search failed: %s", lib)
        lib = []
    if isinstance(rem, Exception):
        log.warning("ytm-recs search failed: %s", rem)
        rem = []
    have = {track_key(t.artist, t.title) for t in lib}
    have_vids = {v for v in (S.db.video_for_lib(t.id[4:]) for t in lib) if v}
    rem = [t for t in rem if t.video_id not in have_vids and track_key(t.artist, t.title) not in have]
    out = lib[:limit] + rem[:limit]
    S.db.save_tracks(out)
    return [t.to_api() for t in out]


# ------------------------------------------------------------------ streaming (always from Navidrome)
PASS_HEADERS = ("content-type", "content-length", "content-range", "accept-ranges", "last-modified", "etag")


@app.get("/stream/{track_id}")
async def stream(track_id: str, request: Request):
    t = await _track(track_id)
    if t.source == "library":
        lib_id = t.id[4:]
    else:
        try:
            lib_id = await S.link.wait(t)       # laptop downloads it first (seconds to ~a minute)
        except Exception as e:
            raise HTTPException(502, f"could not get {t.title!r} into the library: {e}")
    headers = {"Range": request.headers["range"]} if "range" in request.headers else {}
    req = S.http.build_request("GET", S.nd.url("stream.view", id=lib_id, format="raw"), headers=headers)
    r = await S.http.send(req, stream=True)
    if r.status_code >= 400:
        await r.aclose()
        raise HTTPException(502, f"Navidrome stream returned {r.status_code}")
    hdrs = {k: v for k, v in r.headers.items() if k.lower() in PASS_HEADERS}
    return StreamingResponse(r.aiter_raw(), status_code=r.status_code, headers=hdrs,
                             background=BackgroundTask(r.aclose))


@app.get("/art/{cover_id}")
async def art(cover_id: str, size: int = 300):
    r = await S.http.get(S.nd.url("getCoverArt.view", id=cover_id, size=size))
    if r.status_code != 200:
        raise HTTPException(404)
    return StreamingResponse(iter([r.content]), media_type=r.headers.get("content-type", "image/jpeg"))


# ------------------------------------------------------------------ queue / recommendations
@app.get("/queue/next", response_model=list[TrackOut])
async def queue_next(after: str, n: int = Query(5, ge=1, le=25)):
    seed = await _track(after)
    exclude = {track_key(x.artist, x.title) for x in S.queue}
    q = await S.rec.next(seed, n, exclude)
    S.queue = q
    return [t.to_api() for t in q]


async def _send_played(play) -> None:
    """Tell ytm-recs how long the previous song played (it treats < 30 s as a skip)."""
    t = S.db.get_track(play["track_id"])
    if not t:
        return
    vid = await _video_id(t)
    if not vid:
        return
    try:
        await S.recs.played(vid, int((play["position_ms"] or 0) / 1000), t.duration,
                            [a.strip() for a in t.artist.split(",") if a.strip()])
    except Exception as e:
        log.warning("ytm-recs /played failed: %s", e)


# ------------------------------------------------------------------ progress / likes / skips
@app.post("/progress")
async def progress(p: ProgressIn) -> dict:
    t = await _track(p.id)
    play = S.db.current_play(t.id)
    if play is None:
        prev = S.db.latest_play()
        if prev and prev["track_id"] != t.id:
            if not prev["scrobbled"] and is_skip(prev["position_ms"]) and (prev["duration_ms"] or 0) > 30_000:
                S.db.update_play(prev["id"], skipped=1)       # moved on before 30 s
            asyncio.create_task(_send_played(prev))
        play_id = S.db.start_play(t, p.position_ms, p.duration_ms)
        play = S.db.q("SELECT * FROM plays WHERE id=?", (play_id,))[0]
    actions = {"scrobbled": False}
    S.db.update_play(play["id"], position_ms=p.position_ms, duration_ms=p.duration_ms)
    if not play["scrobbled"] and should_scrobble(p.position_ms, p.duration_ms):
        S.db.update_play(play["id"], scrobbled=1)
        actions["scrobbled"] = True
        try:
            await S.lb.submit_listen(t, int(play["started_at"]), p.duration_ms)
        except Exception as e:
            log.warning("ListenBrainz submit failed: %s", e)
    return actions


@app.post("/like/{track_id}")
async def like(track_id: str) -> dict:
    """Saved locally and sent to YouTube Music as a like (ytm-recs /rate: changes the real YTM account)."""
    t = await _track(track_id)
    S.db.like(t)
    vid = await _video_id(t)
    synced = False
    if vid:
        try:
            await S.recs.rate(vid, "like")
            synced = True
        except Exception as e:
            log.warning("ytm-recs /rate failed: %s", e)
    return {"liked": True, "youtube_music": synced}


@app.post("/skip/{track_id}")
async def skip(track_id: str) -> dict:
    t = await _track(track_id)
    play = S.db.current_play(t.id, within_s=600)
    recorded = bool(play and is_skip(play["position_ms"]))
    if recorded:
        S.db.update_play(play["id"], skipped=1)
    return {"skip_recorded": recorded}


@app.post("/wrong/{track_id}", response_model=Optional[TrackOut])
async def wrong(track_id: str):
    """This YouTube match is the wrong song: ban it for this title/artist and return the next best match (or null).
    A copy already downloaded to the laptop stays there (ytm-recs has no delete endpoint)."""
    t = await _track(track_id)
    if t.source != "remote":
        raise HTTPException(400, "only remote (yt:) tracks can be marked wrong")
    S.db.ban(track_key(t.artist, t.title), t.video_id)
    S.db.forget_video(t.video_id)
    S.link.links.pop(t.video_id, None)
    S.queue = [x for x in S.queue if x.id != t.id]
    repl = await S.rec.resolver.youtube(t.title, t.artist, t.duration)
    if repl:
        S.db.save_tracks([repl])
        return repl.to_api()
    return None


# ------------------------------------------------------------------ library browse / home / mixes / lyrics
ALBUM_SORTS = ("newest", "recent", "frequent", "alphabeticalByName", "alphabeticalByArtist", "random", "starred")


@app.get("/library/albums")
async def library_albums(sort: str = "newest", size: int = Query(60, ge=1, le=500), offset: int = 0) -> list[dict]:
    if sort not in ALBUM_SORTS:
        raise HTTPException(400, f"sort must be one of {ALBUM_SORTS}")
    try:
        return await S.nd.albums(sort, size, offset)
    except Exception as e:
        raise HTTPException(502, f"Navidrome: {e}")


@app.get("/library/album/{album_id}")
async def library_album(album_id: str) -> dict:
    try:
        album, tracks = await S.nd.album(album_id)
    except Exception as e:
        raise HTTPException(502, f"Navidrome: {e}")
    S.db.save_tracks(tracks)
    return {**album, "tracks": [t.to_api() for t in tracks]}


@app.get("/home")
async def home() -> dict:
    """recent + liked (this PC's history) and YouTube Music mixes (from ytm-recs)."""
    def tracks(sql: str) -> list[dict]:
        out = []
        for r in S.db.q(sql):
            t = S.db.get_track(r["track_id"])
            if t:
                out.append(t.to_api())
        return out
    recent = tracks("SELECT track_id, MAX(started_at) t FROM plays GROUP BY key ORDER BY t DESC LIMIT 20")
    liked = tracks("SELECT track_id FROM likes ORDER BY at DESC LIMIT 50")
    try:
        mixes = [{"name": m["name"], "art_url": m.get("thumbnail_url") or ""} for m in await S.recs.mixes()]
    except Exception as e:
        log.warning("ytm-recs /mixes failed: %s", e)
        mixes = []
    return {"recent": recent, "liked": liked, "mixes": mixes}


@app.get("/mix/{name}", response_model=list[TrackOut])
async def mix(name: str, n: int = Query(50, ge=1, le=200)):
    try:
        tracks = await S.recs.mix(name, n)
    except Exception as e:
        raise HTTPException(502, str(e))
    S.db.save_tracks(tracks)
    return [t.to_api() for t in tracks]


@app.get("/lyrics/{track_id}")
async def lyrics(track_id: str) -> dict:
    if track_id in S.lyrics_cache:                     # LRCLIB rate limits: ask once per song per run
        return S.lyrics_cache[track_id]
    t = await _track(track_id)
    try:
        res = await lrclib_get(S.http, t)
    except Exception as e:
        log.warning("LRCLIB failed: %s", e)
        return {"synced": None, "plain": None, "karaoke": None}
    if len(S.lyrics_cache) > 300:
        S.lyrics_cache.clear()
    S.lyrics_cache[track_id] = res
    return res


# ------------------------------------------------------------------ events
@app.get("/events")
async def events():
    return StreamingResponse(S.bus.stream(), media_type="text/event-stream",
                             headers={"Cache-Control": "no-cache", "X-Accel-Buffering": "no"})


@app.get("/downloads")
async def downloads() -> list[dict]:
    return [l.to_api() for l in S.link.links.values()]


class PrefetchIn(BaseModel):
    ids: list[str]


@app.post("/prefetch")
async def prefetch(p: PrefetchIn) -> dict:
    """The app's play queue / up-next list, in play order. Every remote song that is not yet in the library or in a
    laptop download job is sent as ONE ytm-recs /download/queue job (radio songs are already queued by the server)."""
    tracks = []
    for tid in p.ids[:200]:
        try:
            tracks.append(await _track(tid))
        except HTTPException:
            pass
    try:
        jobs = await S.link.queue(tracks)
    except Exception as e:
        raise HTTPException(502, f"ytm-recs /download/queue failed: {e}")
    return {"job_ids": jobs}


@app.post("/retry/{track_id}")
async def retry(track_id: str) -> dict:
    """A failed laptop download: try once more (POST /download {video_id}); no automatic retry loop."""
    t = await _track(track_id)
    if t.source != "remote":
        raise HTTPException(400, "only remote (yt:) tracks are downloaded")
    return (await S.link.retry(t)).to_api()


MP3_TIMEOUT_S = 340  # ytm-recs may download the song first: up to 5 minutes


@app.get("/mp3/{track_id}")
async def mp3(track_id: str):
    """The MP3 from ytm-recs GET /downloadsong?video_id= (headers passed through). Errors: {error:{code,message}}.
    Any song: library songs use the YouTube id they came from, else the best YouTube Music match."""
    t = await _track(track_id)
    vid = await _video_id(t)
    if not vid:
        return JSONResponse({"error": {"code": "NO_MATCH", "message": "No YouTube Music match found for this song."}}, 404)
    try:
        r = await S.http.get(f"{S.s.recs_url}/downloadsong", params={"video_id": vid}, timeout=MP3_TIMEOUT_S)
    except httpx.HTTPError as e:
        return JSONResponse({"error": {"code": "UPSTREAM_UNREACHABLE", "message": f"ytm-recs: {e!r}"}}, 502)
    if r.status_code != 200:
        try:
            body = r.json()
            body["error"]["message"]
        except Exception:
            body = {"error": {"code": f"HTTP_{r.status_code}", "message": r.text[:300] or f"HTTP {r.status_code}"}}
        return JSONResponse(body, r.status_code)
    headers = {k: v for k, v in r.headers.items() if k.lower() == "content-disposition"}
    return Response(r.content, media_type=r.headers.get("content-type", "audio/mpeg"), headers=headers)


def run() -> None:
    import uvicorn
    s = config.load()
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(name)s: %(message)s")
    uvicorn.run(app, host=s.host, port=s.port, log_level="info")


if __name__ == "__main__":
    run()
