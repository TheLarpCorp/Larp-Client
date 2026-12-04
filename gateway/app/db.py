"""SQLite persistence (stdlib sqlite3, one connection guarded by a lock; the load is tiny)."""
from __future__ import annotations

import json
import sqlite3
import threading
import time
from pathlib import Path
from typing import Optional

from .matching import track_key
from .models import Track

SCHEMA = """
CREATE TABLE IF NOT EXISTS tracks  (id TEXT PRIMARY KEY, key TEXT, data TEXT NOT NULL);
CREATE TABLE IF NOT EXISTS plays   (id INTEGER PRIMARY KEY, track_id TEXT, key TEXT, started_at REAL,
                                    updated_at REAL, position_ms INTEGER, duration_ms INTEGER,
                                    scrobbled INTEGER DEFAULT 0, skipped INTEGER DEFAULT 0, prefetched INTEGER DEFAULT 0);
CREATE INDEX IF NOT EXISTS plays_key ON plays(key);
CREATE TABLE IF NOT EXISTS likes   (track_id TEXT PRIMARY KEY, key TEXT, at REAL);
CREATE TABLE IF NOT EXISTS bad_matches (key TEXT, video_id TEXT, PRIMARY KEY (key, video_id));
CREATE TABLE IF NOT EXISTS ytlib   (video_id TEXT PRIMARY KEY, lib_id TEXT, at REAL);
"""


class DB:
    def __init__(self, path: Path):
        path.parent.mkdir(parents=True, exist_ok=True)
        self.c = sqlite3.connect(str(path), check_same_thread=False, isolation_level=None)
        self.c.row_factory = sqlite3.Row
        self.c.execute("PRAGMA journal_mode=WAL")
        self.c.executescript(SCHEMA)
        self.lock = threading.Lock()

    def q(self, sql: str, args=()) -> list[sqlite3.Row]:
        with self.lock:
            return self.c.execute(sql, args).fetchall()

    # ---- tracks
    def save_tracks(self, tracks: list[Track]) -> None:
        with self.lock:
            self.c.executemany("INSERT OR REPLACE INTO tracks VALUES (?,?,?)",
                               [(t.id, track_key(t.artist, t.title), json.dumps(t.to_api())) for t in tracks])

    def get_track(self, track_id: str) -> Optional[Track]:
        rows = self.q("SELECT data FROM tracks WHERE id=?", (track_id,))
        return Track(**json.loads(rows[0]["data"])) if rows else None

    # ---- plays
    def current_play(self, track_id: str, within_s: float = 120) -> Optional[sqlite3.Row]:
        rows = self.q("SELECT * FROM plays WHERE track_id=? AND updated_at>? ORDER BY id DESC LIMIT 1",
                      (track_id, time.time() - within_s))
        return rows[0] if rows else None

    def latest_play(self) -> Optional[sqlite3.Row]:
        rows = self.q("SELECT * FROM plays ORDER BY id DESC LIMIT 1")
        return rows[0] if rows else None

    def start_play(self, t: Track, position_ms: int, duration_ms: int) -> int:
        now = time.time()
        with self.lock:
            cur = self.c.execute("INSERT INTO plays (track_id,key,started_at,updated_at,position_ms,duration_ms) "
                                 "VALUES (?,?,?,?,?,?)",
                                 (t.id, track_key(t.artist, t.title), now - position_ms / 1000, now, position_ms,
                                  duration_ms))
            return cur.lastrowid

    def update_play(self, play_id: int, **fields) -> None:
        fields["updated_at"] = time.time()
        cols = ",".join(f"{k}=?" for k in fields)
        self.q(f"UPDATE plays SET {cols} WHERE id=?", (*fields.values(), play_id))

    def last_played(self) -> dict[str, float]:
        return {r["key"]: r["t"] for r in self.q("SELECT key, MAX(started_at) t FROM plays GROUP BY key")}

    def skip_stats(self) -> dict[str, tuple[int, int]]:
        return {r["key"]: (r["s"], r["n"]) for r in self.q("SELECT key, SUM(skipped) s, COUNT(*) n FROM plays GROUP BY key")}

    # ---- likes / bad matches
    def like(self, t: Track) -> None:
        self.q("INSERT OR REPLACE INTO likes VALUES (?,?,?)", (t.id, track_key(t.artist, t.title), time.time()))

    def is_liked(self, track_id: str) -> bool:
        return bool(self.q("SELECT 1 FROM likes WHERE track_id=?", (track_id,)))

    def ban(self, key: str, video_id: str) -> None:
        self.q("INSERT OR IGNORE INTO bad_matches VALUES (?,?)", (key, video_id))

    def banned(self, key: str) -> set[str]:
        return {r["video_id"] for r in self.q("SELECT video_id FROM bad_matches WHERE key=?", (key,))}

    # ---- YouTube video <-> laptop library song
    def link_video(self, video_id: str, lib_id: str) -> None:
        self.q("INSERT OR REPLACE INTO ytlib VALUES (?,?,?)", (video_id, lib_id, time.time()))

    def lib_for_video(self, video_id: str) -> Optional[str]:
        rows = self.q("SELECT lib_id FROM ytlib WHERE video_id=?", (video_id,))
        return rows[0]["lib_id"] if rows else None

    def video_for_lib(self, lib_id: str) -> Optional[str]:
        rows = self.q("SELECT video_id FROM ytlib WHERE lib_id=?", (lib_id,))
        return rows[0]["video_id"] if rows else None

    def forget_video(self, video_id: str) -> None:
        self.q("DELETE FROM ytlib WHERE video_id=?", (video_id,))
