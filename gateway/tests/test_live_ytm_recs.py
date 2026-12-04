"""Live test against the real laptop (ytm-recs :4610 + Navidrome :4533). Skipped unless LARPIFY_LIVE=1.

  $env:LARPIFY_LIVE='1'; $env:LARPIFY_GATEWAY_CONFIG="$env:USERPROFILE\\Larpify\\gateway\\config.toml"
  python -m pytest -q tests/test_live_ytm_recs.py -s

Downloads 2 real songs into the laptop library (or finds them already there, state "skipped").
Override the songs with LARPIFY_LIVE_IDS=id1,id2."""
import os
import time

import httpx
import pytest

from app.clients import Navidrome
from app.config import load

pytestmark = pytest.mark.skipif(os.environ.get("LARPIFY_LIVE") != "1", reason="live test: set LARPIFY_LIVE=1")
QUERIES = ["Daft Punk Around the World", "Daft Punk One More Time"]


def _ids(http: httpx.Client, recs: str) -> list[str]:
    if os.environ.get("LARPIFY_LIVE_IDS"):
        return os.environ["LARPIFY_LIVE_IDS"].split(",")[:2]
    out = []
    for q in QUERIES:
        r = http.get(f"{recs}/search", params={"q": q, "filter": "songs", "n": 1})
        r.raise_for_status()
        out.append(r.json()[0]["video_id"])
    return out


def test_download_queue_gives_navidrome_ids():
    s = load(os.environ.get("LARPIFY_GATEWAY_CONFIG"))
    with httpx.Client(timeout=60) as http:
        ids = _ids(http, s.recs_url)
        r = http.post(f"{s.recs_url}/download/queue", json={"video_ids": ids})
        assert r.status_code == 200, r.text
        job = r.json()
        assert job["kind"] == "queue" and job["job_id"]
        print("job", job["job_id"], "for", ids)

        deadline = time.monotonic() + 600
        while job["state"] != "finished":
            assert time.monotonic() < deadline, f"job not finished after 10 min: {job}"
            time.sleep(2)
            job = http.get(f"{s.recs_url}/downloads/{job['job_id']}").json()
        for it in job["items"]:
            print(" ", it["video_id"], it["state"], it.get("navidrome_id"), it.get("error"))

        assert len(job["items"]) == 2
        for it in job["items"]:
            assert it["state"] in ("done", "skipped"), it
            assert it["navidrome_id"], f"no navidrome_id: {it}"

        nd = Navidrome(s, None)  # only url()/auth used below
        for it in job["items"]:
            body = http.get(nd.url("getSong.view", id=it["navidrome_id"])).json()["subsonic-response"]
            assert body["status"] == "ok", body
            print("  navidrome:", body["song"]["title"], "/", body["song"].get("album"))
