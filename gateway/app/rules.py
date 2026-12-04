"""Recommendation session rules, progress thresholds, cache eviction, audio sniffing. Pure functions only."""
from __future__ import annotations

import random
from dataclasses import dataclass
from typing import Optional, Sequence

from .matching import track_key
from .models import Track

# ---------------------------------------------------------------- recommendations
REPEAT_WINDOW_S = 3 * 3600
SKIP_RATIO_LIMIT = 0.6
TOP_K = 5


@dataclass
class Candidate:
    track: Track
    score: float                 # higher is better (source rank, cross-source agreement)

    @property
    def key(self) -> str:
        return track_key(self.track.artist, self.track.title)


def merge_candidates(cands: Sequence[Candidate]) -> list[Candidate]:
    """Dedupe by artist|title. Scores of the same song from different sources add up;
    the library copy wins over a remote copy."""
    out: dict[str, Candidate] = {}
    for c in cands:
        cur = out.get(c.key)
        if cur is None:
            out[c.key] = Candidate(c.track, c.score)
            continue
        track = cur.track if cur.track.source == "library" or c.track.source != "library" else c.track
        out[c.key] = Candidate(track, cur.score + c.score)
    return list(out.values())


def filter_candidates(cands: Sequence[Candidate], *, now: float, last_played: dict[str, float],
                      skip_stats: dict[str, tuple[int, int]], exclude_keys: set[str] = frozenset()) -> list[Candidate]:
    """Drop songs played within 3 h and songs skipped >60% of the time.
    last_played: key -> unix time; skip_stats: key -> (skips, plays)."""
    kept = []
    for c in cands:
        k = c.key
        if k in exclude_keys:
            continue
        if now - last_played.get(k, -1e18) < REPEAT_WINDOW_S:
            continue
        skips, plays = skip_stats.get(k, (0, 0))
        if plays and skips / plays > SKIP_RATIO_LIMIT:
            continue
        kept.append(c)
    return kept


def rank(cands: Sequence[Candidate]) -> list[Candidate]:
    """Score desc; on equal score the in-library song comes first."""
    return sorted(cands, key=lambda c: (-round(c.score, 6), c.track.source != "library"))


def _artist(c: Candidate) -> str:
    return track_key(c.track.artist, "").split("|")[0]


def build_queue(cands: Sequence[Candidate], n: int, *, prev_artist: Optional[str],
                rng: random.Random) -> list[Track]:
    """Weighted random pick from the top 5 each step, never the same artist twice in a row."""
    pool = rank(cands)
    out: list[Track] = []
    last = track_key(prev_artist or "", "").split("|")[0] if prev_artist else None
    while pool and len(out) < n:
        eligible = [c for c in pool if _artist(c) != last][:TOP_K]
        if not eligible:
            break
        weights = [max(c.score, 0.01) for c in eligible]
        pick = rng.choices(eligible, weights=weights, k=1)[0]
        out.append(pick.track)
        pool.remove(pick)
        last = _artist(pick)
    return out


# ---------------------------------------------------------------- playback progress
PREFETCH_AT_MS = 30_000
PREFETCH_AT_FRACTION = 0.40
SCROBBLE_AT_FRACTION = 0.50
SCROBBLE_AT_MS = 240_000
SKIP_BELOW_MS = 30_000


def should_prefetch(position_ms: int, duration_ms: int) -> bool:
    return position_ms >= PREFETCH_AT_MS or (duration_ms > 0 and position_ms >= PREFETCH_AT_FRACTION * duration_ms)


def should_scrobble(position_ms: int, duration_ms: int) -> bool:
    return position_ms >= SCROBBLE_AT_MS or (duration_ms > 0 and position_ms >= SCROBBLE_AT_FRACTION * duration_ms)


def is_skip(position_ms: int) -> bool:
    return position_ms < SKIP_BELOW_MS
