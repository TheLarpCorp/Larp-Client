"""Gateway configuration. Order (later wins): defaults < config.toml < .env.local < process environment.

config.toml: env LARPIFY_GATEWAY_CONFIG, else <gateway dir>/config.toml (no secrets needed in it).
.env.local (secrets + the laptop's LAN address, never committed): <gateway dir>/.env.local, else ../.env.local.

The Gateway runs on the main PC (started in the background by the desktop app). All media and downloads live on the
server laptop: Navidrome streams the library, ytm-recs searches/recommends/downloads (see ENDPOINTS.md)."""
from __future__ import annotations

import os
import tomllib
from dataclasses import dataclass, field
from pathlib import Path

GATEWAY_DIR = Path(__file__).resolve().parent.parent


@dataclass
class Settings:
    host: str = "127.0.0.1"
    port: int = 4600
    db_path: Path = GATEWAY_DIR / "gateway.db"     # next to the install, outside AppData
    navidrome_url: str = ""                             # from .env.local (LARPIFY_LAN_HOST / NAVIDROME_URL)
    navidrome_user: str = "admin"
    navidrome_password: str = ""
    recs_url: str = ""                                  # ytm-recs on the laptop (LARPIFY_LAN_HOST / YTM_RECS_URL)
    laptop_music_root: str = r"D:\media\data\music"     # ytm-recs reports absolute paths under this folder
    download_timeout_s: int = 240                       # laptop download + Navidrome indexing
    listenbrainz_token: str = ""
    listenbrainz_user: str = ""
    lastfm_api_key: str = ""
    recs_source: str = "ytmusic"                        # ytmusic | listenbrainz | mixed
    raw: dict = field(default_factory=dict, repr=False)


ENV_KEYS = {  # .env.local / environment variable -> Settings field
    "NAVIDROME_URL": "navidrome_url", "NAVIDROME_USER": "navidrome_user", "NAVIDROME_PASSWORD": "navidrome_password",
    "YTM_RECS_URL": "recs_url", "LISTENBRAINZ_TOKEN": "listenbrainz_token", "LISTENBRAINZ_USER": "listenbrainz_user",
    "LASTFM_API_KEY": "lastfm_api_key",
}


def parse_env(text: str) -> dict[str, str]:
    """KEY=value lines; '#' comments, optional 'export ', surrounding quotes stripped."""
    out: dict[str, str] = {}
    for line in text.splitlines():
        line = line.strip()
        if not line or line.startswith("#") or "=" not in line:
            continue
        k, v = line.split("=", 1)
        k = k.strip().removeprefix("export ").strip()
        v = v.strip()
        if len(v) >= 2 and v[0] == v[-1] and v[0] in "'\"":
            v = v[1:-1]
        out[k] = v
    return out


def env_overrides(env: dict[str, str]) -> dict[str, str]:
    """Settings fields from env vars; LARPIFY_LAN_HOST fills the laptop URLs that are not given explicitly."""
    out = {field_: env[k] for k, field_ in ENV_KEYS.items() if env.get(k)}
    host = env.get("LARPIFY_LAN_HOST")
    if host:
        out.setdefault("navidrome_url", f"http://{host}:4533")
        out.setdefault("recs_url", f"http://{host}:4610")
    return out


def env_file() -> Path | None:
    for p in (GATEWAY_DIR / ".env.local", GATEWAY_DIR.parent / ".env.local"):
        if p.exists():
            return p
    return None


def load(path: str | os.PathLike | None = None) -> Settings:
    p = Path(path or os.environ.get("LARPIFY_GATEWAY_CONFIG") or GATEWAY_DIR / "config.toml")
    data = tomllib.loads(p.read_text(encoding="utf-8")) if p.exists() else {}
    g = lambda sect, key, default: data.get(sect, {}).get(key, default)  # noqa: E731
    s = Settings(raw=data)
    s.host = g("server", "host", s.host)
    s.port = int(g("server", "port", s.port))
    s.db_path = Path(g("paths", "db", str(s.db_path)))
    s.navidrome_url = g("navidrome", "url", s.navidrome_url).rstrip("/")
    s.navidrome_user = g("navidrome", "user", s.navidrome_user)
    s.navidrome_password = g("navidrome", "password", s.navidrome_password)
    s.recs_url = g("ytm_recs", "url", s.recs_url).rstrip("/")
    s.laptop_music_root = g("ytm_recs", "laptop_music_root", s.laptop_music_root)
    s.download_timeout_s = int(g("ytm_recs", "download_timeout_s", s.download_timeout_s))
    s.listenbrainz_token = g("listenbrainz", "token", s.listenbrainz_token)
    s.listenbrainz_user = g("listenbrainz", "user", s.listenbrainz_user)
    s.lastfm_api_key = g("lastfm", "api_key", s.lastfm_api_key)
    s.recs_source = g("recs", "source", s.recs_source)
    f = env_file()
    env = {**(parse_env(f.read_text(encoding="utf-8")) if f else {}), **os.environ}
    for field_, value in env_overrides(env).items():
        setattr(s, field_, value.rstrip("/") if field_.endswith("_url") else value)
    if not s.navidrome_url or not s.recs_url:
        raise ValueError("laptop address missing: set LARPIFY_LAN_HOST in .env.local (see .env.example)")
    if s.recs_source not in ("ytmusic", "listenbrainz", "mixed"):
        raise ValueError(f"recs.source must be ytmusic|listenbrainz|mixed, got {s.recs_source!r}")
    return s
