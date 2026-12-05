"""Thin clients for external services. Each one degrades to empty results when not configured."""
from __future__ import annotations

import hashlib
import logging
import secrets
import time
from typing import Optional

import httpx
import yaml

from .config import Settings
from .matching import parse_duration
from .models import Track, make_id

log = logging.getLogger("gateway.clients")


# ------------------------------------------------------------------ Navidrome (Subsonic API)
class Navidrome:
    API_VERSION = "1.16.1"

    def __init__(self, s: Settings, http: httpx.AsyncClient):
        self.s, self.http = s, http

    def _auth(self) -> dict:
        salt = secrets.token_hex(6)
        token = hashlib.md5((self.s.navidrome_password + salt).encode()).hexdigest()
        return {"u": self.s.navidrome_user, "t": token, "s": salt, "v": self.API_VERSION, "c": "larpify", "f": "json"}

    def url(self, endpoint: str, **params) -> str:
        q = httpx.QueryParams({**self._auth(), **params})
        return f"{self.s.navidrome_url}/rest/{endpoint}?{q}"

    async def call(self, endpoint: str, **params) -> dict:
        r = await self.http.get(f"{self.s.navidrome_url}/rest/{endpoint}", params={**self._auth(), **params})
        r.raise_for_status()
        body = r.json()["subsonic-response"]
        if body.get("status") != "ok":
            raise RuntimeError(f"Navidrome {endpoint}: {body.get('error')}")
        return body

    def to_track(self, song: dict) -> Track:
        return Track(id=make_id("library", song["id"]), title=song.get("title", ""), artist=song.get("artist", ""),
                     album=song.get("album", ""), duration=int(song.get("duration") or 0),
                     art_url=f"/art/{song['coverArt']}" if song.get("coverArt") else "",
                     source="library", mbid=song.get("musicBrainzId") or None)

    async def search(self, q: str, limit: int = 20) -> list[Track]:
        body = await self.call("search3.view", query=q, songCount=limit, albumCount=0, artistCount=0)
        return [self.to_track(s) for s in body.get("searchResult3", {}).get("song", [])]

    async def get_song(self, song_id: str) -> Optional[Track]:
        try:
            return self.to_track((await self.call("getSong.view", id=song_id))["song"])
        except Exception:
            return None

    def to_album(self, a: dict) -> dict:
        return {"id": a["id"], "name": a.get("name", ""), "artist": a.get("artist", ""), "year": a.get("year"),
                "song_count": a.get("songCount", 0), "art_url": f"/art/{a['coverArt']}" if a.get("coverArt") else ""}

    async def albums(self, kind: str, size: int, offset: int) -> list[dict]:
        body = await self.call("getAlbumList2.view", type=kind, size=size, offset=offset)
        return [self.to_album(a) for a in body.get("albumList2", {}).get("album", [])]

    async def album(self, album_id: str) -> tuple[dict, list[Track]]:
        a = (await self.call("getAlbum.view", id=album_id))["album"]
        return self.to_album(a), [self.to_track(s) for s in a.get("song", [])]

    async def start_scan(self) -> None:
        await self.call("startScan.view")

    async def ping(self) -> bool:
        try:
            await self.call("ping.view")
            return True
        except Exception:
            return False


# ------------------------------------------------------------------ ytm-recs (laptop, port 4610; see ENDPOINTS.md)
def recs_track(item: dict) -> Optional[Track]:
    """ytm-recs track {video_id, title, artists[], album, duration_s, thumbnail_url} -> Track."""
    vid = item.get("video_id")
    if not vid:
        return None
    return Track(id=make_id("remote", vid), title=item.get("title", ""), artist=", ".join(item.get("artists") or []),
                 album=item.get("album") or "", duration=int(item.get("duration_s") or 0),
                 art_url=item.get("thumbnail_url") or "", source="remote", video_id=vid)


def as_match_candidate(item: dict) -> dict:
    """Shape a ytm-recs track like a ytmusicapi result so matching.best_match can score it."""
    return {"videoId": item.get("video_id"), "title": item.get("title", ""),
            "artists": [{"name": a} for a in item.get("artists") or []],
            "duration_seconds": item.get("duration_s") or 0, "videoType": ""}


class RecsError(RuntimeError):
    pass


