import { test } from "node:test";
import assert from "node:assert/strict";
import { absoluteArt, activeLine, appendUnique, fmtTime, parseLrc, pathIsTrack, previousRestarts, shuffled, fmtTotal, groupArtists, fillFraction, smoothPos, presenceLines } from "./pure.ts";

test("parseLrc handles multiple stamps, commas, and sorting", () => {
  const lines = parseLrc("[00:30.64] Like the legend\n[00:10.00][01:00,5] chorus\nno stamp line\n");
  assert.deepEqual(lines, [
    { time: 10, text: "chorus" },
    { time: 30.64, text: "Like the legend" },
    { time: 60.5, text: "chorus" },
  ]);
});

test("activeLine finds the current line", () => {
  const lines = parseLrc("[00:10.00]a\n[00:20.00]b\n[00:30.00]c");
  assert.equal(activeLine(lines, 5), -1);
  assert.equal(activeLine(lines, 10), 0);
  assert.equal(activeLine(lines, 29.9), 1);
  assert.equal(activeLine(lines, 999), 2);
  assert.equal(activeLine([], 1), -1);
});

test("fmtTime", () => {
  assert.equal(fmtTime(0), "0:00");
  assert.equal(fmtTime(248.7), "4:08");
  assert.equal(fmtTime(3723), "1:02:03");
  assert.equal(fmtTime(NaN), "0:00");
});

test("pathIsTrack matches stream URLs", () => {
  assert.ok(pathIsTrack("http://192.168.0.20:4600/stream/yt:abc", "yt:abc"));
  assert.ok(!pathIsTrack("http://x/stream/yt:abcd", "yt:abc"));
});

test("shuffled is a permutation", () => {
  let seed = 1;
  const rand = () => ((seed = (seed * 16807) % 2147483647) / 2147483647);
  const s = shuffled([1, 2, 3, 4, 5], rand);
  assert.deepEqual([...s].sort(), [1, 2, 3, 4, 5]);
});

test("appendUnique skips queued, current and duplicate items", () => {
  const q = appendUnique([{ id: "a" }], [{ id: "a" }, { id: "b" }, { id: "c" }, { id: "b" }], "c");
  assert.deepEqual(q.map((t) => t.id), ["a", "b"]);
});

test("absoluteArt", () => {
  assert.equal(absoluteArt("http://h:4600/", "/art/x"), "http://h:4600/art/x");
  assert.equal(absoluteArt("http://h:4600", "https://yt3/x"), "https://yt3/x");
  assert.equal(absoluteArt("http://h", ""), "");
});

test("previous restarts after 3 s", () => {
  assert.ok(previousRestarts(3.1));
  assert.ok(!previousRestarts(2));
});

test("groupArtists merges case-insensitively and sorts by songs", () => {
  const r = groupArtists([
    { artist: "Daft Punk", song_count: 10, art_url: "a" },
    { artist: "Air", song_count: 12, art_url: "b" },
    { artist: "daft punk", song_count: 5, art_url: "c" },
  ]);
  assert.deepEqual(r.map((a) => [a.name, a.albums, a.songs]), [["Daft Punk", 2, 15], ["Air", 1, 12]]);
});

test("fmtTotal", () => {
  assert.equal(fmtTotal(9060), "2h 31 min");
  assert.equal(fmtTotal(2520), "42 min");
});

test("fillFraction", () => {
  assert.equal(fillFraction(10, 12, 9), 0);
  assert.equal(fillFraction(10, 12, 11), 0.5);
  assert.equal(fillFraction(10, 12, 13), 1);
  assert.equal(fillFraction(10, 10, 10.1), 1);
});

test("presenceLines prefers karaoke, then LRC, else nothing", () => {
  assert.deepEqual(presenceLines({ karaoke: [{ start: 1.5, text: "hey " }], synced: "[00:09.00]x" }), [[1.5, "hey"]]);
  assert.deepEqual(presenceLines({ karaoke: null, synced: "[00:02.00]a\n[00:01.00]b" }), [[1, "b"], [2, "a"]]);
  assert.deepEqual(presenceLines({ karaoke: null, synced: null }), []);
});

test("smoothPos advances between reports, frozen when paused, capped", () => {
  assert.equal(smoothPos(30, 1000, 1500, false), 30.5);
  assert.equal(smoothPos(30, 1000, 1500, true), 30);
  assert.equal(smoothPos(30, 1000, 9000, false), 31.5);
});
