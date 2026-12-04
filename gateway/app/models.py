"""Shared data types and id helpers. Pure code: no I/O."""
from __future__ import annotations

from dataclasses import asdict, dataclass, field
from typing import Literal, Optional

Source = Literal["library", "remote"]


@dataclass
class Track:
    id: str                      # "lib:<navidrome id>" or "yt:<videoId>"
    title: str
    artist: str
    album: str = ""
    duration: int = 0            # seconds
    art_url: str = ""
    source: Source = "remote"
    video_id: Optional[str] = None
    mbid: Optional[str] = None
    extra: dict = field(default_factory=dict, repr=False)   # not serialised

    def to_api(self) -> dict:
        d = asdict(self)
        d.pop("extra")
        return d


def make_id(source: Source, raw: str) -> str:
    return ("lib:" if source == "library" else "yt:") + raw


def parse_id(track_id: str) -> tuple[Source, str]:
    if track_id.startswith("lib:"):
        return "library", track_id[4:]
    if track_id.startswith("yt:"):
        return "remote", track_id[3:]
    raise ValueError(f"bad track id {track_id!r} (expected lib:... or yt:...)")