class YtmRecs:
    def __init__(self, s: Settings, http: httpx.AsyncClient):
        self.s, self.http = s, http

    async def _req(self, method: str, path: str, **kw):
        r = await self.http.request(method, f"{self.s.recs_url}{path}", **kw)
        if r.status_code >= 400:
            try:
                err = r.json().get("error", {})
                msg = f"{err.get('code', r.status_code)}: {err.get('message', '')}"
            except Exception:
                msg = f"HTTP {r.status_code}"
            raise RecsError(f"ytm-recs {path}: {msg}")
        return r.json()

    async def health(self) -> bool:
        try:
            return bool((await self._req("GET", "/health")).get("ok"))
        except Exception:
            return False

    async def search_raw(self, q: str, n: int = 20) -> list[dict]:
        return await self._req("GET", "/search", params={"q": q, "filter": "songs", "n": n})

    async def search(self, q: str, n: int = 20) -> list[Track]:
        return [t for t in map(recs_track, await self.search_raw(q, n)) if t]

    async def radio(self, video_id: str, n: int = 25) -> tuple[str, list[Track]]:
        """(session_id, tracks). Since 2026-12-04 the server queues these tracks + the seed for download itself."""
        d = await self._req("GET", "/radio", params={"video_id": video_id, "n": n}, timeout=60)
        return d.get("session_id") or "", [t for t in map(recs_track, d.get("tracks") or []) if t and t.video_id != video_id]

    async def mixes(self) -> list[dict]:
        return await self._req("GET", "/mixes", timeout=60)

    async def mix(self, name: str, n: int = 100) -> list[Track]:
        d = await self._req("GET", f"/mixes/{name}", params={"n": n}, timeout=60)
        return [t for t in map(recs_track, d.get("tracks") or []) if t]

    async def played(self, video_id: str, seconds: int, duration: int, artists: list[str]) -> None:
        await self._req("POST", "/played", json={"video_id": video_id, "seconds_played": seconds,
                                                 "duration_s": duration or None, "artists": artists})

    async def rate(self, video_id: str, rating: str) -> None:
        await self._req("POST", "/rate", json={"video_id": video_id, "rating": rating})

    async def library_path(self, video_id: str) -> Optional[str]:
        r = await self.http.get(f"{self.s.recs_url}/library/track/{video_id}")
        return r.json().get("path") if r.status_code == 200 else None

    async def download(self, video_id: str, priority: str = "now") -> dict:
        """One song. priority "now" = served before every other queued song (server default for 1 song)."""
        return await self._req("POST", "/download", json={"video_id": video_id, "priority": priority})

    async def download_queue(self, video_ids: list[str], priority: str = "normal") -> dict:
        """One job that downloads the songs one after another, in this order. Keep long lists "normal"."""
        return await self._req("POST", "/download/queue", json={"video_ids": video_ids, "priority": priority})

    async def jobs(self) -> list[dict]:
        return await self._req("GET", "/downloads")

    async def job(self, job_id: str) -> dict:
        return await self._req("GET", f"/downloads/{job_id}")


# ------------------------------------------------------------------ ListenBrainz
LB = "https://api.listenbrainz.org/1"


def jspf_tracks(playlist: dict) -> list[dict]:
    """JSPF playlist -> [{title, artist, album, duration, mbid}] (shape verified on /1/playlist/<id> 2026-12-04)."""
    out = []
    for t in playlist.get("track") or []:
        ident = t.get("identifier") or []
        ident = ident if isinstance(ident, list) else [ident]
        mbid = next((i.rsplit("/", 1)[-1] for i in ident if "/recording/" in i), None)
        out.append({"title": t.get("title", ""), "artist": t.get("creator", ""), "album": t.get("album", ""),
                    "duration": int((t.get("duration") or 0) / 1000), "mbid": mbid})
    return out


class ListenBrainz:
    def __init__(self, s: Settings, http: httpx.AsyncClient):
        self.s, self.http = s, http

    @property
    def enabled(self) -> bool:
        return bool(self.s.listenbrainz_token)

    def _h(self) -> dict:
        return {"Authorization": f"Token {self.s.listenbrainz_token}"}

    async def submit_listen(self, t: Track, listened_at: int, duration_ms: int) -> None:
        if not self.enabled:
            return
        info = {"duration_ms": duration_ms, "media_player": "Larpify", "submission_client": "larpify-gateway"}
        if t.mbid:
            info["recording_mbid"] = t.mbid
        if t.video_id:
            info["origin_url"] = f"https://music.youtube.com/watch?v={t.video_id}"
        meta = {"artist_name": t.artist, "track_name": t.title, "additional_info": info}
        if t.album:
            meta["release_name"] = t.album
        body = {"listen_type": "single", "payload": [{"listened_at": listened_at, "track_metadata": meta}]}
        r = await self.http.post(f"{LB}/submit-listens", json=body, headers=self._h())
        r.raise_for_status()

    async def radio(self, artist: str) -> list[dict]:
        """LB Radio. Endpoint verified to exist (401 without token); response shape UNVERIFIED -> parsed defensively."""
        if not self.enabled:
            return []
        r = await self.http.get(f"{LB}/explore/lb-radio", params={"prompt": f"artist:({artist})", "mode": "easy"},
                                headers=self._h())
        if r.status_code != 200:
            log.warning("LB radio HTTP %s", r.status_code)
            return []
        body = r.json()
        pl = body.get("payload", {}).get("jspf", {}).get("playlist") or body.get("playlist") or {}
        return jspf_tracks(pl)

    async def created_for(self, kinds=("daily-jams", "weekly-exploration")) -> list[dict]:
        if not (self.enabled and self.s.listenbrainz_user):
            return []
        r = await self.http.get(f"{LB}/user/{self.s.listenbrainz_user}/playlists/createdfor", params={"count": 10},
                                headers=self._h())
        r.raise_for_status()
        out = []
        for p in r.json().get("playlists", []):
            pl = p["playlist"]
            ext = pl.get("extension", {}).get("https://musicbrainz.org/doc/jspf#playlist", {})
            patch = ext.get("additional_metadata", {}).get("algorithm_metadata", {}).get("source_patch", "")
            if patch in kinds:
                full = await self.http.get(f"{LB}/playlist/{pl['identifier'].rsplit('/', 1)[-1]}", headers=self._h())
                if full.status_code == 200:
                    out += jspf_tracks(full.json()["playlist"])
        return out


