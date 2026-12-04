"""Remote song -> laptop library through ytm-recs download jobs (server API of 2026-12-04, with priorities).

ytm-recs downloads on the laptop and reports, per item, state queued|downloading|importing|done|skipped|failed and
`navidrome_id` once Navidrome has imported the file ("skipped" = already in the library, always complete).
The Gateway never searches Navidrome: a done/skipped item's navidrome_id is the song.
Jobs have priority "now" | "normal": songs the user clicks go out as "now" (served before anything else queued);
bulk up-next lists and radio go as "normal". Nothing is stored on the main PC; playback always comes from Navidrome."""
from __future__ import annotations

import asyncio
import json
import logging
import time
from dataclasses import dataclass, field
from typing import AsyncIterator, Optional

from .models import Track

log = logging.getLogger("gateway.library_link")
POLL_S = 2.0                 # poll GET /downloads/{job} every 2 s until state == "finished"
NOW_STUCK_S = 60.0           # a "now" job still queued after this is logged (not resubmitted)
RADIO_JOB_WAIT_S = 10.0      # how long to look for the job /radio created
NOW_AHEAD = 2                # current song + next one go out as "now"; the rest of the list as "normal"


# ------------------------------------------------------------------ pure helpers
def map_items(items: list[dict], requested: list[str]) -> dict[str, dict]:
    """requested video id -> job item. Items match by video_id; ytm-recs may swap a music video for the official
    song (different video_id), so leftover items are paired with leftover requested ids in order."""
    out: dict[str, dict] = {}
    left: list[dict] = []
    req = set(requested)
    for it in items:
        vid = it.get("video_id")
        if vid in req and vid not in out:
            out[vid] = it
        else:
            left.append(it)
    rest = [r for r in requested if r not in out]
    for r, it in zip(rest, left):
        out[r] = it
    return out


def link_status(item: dict) -> str:
    """Job item -> Gateway status: queued | downloading | importing | ready | error.
    done and skipped are the same (playable) when navidrome_id is set; without it the item's error is shown."""
    st = item.get("state") or "queued"
    if st in ("done", "skipped"):
        return "ready" if item.get("navidrome_id") else "error"
    if st == "failed":
        return "error"
    return st if st in ("queued", "downloading", "importing") else "queued"


def item_error(item: dict) -> str:
    """Error text to show: only for failed items, or done/skipped items without a navidrome_id."""
    st = item.get("state")
    if st == "failed":
        return item.get("error") or "download failed"
    if st in ("done", "skipped") and not item.get("navidrome_id"):
        return item.get("error") or "Navidrome did not import this song"
    return ""


def split_priority(video_ids: list[str], ahead: int = NOW_AHEAD) -> tuple[list[str], list[str]]:
    """Play-order list -> ("now" part, "normal" part). Only the first `ahead` songs may be "now", so a long list
    never blocks the user's clicks."""
    return video_ids[:ahead], video_ids[ahead:]


# ------------------------------------------------------------------ events
class EventBus:
    """Fan-out for /events (server-sent events)."""

    def __init__(self):
        self.subs: set[asyncio.Queue] = set()

    def publish(self, event: str, data: dict) -> None:
        for q in list(self.subs):
            if q.qsize() < 500:
                q.put_nowait((event, data))

    async def stream(self) -> AsyncIterator[str]:
        q: asyncio.Queue = asyncio.Queue()
        self.subs.add(q)
        try:
            yield ": connected\n\n"
            while True:
                try:
                    event, data = await asyncio.wait_for(q.get(), timeout=15)
                    yield f"event: {event}\ndata: {json.dumps(data)}\n\n"
                except asyncio.TimeoutError:
                    yield ": keepalive\n\n"
        finally:
            self.subs.discard(q)


