"""Recommendation orchestration: gather candidates from sources, resolve them to playable tracks, apply session rules."""
from __future__ import annotations

import asyncio
import logging
import random
import time
from typing import Optional

from .matching import best_match, normalize, track_key
from .models import Track
from .rules import Candidate, build_queue, filter_candidates, merge_candidates

log = logging.getLogger("gateway.recs")
RESOLVE_LIMIT = 15        # metadata-only candidates resolved per request (bounds latency)


class Resolver:
    """Metadata -> playable Track: library first, else best YouTube match (respecting 'wrong song' bans)."""

    def __init__(self, db, navidrome, recs):
        self.db, self.nd, self.recs = db, navidrome, recs

    async def in_library(self, title: str, artist: str, video_id: Optional[str] = None) -> Optional[Track]:
        if video_id:
            lib = self.db.lib_for_video(video_id)
            t = self.db.get_track(f"lib:{lib}") if lib else None
            if t:
                return t
        try:
            hits = await self.nd.search(f"{artist} {normalize(title)}", limit=5)
        except Exception:
            return None
        key = track_key(artist, title)
        return next((h for h in hits if track_key(h.artist, h.title) == key), None)

    async def youtube(self, title: str, artist: str, duration: int) -> Optional[Track]:
        from .clients import as_match_candidate, recs_track
        raw = await self.recs.search_raw(f"{artist} {title}", n=10)
        by_id = {r.get("video_id"): r for r in raw}
        m = best_match(title, artist, duration, [as_match_candidate(r) for r in raw],
                       banned=self.db.banned(track_key(artist, title)))
        return recs_track(by_id[m["videoId"]]) if m else None

    async def resolve(self, item: dict) -> Optional[Track]:
        t = await self.in_library(item["title"], item["artist"])
        if t:
            return t
        try:
            t = await self.youtube(item["title"], item["artist"], item.get("duration") or 0)
        except Exception as e:
            log.warning("YT resolve failed for %s - %s: %s", item["artist"], item["title"], e)
            return None
        if t and item.get("mbid"):
            t.mbid = item["mbid"]
        return t


class Recommender:
    def __init__(self, settings, db, navidrome, recs, lb, lastfm):
        self.s, self.db, self.nd, self.recs, self.lb, self.lfm = settings, db, navidrome, recs, lb, lastfm
        self.resolver = Resolver(db, navidrome, recs)
        self.rng = random.Random()
        self.on_radio = None   # callback(session_id, seed_video_id, tracks), set by main

    async def _seed_video(self, seed: Track) -> Optional[str]:
        if seed.video_id:
            return seed.video_id
        if seed.source == "library":
            known = self.db.video_for_lib(seed.id[4:])
            if known:
                return known
        t = await self.resolver.youtube(seed.title, seed.artist, seed.duration)
        return t.video_id if t else None

    async def _from_ytmusic(self, seed: Track) -> list[Candidate]:
        vid = await self._seed_video(seed)
        if not vid:
            return []
        session, tracks = await self.recs.radio(vid, n=30)
        if self.on_radio and session:
            self.on_radio(session, vid, tracks)      # the laptop is already downloading these
        n = len(tracks) or 1
        # Prefer the library copy of radio songs when it exists
        lib = await asyncio.gather(*(self.resolver.in_library(t.title, t.artist, t.video_id) for t in tracks[:20]))
        out = []
        for i, t in enumerate(tracks):
            l = lib[i] if i < len(lib) else None
            out.append(Candidate(l or t, 1.0 - i / n))
        return out

    async def _from_metadata(self, seed: Track) -> list[Candidate]:
        items: list[tuple[dict, float]] = []
        results = await asyncio.gather(self.lfm.similar(seed.artist, seed.title), self.lb.radio(seed.artist),
                                       self.lb.created_for(), return_exceptions=True)
        for name, res, weight in zip(("lastfm", "lb-radio", "lb-playlists"), results, (0.9, 0.8, 0.5)):
            if isinstance(res, Exception):
                log.warning("%s failed: %s", name, res)
                continue
            n = len(res) or 1
            items += [(it, weight * (1 - i / n)) for i, it in enumerate(res)]
        items.sort(key=lambda x: -x[1])
        items = items[:RESOLVE_LIMIT]
        tracks = await asyncio.gather(*(self.resolver.resolve(it) for it, _ in items))
        return [Candidate(t, sc) for t, (_, sc) in zip(tracks, items) if t]

    async def next(self, seed: Track, n: int, exclude: set[str]) -> list[Track]:
        mode = self.s.recs_source
        cands: list[Candidate] = []
        if mode in ("ytmusic", "mixed"):
            try:
                cands += await self._from_ytmusic(seed)
            except Exception as e:
                log.warning("ytmusic radio failed: %s", e)
        if mode == "listenbrainz" or (mode == "mixed") or not cands:   # fallback when ytmusic gave nothing
            cands += await self._from_metadata(seed)
        cands = merge_candidates(cands)
        cands = filter_candidates(cands, now=time.time(), last_played=self.db.last_played(),
                                  skip_stats=self.db.skip_stats(),
                                  exclude_keys=exclude | {track_key(seed.artist, seed.title)})
        queue = build_queue(cands, n, prev_artist=seed.artist, rng=self.rng)
        self.db.save_tracks(queue)
        return queue
