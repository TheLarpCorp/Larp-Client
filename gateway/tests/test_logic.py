import random

import pytest

from app.matching import best_match, normalize, parse_duration, score_candidate, track_key
from app.models import Track, make_id, parse_id
from app.rules import (Candidate, build_queue, filter_candidates, is_skip, merge_candidates, rank,
                       should_prefetch, should_scrobble)


def yt(vid, title, artists, secs, vtype="MUSIC_VIDEO_TYPE_ATV"):
    return {"videoId": vid, "title": title, "artists": [{"name": a} for a in artists],
            "duration_seconds": secs, "videoType": vtype}


# ---------------- ids / parsing
def test_ids_roundtrip():
    assert parse_id(make_id("library", "abc")) == ("library", "abc")
    assert parse_id("yt:4D7u5KF7SP8") == ("remote", "4D7u5KF7SP8")
    with pytest.raises(ValueError):
        parse_id("nope")


@pytest.mark.parametrize("text,secs", [("6:10", 370), ("1:02:03", 3723), ("", 0), (None, 0), ("x:10", 0)])
def test_parse_duration(text, secs):
    assert parse_duration(text) == secs


def test_normalize_strips_noise():
    assert normalize("Get Lucky (feat. Pharrell Williams) - Radio Edit") == "get lucky"
    assert normalize("Beyoncé [Official Audio]") == "beyonce"
    assert track_key("Daft Punk, Pharrell", "Get Lucky (feat. X)") == track_key("daft punk", "Get Lucky")


# ---------------- matching
def test_duration_outside_tolerance_is_rejected():
    assert score_candidate("Get Lucky", "Daft Punk", 248, yt("a", "Get Lucky", ["Daft Punk"], 252)) is None
    assert score_candidate("Get Lucky", "Daft Punk", 248, yt("a", "Get Lucky", ["Daft Punk"], 251)) is not None


def test_prefers_topic_over_user_upload():
    cands = [yt("ugc", "Get Lucky", ["Daft Punk"], 248, "MUSIC_VIDEO_TYPE_UGC"),
             yt("atv", "Get Lucky", ["Daft Punk"], 248)]
    assert best_match("Get Lucky", "Daft Punk", 248, cands)["videoId"] == "atv"


def test_penalises_live_and_cover_versions():
    cands = [yt("live", "Get Lucky (Live)", ["Daft Punk"], 248), yt("ok", "Get Lucky", ["Daft Punk"], 249)]
    assert best_match("Get Lucky", "Daft Punk", 248, cands)["videoId"] == "ok"


def test_banned_and_wrong_songs_are_skipped():
    cands = [yt("bad", "Get Lucky", ["Daft Punk"], 248), yt("wrong", "Something Else", ["Nobody"], 248)]
    assert best_match("Get Lucky", "Daft Punk", 248, cands, banned={"bad"}) is None


# ---------------- recommendations
def T(i, artist, source="remote"):
    return Track(id=f"{'lib' if source == 'library' else 'yt'}:{i}", title=f"Song {i}", artist=artist, source=source)


def test_merge_prefers_library_and_adds_scores():
    merged = merge_candidates([Candidate(T(1, "A"), 1.0), Candidate(T(1, "A", "library"), 0.5)])
    assert len(merged) == 1 and merged[0].track.source == "library" and merged[0].score == 1.5


def test_filter_repeats_and_skippy_songs():
    now = 100_000.0
    a, b, c = Candidate(T(1, "A"), 1), Candidate(T(2, "B"), 1), Candidate(T(3, "C"), 1)
    kept = filter_candidates([a, b, c], now=now,
                             last_played={a.key: now - 3600, c.key: now - 4 * 3600},
                             skip_stats={b.key: (7, 10)})
    assert [k.track.id for k in kept] == ["yt:3"]


def test_tie_prefers_library():
    r = rank([Candidate(T(1, "A"), 1.0), Candidate(T(2, "B", "library"), 1.0)])
    assert r[0].track.source == "library"


def test_queue_never_repeats_artist_back_to_back():
    rng = random.Random(1)
    cands = [Candidate(T(i, "A" if i % 2 else "B"), 1.0) for i in range(10)] + [Candidate(T(99, "C"), 0.5)]
    for _ in range(50):
        q = build_queue(cands, 6, prev_artist="A", rng=rng)
        artists = ["A"] + [t.artist for t in q]
        assert all(x != y for x, y in zip(artists, artists[1:]))


def test_queue_picks_only_from_top5():
    rng = random.Random(2)
    cands = [Candidate(T(i, f"Art{i}"), 10 - i) for i in range(10)]
    seen = {build_queue(cands, 1, prev_artist=None, rng=rng)[0].id for _ in range(300)}
    assert seen <= {f"yt:{i}" for i in range(5)} and len(seen) > 1


# ---------------- progress thresholds
def test_prefetch_at_30s_or_40pct():
    assert not should_prefetch(29_000, 200_000)
    assert should_prefetch(30_000, 200_000)
    assert should_prefetch(25_000, 60_000)          # 40% of a 60 s song comes first


