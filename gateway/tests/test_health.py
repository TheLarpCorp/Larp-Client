import httpx

from app.health import describe_error, judge_recs, judge_subsonic


def test_recs_health():
    assert judge_recs(200, {"ok": True, "auth_mode": "browser"}) is None
    assert judge_recs(404, {"detail": "Not Found"}) == "HTTP 404"
    assert judge_recs(200, {"ok": False}).startswith("unexpected answer")


def test_subsonic_ping():
    assert judge_subsonic(200, {"subsonic-response": {"status": "ok"}}) is None
    wrong_pw = {"subsonic-response": {"status": "failed", "error": {"code": 40, "message": "Wrong username or password"}}}
    assert judge_subsonic(200, wrong_pw).startswith("auth failed (code 40)")
    assert judge_subsonic(502, "bad gateway") == "HTTP 502"
    assert judge_subsonic(200, "<html>").startswith("unexpected answer")


def test_errors_are_named():
    assert describe_error(httpx.ConnectTimeout("x"), 5) == "timeout after 5s"
    assert describe_error(httpx.ConnectError("[WinError 10061] No connection could be made"), 5) == "connection refused"
    assert describe_error(httpx.ConnectError("Name or service not known"), 5).startswith("cannot connect")
