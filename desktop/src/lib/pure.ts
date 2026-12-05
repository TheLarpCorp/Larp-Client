// Pure helpers (no Tauri, no DOM) so they can be unit-tested with `npm test`.

export interface LrcLine {
  time: number; // seconds
  text: string;
}

/** Parse LRC text ("[mm:ss.xx] line", several stamps per line allowed) into time-sorted lines. */
export function parseLrc(lrc: string): LrcLine[] {
  const out: LrcLine[] = [];
  const stamp = /\[(\d{1,3}):(\d{1,2}(?:[.,]\d{1,3})?)\]/g;
  for (const raw of lrc.split(/\r?\n/)) {
    const times: number[] = [];
    let m: RegExpExecArray | null;
    let last = 0;
    stamp.lastIndex = 0;
    while ((m = stamp.exec(raw)) !== null) {
      times.push(parseInt(m[1], 10) * 60 + parseFloat(m[2].replace(",", ".")));
      last = stamp.lastIndex;
    }
    const text = raw.slice(last).trim();
    for (const t of times) out.push({ time: t, text });
  }
  return out.sort((a, b) => a.time - b.time);
}

/** Index of the line being sung at `pos` seconds, or -1 before the first line. Binary search. */
export function activeLine(lines: LrcLine[], pos: number): number {
  let lo = 0;
  let hi = lines.length - 1;
  let ans = -1;
  while (lo <= hi) {
    const mid = (lo + hi) >> 1;
    if (lines[mid].time <= pos) {
      ans = mid;
      lo = mid + 1;
    } else hi = mid - 1;
  }
  return ans;
}

export function fmtTime(seconds: number): string {
  if (!isFinite(seconds) || seconds < 0) seconds = 0;
  const s = Math.floor(seconds);
  const h = Math.floor(s / 3600);
  const m = Math.floor((s % 3600) / 60);
  const ss = String(s % 60).padStart(2, "0");
  return h ? `${h}:${String(m).padStart(2, "0")}:${ss}` : `${m}:${ss}`;
}

/** Does an mpv `path` belong to this track id? (stream URLs end with /stream/<id>) */
export function pathIsTrack(path: string, id: string): boolean {
  return path.endsWith(`/stream/${id}`);
}

/** Fisher-Yates with an injectable random source. Returns a new array. */
export function shuffled<T>(items: T[], rand: () => number = Math.random): T[] {
  const a = items.slice();
  for (let i = a.length - 1; i > 0; i--) {
    const j = Math.floor(rand() * (i + 1));
    [a[i], a[j]] = [a[j], a[i]];
  }
  return a;
}

/** Append recommendations that are not already current/queued (by id). */
export function appendUnique<T extends { id: string }>(queue: T[], more: T[], currentId?: string): T[] {
  const seen = new Set(queue.map((t) => t.id));
  if (currentId) seen.add(currentId);
  return queue.concat(more.filter((t) => !seen.has(t.id) && (seen.add(t.id), true)));
}

/** Gateway art URLs are relative for library items ("/art/..."). */
export function absoluteArt(base: string, art: string): string {
  if (!art) return "";
  return art.startsWith("/") ? base.replace(/\/$/, "") + art : art;
}

/** Previous-button rule used by most players: restart if past 3 s, else go back. */
export function previousRestarts(pos: number): boolean {
  return pos > 3;
}

export interface Artist {
  name: string;
  albums: number;
  songs: number;
  art_url: string; // cover of their first album: Navidrome has no artist photos here
}

/** Group albums by artist, most songs first. */
export function groupArtists(albums: { artist: string; song_count: number; art_url: string }[]): Artist[] {
  const m = new Map<string, Artist>();
  for (const a of albums) {
    const name = a.artist || "Unknown artist";
    const cur = m.get(name.toLowerCase());
    if (cur) { cur.albums++; cur.songs += a.song_count; }
    else m.set(name.toLowerCase(), { name, albums: 1, songs: a.song_count, art_url: a.art_url });
  }
  return [...m.values()].sort((x, y) => y.songs - x.songs || x.name.localeCompare(y.name));
}

/** Total length as "2h 31 min" / "42 min". */
export function fmtTotal(seconds: number): string {
  const m = Math.round(seconds / 60);
  return m >= 60 ? `${Math.floor(m / 60)}h ${m % 60} min` : `${m} min`;
}

/** How far a word (or line) is sung at `pos`: 0 before it starts, 1 once it ends, linear in between. */
export function fillFraction(start: number, end: number, pos: number): number {
  if (pos <= start) return 0;
  if (pos >= end || end <= start) return 1;
  return (pos - start) / (end - start);
}

/** Timed lines for the Discord presence: word-timed karaoke lines first, else synced LRC; none for plain lyrics. */
export function presenceLines(l: { karaoke: { start: number; text: string }[] | null; synced: string | null }): [number, string][] {
  if (l.karaoke?.length) return l.karaoke.map((x) => [x.start, x.text.trim()]);
  if (l.synced) return parseLrc(l.synced).map((x) => [x.time, x.text]);
  return [];
}

/** Smooth playback clock: last reported position plus the time since that report (frozen while paused),
 *  never more than `maxAhead` seconds past the report, so a stalled stream can't race ahead. */
export function smoothPos(reported: number, reportedAtMs: number, nowMs: number, paused: boolean, maxAhead = 1.5): number {
  if (paused) return reported;
  return reported + Math.min(Math.max(0, (nowMs - reportedAtMs) / 1000), maxAhead);
}