# ------------------------------------------------------------------ Last.fm
class LastFm:
    def __init__(self, s: Settings, http: httpx.AsyncClient):
        self.s, self.http = s, http

    async def similar(self, artist: str, title: str, limit: int = 30) -> list[dict]:
        if not self.s.lastfm_api_key:
            return []
        r = await self.http.get("https://ws.audioscrobbler.com/2.0/", params={
            "method": "track.getsimilar", "artist": artist, "track": title, "api_key": self.s.lastfm_api_key,
            "format": "json", "limit": limit, "autocorrect": 1})
        if r.status_code != 200:
            return []
        out = []
        for t in r.json().get("similartracks", {}).get("track", []):
            out.append({"title": t.get("name", ""), "artist": (t.get("artist") or {}).get("name", ""),
                        "album": "", "duration": int(t.get("duration") or 0), "mbid": t.get("mbid") or None,
                        "match": float(t.get("match") or 0)})
        return out


# ------------------------------------------------------------------ LRCLIB lyrics (verified 2026-12-04: /api/get -> syncedLyrics, plainLyrics)
LRCLIB = "https://lrclib.net/api"
# LRCLIB asks clients to identify themselves (app, version, link) -> ~90 req/min instead of ~45.
LRCLIB_UA = "Larpify/0.1.0 (https://github.com/TheLarpCorp/Larp-Client)"


def parse_lyricsfile(text: str) -> Optional[list[dict]]:
    """LRCLIB Lyricsfile YAML (lines[].{text,start_ms,end_ms,words[].{text,start_ms}}, verified live 2026-12-05)
    -> [{start, end, text, words: [{start, end, text}]}] in seconds, or None when it has no word timings.
    A word ends where the next one starts (the last one at the line's end)."""
    try:
        doc = yaml.safe_load(text or "") or {}
    except yaml.YAMLError:
        return None
    out = []
    for ln in doc.get("lines") or []:
        words = [w for w in (ln.get("words") or []) if isinstance(w, dict) and w.get("start_ms") is not None]
        if not words or ln.get("start_ms") is None:
            continue
        line_end = ln.get("end_ms") or words[-1]["start_ms"] + 1000
        ws = []
        for i, w in enumerate(words):
            end = w.get("end_ms") or (words[i + 1]["start_ms"] if i + 1 < len(words) else line_end)
            ws.append({"start": w["start_ms"] / 1000, "end": max(end, w["start_ms"]) / 1000, "text": str(w.get("text", ""))})
        out.append({"start": ln["start_ms"] / 1000, "end": line_end / 1000, "text": str(ln.get("text", "")), "words": ws})
    return out or None


def pick_word_synced(records: list[dict], duration: int) -> Optional[dict]:
    """First search result with word timings whose length matches the song (LRCLIB's own rule: within 2 s)."""
    for r in records:
        if r.get("hasWordSync") and r.get("lyricsfile") and (not duration or abs((r.get("duration") or 0) - duration) <= 2):
            return r
    return None


async def lrclib_get(http: httpx.AsyncClient, t: Track) -> dict:
    """{synced, plain, karaoke}. karaoke = word-timed lines when LRCLIB has them (hasWordSync), else null."""
    h = {"User-Agent": LRCLIB_UA}
    artist = t.artist.split(",")[0].strip()
    params = {"artist_name": artist, "track_name": t.title}
    if t.album:
        params["album_name"] = t.album
    if t.duration:
        params["duration"] = t.duration
    r = await http.get(f"{LRCLIB}/get", params=params, headers=h)
    if r.status_code == 404 and "album_name" in params:      # album naming differs a lot between sources
        params.pop("album_name")
        r = await http.get(f"{LRCLIB}/get", params=params, headers=h)
    d = r.json() if r.status_code == 200 else {}
    karaoke = parse_lyricsfile(d.get("lyricsfile", "")) if d.get("hasWordSync") else None
    if karaoke is None and not d.get("instrumental"):
        # the best line-synced record often isn't the word-synced one: look for a word-synced copy of the same song
        s = await http.get(f"{LRCLIB}/search", params={"track_name": t.title, "artist_name": artist}, headers=h)
        if s.status_code == 200:
            best = pick_word_synced(s.json(), t.duration)
            if best:
                karaoke = parse_lyricsfile(best["lyricsfile"])
                d = d or best
    return {"synced": d.get("syncedLyrics"), "plain": d.get("plainLyrics"), "karaoke": karaoke}


def now() -> int:
    return int(time.time())
