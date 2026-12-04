"""YouTube match quality. Pure functions only."""
from __future__ import annotations

import re
import unicodedata
from typing import Iterable, Optional

from rapidfuzz import fuzz

DURATION_TOLERANCE_S = 3
MIN_SCORE = 0.6
MIN_ARTIST_SIM = 0.5   # a different artist is a different song (covers, karaoke, workout mixes)

_BRACKETS = re.compile(r"[\(\[][^\)\]]*[\)\]]")
_FEAT = re.compile(r"\b(feat\.?|ft\.?|featuring)\b.*$")
_SUFFIX = re.compile(r"\s-\s.*(remaster|version|edit|mix|mono|stereo).*$")
_PUNCT = re.compile(r"[^\w\s]")
_UNWANTED = ("live", "cover", "remix", "karaoke", "instrumental", "sped up", "slowed", "nightcore", "8d")

# ytmusicapi videoType values (seen live 2026-12-04): ATV = "Topic"/official audio, OMV = official video, UGC = user upload
VIDEO_TYPE_BONUS = {"MUSIC_VIDEO_TYPE_ATV": 0.15, "MUSIC_VIDEO_TYPE_OMV": 0.05}


def normalize(s: str) -> str:
    s = unicodedata.normalize("NFKD", s or "").encode("ascii", "ignore").decode().lower()
    s = _SUFFIX.sub("", s)
    s = _BRACKETS.sub(" ", s)
    s = _FEAT.sub("", s)
    s = _PUNCT.sub(" ", s)
    return " ".join(s.split())


def track_key(artist: str, title: str) -> str:
    """Identity used to dedupe library vs remote copies and to track repeats/skips."""
    first_artist = re.split(r",|&| and | x | feat", (artist or "").lower())[0]
    return f"{normalize(first_artist)}|{normalize(title)}"


def parse_duration(text: Optional[str]) -> int:
    """'6:10' -> 370, '1:02:03' -> 3723, None/'' -> 0."""
    if not text:
        return 0
    total = 0
    for part in str(text).split(":"):
        if not part.strip().isdigit():
            return 0
        total = total * 60 + int(part)
    return total


def score_candidate(want_title: str, want_artist: str, want_duration: int, cand: dict) -> Optional[float]:
    """Score a ytmusicapi song result against wanted metadata. None = rejected."""
    c_dur = cand.get("duration_seconds") or parse_duration(cand.get("duration") or cand.get("length"))
    if want_duration and c_dur and abs(c_dur - want_duration) > DURATION_TOLERANCE_S:
        return None
    c_title = cand.get("title", "")
    c_artists = " ".join(a.get("name", "") for a in cand.get("artists") or [])
    title_sim = fuzz.token_set_ratio(normalize(want_title), normalize(c_title)) / 100
    artist_sim = fuzz.token_set_ratio(normalize(want_artist), normalize(c_artists)) / 100 if want_artist else 0.5
    if want_artist and artist_sim < MIN_ARTIST_SIM:
        return None
    score = 0.6 * title_sim + 0.3 * artist_sim + VIDEO_TYPE_BONUS.get(cand.get("videoType", ""), 0)
    raw_title, raw_want = c_title.lower(), want_title.lower()
    if any(w in raw_title and w not in raw_want for w in _UNWANTED):
        score -= 0.3
    if want_duration and c_dur:
        score += 0.05 * (1 - abs(c_dur - want_duration) / (DURATION_TOLERANCE_S + 1))
    return score


def best_match(want_title: str, want_artist: str, want_duration: int,
               candidates: Iterable[dict], banned: set[str] = frozenset()) -> Optional[dict]:
    best, best_score = None, MIN_SCORE
    for c in candidates:
        if not c.get("videoId") or c["videoId"] in banned:
            continue
        s = score_candidate(want_title, want_artist, want_duration, c)
        if s is not None and s > best_score:
            best, best_score = c, s
    return best
