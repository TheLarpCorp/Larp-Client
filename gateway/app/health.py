"""Laptop dependency checks for GET /health.

A background task re-checks every CHECK_EVERY_S on its own HTTP client (so busy downloads can't starve it), with a
CHECK_TIMEOUT_S timeout; /health answers instantly from the latest result, which is never older than ~20 s.
"""
from __future__ import annotations

import asyncio
import hashlib
import logging
import secrets
import time
from dataclasses import asdict, dataclass
from typing import Optional

import httpx

log = logging.getLogger("gateway.health")

CHECK_TIMEOUT_S = 5.0
CHECK_EVERY_S = 15.0


@dataclass
class Dep:
    ok: bool
    url: str
    error: Optional[str] = None
    checked_at: float = 0.0

    def to_api(self) -> dict:
        d = asdict(self)
        d["age_s"] = round(time.time() - self.checked_at, 1) if self.checked_at else None
        del d["checked_at"]
        return d


def describe_error(e: BaseException, timeout_s: float) -> str:
    """Short, secret-free reason a request failed."""
    if isinstance(e, (httpx.TimeoutException, asyncio.TimeoutError)):
        return f"timeout after {timeout_s:g}s"
    if isinstance(e, httpx.ConnectError):
        msg = str(e) or type(e).__name__
        return "connection refused" if "refused" in msg.lower() or "10061" in msg else f"cannot connect: {msg}"
    if isinstance(e, httpx.HTTPError):
        return f"{type(e).__name__}: {e}"
    return f"{type(e).__name__}: {e}"


def judge_recs(status: int, body) -> Optional[str]:
    """ytm-recs GET /health: 200 {"ok": true}. Returns None when healthy, else the error."""
    if status != 200:
        return f"HTTP {status}"
    if not isinstance(body, dict) or body.get("ok") is not True:
        return f"unexpected answer: {str(body)[:120]}"
    return None


def judge_subsonic(status: int, body) -> Optional[str]:
    """Navidrome /rest/ping.view. A wrong password is HTTP 200 with status "failed" (code 40): auth failed."""
    if status != 200:
        return f"HTTP {status}"
    try:
        r = body["subsonic-response"]
    except (TypeError, KeyError):
        return f"unexpected answer: {str(body)[:120]}"
    if r.get("status") == "ok":
        return None
    err = r.get("error") or {}
    if err.get("code") in (40, 41):
        return f"auth failed (code {err.get('code')}): check NAVIDROME_USER / NAVIDROME_PASSWORD"
    return f"subsonic error {err.get('code')}: {err.get('message', '')}"


class HealthChecker:
    def __init__(self, navidrome_url: str, user: str, password: str, recs_url: str):
        self.nd_url, self.user, self.password, self.recs_url = navidrome_url, user, password, recs_url
        self.http = httpx.AsyncClient(timeout=CHECK_TIMEOUT_S)
        self.navidrome = Dep(False, navidrome_url, "not checked yet")
        self.ytm_recs = Dep(False, recs_url, "not checked yet")
        self._task: Optional[asyncio.Task] = None

    async def _get(self, url: str, **params) -> tuple[int, object]:
        r = await asyncio.wait_for(self.http.get(url, params=params or None), CHECK_TIMEOUT_S + 0.5)
        try:
            return r.status_code, r.json()
        except ValueError:
            return r.status_code, r.text[:200]

    async def check_recs(self) -> Dep:
        try:
            err = judge_recs(*await self._get(f"{self.recs_url}/health"))
        except Exception as e:
            err = describe_error(e, CHECK_TIMEOUT_S)
        return Dep(err is None, self.recs_url, err, time.time())

    async def check_navidrome(self) -> Dep:
        salt = secrets.token_hex(6)
        token = hashlib.md5((self.password + salt).encode()).hexdigest()
        try:
            err = judge_subsonic(*await self._get(f"{self.nd_url}/rest/ping.view", u=self.user, t=token, s=salt,
                                                  v="1.16.1", c="larpify", f="json"))
        except Exception as e:
            err = describe_error(e, CHECK_TIMEOUT_S)
        return Dep(err is None, self.nd_url, err, time.time())

    async def check_now(self) -> None:
        nd, recs = await asyncio.gather(self.check_navidrome(), self.check_recs())
        for name, old, new in (("navidrome", self.navidrome, nd), ("ytm-recs", self.ytm_recs, recs)):
            if old.ok != new.ok or (old.error != new.error and not new.ok):
                (log.info if new.ok else log.warning)("%s %s: %s", name, "ok" if new.ok else "DOWN", new.error or new.url)
        self.navidrome, self.ytm_recs = nd, recs

    async def _loop(self) -> None:
        while True:
            try:
                await self.check_now()
            except Exception:
                log.exception("health check crashed")
            await asyncio.sleep(CHECK_EVERY_S)

    def start(self) -> None:
        self._task = asyncio.create_task(self._loop())

    async def stop(self) -> None:
        if self._task:
            self._task.cancel()
        await self.http.aclose()