# ------------------------------------------------------------------ links
@dataclass
class Link:
    video_id: str
    status: str = "queued"          # queued | downloading | importing | ready | error
    lib_id: Optional[str] = None
    error: str = ""
    job_id: str = ""                # "" = no job yet, "radio" = claimed by a radio job not found yet
    priority: str = ""              # priority of the job that carries it
    done: asyncio.Event = field(default_factory=asyncio.Event)

    def to_api(self) -> dict:
        pct = {"queued": 0, "downloading": 40, "importing": 85, "ready": 100}.get(self.status, 0)
        return {"id": f"yt:{self.video_id}", "video_id": self.video_id, "lib_id": self.lib_id, "job_id": self.job_id,
                "priority": self.priority, "status": self.status, "percent": pct, "error": self.error}


class LibraryLink:
    def __init__(self, settings, db, recs, navidrome, bus: EventBus):
        self.s, self.db, self.recs, self.nd, self.bus = settings, db, recs, navidrome, bus
        self.links: dict[str, Link] = {}
        self.polling: set[str] = set()

    # ---- state
    def _link(self, vid: str) -> Link:
        link = self.links.get(vid)
        if link is None or link.status == "error":
            link = Link(vid)
            lib = self.db.lib_for_video(vid)
            if lib:
                link.status, link.lib_id = "ready", lib
                link.done.set()
            self.links[vid] = link
        return link

    def tracked(self, vid: str) -> bool:
        """Known to be in the library, or already in some download job."""
        link = self.links.get(vid)
        return bool(self.db.lib_for_video(vid)) or (link is not None and link.status != "error" and bool(link.job_id))

    def _publish(self, link: Link) -> None:
        self.bus.publish("download", link.to_api())

    def _ready(self, link: Link, lib_id: str, item_vid: Optional[str] = None) -> None:
        link.lib_id, link.status, link.error = lib_id, "ready", ""
        self.db.link_video(link.video_id, lib_id)
        if item_vid and item_vid != link.video_id:      # music video swapped for the official song
            self.db.link_video(item_vid, lib_id)
        link.done.set()
        self._publish(link)

    def _fail(self, link: Link, error: str) -> None:
        link.status, link.error = "error", error or "download failed"
        link.done.set()
        self._publish(link)

    # ---- starting downloads
    async def _submit(self, vids: list[str], priority: str) -> None:
        """One /download/queue job for these ids (all untracked), in this order."""
        for v in vids:
            self._publish(self._link(v))
        try:
            job = await self.recs.download_queue(vids, priority)
        except Exception as e:
            for v in vids:
                self._fail(self.links[v], str(e))
            raise
        self._watch(job, vids)

    async def queue(self, tracks: list[Track]) -> list[str]:
        """The app's play order (current song first). Songs not yet downloaded or in a job go out as: the first
        NOW_AHEAD of the list as a "now" job (only if the current/next song itself needs it), the rest as "normal"."""
        order: list[str] = []
        for t in tracks:
            if t.source == "remote" and t.video_id and t.video_id not in order:
                order.append(t.video_id)
        now_part, normal_part = split_priority(order)
        jobs = []
        for part, prio in ((now_part, "now"), (normal_part, "normal")):
            todo = [v for v in part if not self.tracked(v)]
            if todo:
                await self._submit(todo, prio)
                jobs.append(self.links[todo[0]].job_id)
        return jobs

    def register_radio(self, session_id: str, seed_vid: str, tracks: list[Track]) -> None:
        """/radio already queued its tracks (+ the seed) on the laptop as a "normal" job: mark them, then poll it."""
        vids = [seed_vid] + [t.video_id for t in tracks if t.video_id]
        for v in vids:
            link = self._link(v)
            if link.status != "ready" and not link.job_id:
                link.job_id, link.priority = "radio", "normal"
        asyncio.create_task(self._find_radio_job(session_id, vids))

    async def _find_radio_job(self, session_id: str, vids: list[str]) -> None:
        deadline = time.monotonic() + RADIO_JOB_WAIT_S
        while time.monotonic() < deadline:
            try:
                for job in await self.recs.jobs():
                    if job.get("source") == f"radio:{session_id}":
                        self._watch(job, vids)
                        return
            except Exception as e:
                log.warning("listing ytm-recs jobs failed: %s", e)
            await asyncio.sleep(1)
        log.warning("no ytm-recs job for radio session %s; queueing the songs ourselves", session_id)
        orphans = []
        for v in vids:                           # server didn't auto-queue: queue them ourselves ("normal")
            link = self.links.get(v)
            if link and link.job_id == "radio":
                link.job_id = ""
                orphans.append(v)
        if orphans:
            try:
                await self._submit(orphans, "normal")
            except Exception as e:
                log.warning("queueing radio songs failed: %s", e)

    async def retry(self, t: Track) -> Link:
        """Failed item: one manual retry through POST /download (ytm-recs already retries yt-dlp 3x)."""
        self.links.pop(t.video_id, None)
        link = self._link(t.video_id)
        if link.status == "ready":
            return link
        self._publish(link)
        try:
            job = await self.recs.download(t.video_id, "now")
        except Exception as e:
            self._fail(link, str(e))
            return link
        self._watch(job, [t.video_id])
        return link

    async def play_now(self, t: Track) -> Link:
        """The user is playing this song: make sure it is in a "now" job (a song waiting in a "normal" bulk/radio job
        gets its own "now" job; whichever job finishes it first wins)."""
        link = self._link(t.video_id)
        if link.status == "ready" or link.priority == "now":
            return link
        try:
            job = await self.recs.download(t.video_id, "now")
        except Exception as e:
            if not link.job_id:
                self._fail(link, str(e))
            log.warning("now-download of %s failed: %s", t.video_id, e)
            return link
        self._watch(job, [t.video_id])
        return link

    async def wait(self, t: Track) -> str:
        link = await self.play_now(t)
        try:
            await asyncio.wait_for(link.done.wait(), timeout=self.s.download_timeout_s)
        except asyncio.TimeoutError:
            raise TimeoutError(f"laptop download of {t.title or t.video_id!r} took longer than {self.s.download_timeout_s}s")
        link = self.links.get(t.video_id, link)
        if link.status != "ready":
            raise RuntimeError(link.error or "download failed")
        return link.lib_id

    # ---- polling
    def _watch(self, job: dict, requested: list[str]) -> None:
        jid, prio = job.get("job_id", ""), job.get("priority") or ""
        for v in requested:
            link = self.links.get(v)
            if link and jid and link.status != "ready":
                # a "now" job takes over the link; a later "normal" job never downgrades it
                if prio == "now" or link.priority != "now":
                    link.job_id, link.priority = jid, prio
        self._apply(job, requested)
        if jid and jid not in self.polling and job.get("state") != "finished":
            self.polling.add(jid)
            asyncio.create_task(self._poll(jid, requested))

    def _apply(self, job: dict, requested: list[str]) -> None:
        jid = job.get("job_id", "")
        for vid, item in map_items(job.get("items") or [], requested).items():
            link = self.links.get(vid)
            if link is None or link.status == "ready":
                continue
            st = link_status(item)
            if st == "ready":
                self._ready(link, item["navidrome_id"], item.get("video_id"))
            elif link.job_id and link.job_id != jid:
                continue                    # another job (e.g. the user's "now" job) reports this song
            elif st == "error":
                self._fail(link, item_error(item))
            elif st != link.status:
                link.status = st
                self._publish(link)

    async def _poll(self, jid: str, requested: list[str]) -> None:
        errors = 0
        started = time.monotonic()
        warned = False
        try:
            while True:
                await asyncio.sleep(POLL_S)
                try:
                    job = await self.recs.job(jid)
                    errors = 0
                except Exception as e:
                    errors += 1
                    log.warning("polling job %s failed (%d): %s", jid, errors, e)
                    if errors >= 15:
                        for v in requested:
                            link = self.links.get(v)
                            if link and link.job_id == jid and link.status not in ("ready", "error"):
                                self._fail(link, f"lost track of laptop download job: {e}")
                        return
                    continue
                if (not warned and job.get("priority") == "now" and job.get("state") == "queued"
                        and time.monotonic() - started > NOW_STUCK_S):
                    warned = True
                    log.warning("ytm-recs 'now' job %s still queued after %.0f s: %s", jid, NOW_STUCK_S, job)
                self._apply(job, requested)
                if job.get("state") == "finished":
                    return
        finally:
            self.polling.discard(jid)