def test_scrobble_at_half_or_4min():
    assert not should_scrobble(100_000, 300_000)
    assert should_scrobble(150_000, 300_000)
    assert should_scrobble(240_000, 1_200_000)


def test_skip_threshold():
    assert is_skip(29_999) and not is_skip(30_000)


def test_wrong_artist_is_rejected():
    c = yt("w", "Get Lucky (Club Mix Radio Edit)", ["Power Music Workout"], 250)
    assert score_candidate("Get Lucky (Radio Edit)", "Daft Punk, Pharrell Williams", 249, c) is None


# ---------------- laptop library link / ytm-recs parsing
from app.clients import as_match_candidate, recs_track  # noqa: E402
from app.library_link import item_error, link_status, map_items, split_priority  # noqa: E402


def test_map_items_matches_ids_then_swapped_ones_in_order():
    items = [{"video_id": "a"}, {"video_id": "OFFICIAL_b"}, {"video_id": "c"}]
    m = map_items(items, ["a", "b", "c"])
    assert m["a"]["video_id"] == "a" and m["c"]["video_id"] == "c"
    assert m["b"]["video_id"] == "OFFICIAL_b"          # music video swapped for the official song
    assert map_items([], ["a"]) == {}


def test_link_status_skipped_is_done():
    assert link_status({"state": "importing"}) == "importing"
    assert link_status({"state": "done", "navidrome_id": "n1"}) == "ready"
    assert link_status({"state": "skipped", "navidrome_id": "n1"}) == "ready"
    assert link_status({"state": "skipped", "navidrome_id": None}) == "error"
    assert link_status({"state": "failed"}) == "error"
    assert link_status({}) == "queued"


def test_item_error_only_for_failed_or_missing_id():
    assert item_error({"state": "skipped", "navidrome_id": "n1", "error": None}) == ""
    assert item_error({"state": "downloading", "error": "x"}) == ""
    assert item_error({"state": "failed", "error": "yt-dlp: 403"}) == "yt-dlp: 403"
    assert item_error({"state": "done", "navidrome_id": None, "error": "timeout"}) == "timeout"


def test_split_priority_keeps_long_lists_normal():
    assert split_priority(["a", "b", "c", "d"]) == (["a", "b"], ["c", "d"])
    assert split_priority(["a"]) == (["a"], [])


def test_recs_track_and_match_shape():
    item = {"video_id": "Jb6", "title": "Around the World", "artists": ["Daft Punk"], "album": "Homework",
            "duration_s": 430, "thumbnail_url": "https://t"}
    t = recs_track(item)
    assert (t.id, t.artist, t.duration, t.source) == ("yt:Jb6", "Daft Punk", 430, "remote")
    assert best_match("Around the World", "Daft Punk", 429, [as_match_candidate(item)])["videoId"] == "Jb6"
    assert recs_track({"title": "x"}) is None


from app.config import env_overrides, parse_env  # noqa: E402


def test_env_local_parsing_and_lan_host():
    env = parse_env('# c\nLARPIFY_LAN_HOST=10.0.0.2\nexport NAVIDROME_PASSWORD="p w"\nYTM_RECS_URL=http://x:1\n')
    assert env == {"LARPIFY_LAN_HOST": "10.0.0.2", "NAVIDROME_PASSWORD": "p w", "YTM_RECS_URL": "http://x:1"}
    o = env_overrides(env)
    assert o["navidrome_url"] == "http://10.0.0.2:4533" and o["recs_url"] == "http://x:1"
    assert o["navidrome_password"] == "p w"


from app.clients import parse_lyricsfile, pick_word_synced  # noqa: E402

LYRICSFILE = """version: '1.0'
lines:
- text: I been tryna call
  start_ms: 29470
  end_ms: 32330
  words:
  - text: 'I '
    start_ms: 29470
  - text: 'been '
    start_ms: 29843
  - text: call
    start_ms: 30414
- text: no words here
  start_ms: 33000
"""


def test_parse_lyricsfile_word_timing():
    lines = parse_lyricsfile(LYRICSFILE)
    assert len(lines) == 1                                   # lines without words are dropped
    w = lines[0]["words"]
    assert [x["text"] for x in w] == ["I ", "been ", "call"]
    assert (w[0]["start"], w[0]["end"]) == (29.47, 29.843)   # ends where the next word starts
    assert w[-1]["end"] == 32.33                             # last word ends with the line
    assert parse_lyricsfile("lines: []") is None and parse_lyricsfile(": bad: [") is None


def test_pick_word_synced_duration_rule():
    recs = [{"hasWordSync": True, "lyricsfile": "x", "duration": 230.0},
            {"hasWordSync": False, "lyricsfile": "y", "duration": 215.0},
            {"hasWordSync": True, "lyricsfile": "z", "duration": 216.5}]
    assert pick_word_synced(recs, 215)["lyricsfile"] == "z"
    assert pick_word_synced(recs, 0)["lyricsfile"] == "x"
    assert pick_word_synced(recs, 100) is None
