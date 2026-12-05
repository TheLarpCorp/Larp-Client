// Playback + queue state (Svelte 5 runes). mpv lives in Rust; this decides what plays next.
import { listen } from "@tauri-apps/api/event";
import { api, isOffline, type Track } from "./api";
import { absoluteArt, appendUnique, pathIsTrack, presenceLines, previousRestarts, shuffled } from "./pure";

type Repeat = "off" | "all" | "one";
export interface DownloadState {
  status: "queued" | "downloading" | "importing" | "ready" | "error";
  percent: number;
  error?: string;
}

class PlayerStore {
  current = $state<Track | null>(null);
  queue = $state<Track[]>([]);
  history = $state<Track[]>([]);
  pos = $state(0);
  dur = $state(0);
  paused = $state(true);
  volume = $state(70);
  repeat = $state<Repeat>("off");
  shuffle = $state(false);
  radio = $state(true); // auto-fill the queue with recommendations
  liked = $state<Set<string>>(new Set());
  downloads = $state<Record<string, DownloadState>>({});
  online = $state(true);
  /** laptop services as the Gateway sees them (GET /health); null = not checked yet */
  laptop = $state<{ navidrome: boolean; ytm_recs: boolean } | null>(null);
  gatewayUrl = $state("");
  error = $state("");
  sidecarError = $state("");

  #filling = false;
  #prefetchTimer: ReturnType<typeof setTimeout> | undefined;
  #lastPrefetch = "";
  #lastReport = 0;
  #mediaSynced = false; // sent the real position once audio actually started (remote songs start after a download)
  /** performance.now() of the last mpv time report (for a smooth clock between reports) */
  posAt = 0;

  async init() {
    const s = await api.settings();
    this.gatewayUrl = s.gateway_url;
    this.volume = s.volume;

    await listen<any>("player", (e) => this.#onPlayer(e.payload));
    await listen<boolean>("gw-status", (e) => (this.online = e.payload));
    await listen<string>("gw-sidecar", (e) => (this.sidecarError = e.payload));
    await listen<{ event: string; data: any }>("gw-event", (e) => {
      const { event, data } = e.payload;
      if (event === "download" && data?.id) {
        this.downloads = { ...this.downloads, [data.id]: { status: data.status, percent: data.percent, error: data.error } };
      }
    });
    await listen<string>("media-key", (e) => {
      const a = e.payload;
      if (a === "toggle") this.togglePause();
      else if (a === "play") this.setPaused(false);
      else if (a === "pause") this.setPaused(true);
      else if (a === "next") this.next();
      else if (a === "previous") this.previous();
    });
    // whenever the queue changes, hand the whole play order to the gateway (one laptop download job)
    $effect.root(() => {
      $effect(() => {
        const ids = [this.current?.id, ...this.queue.map((t) => t.id)].filter((x): x is string => !!x);
        this.#schedulePrefetch(ids);
      });
    });
    // laptop status, so a laptop that is off is not reported as "can't reach the gateway"
    const checkLaptop = () =>
      api.health().then((h) => { this.online = true; this.laptop = { navidrome: h.navidrome, ytm_recs: h.ytm_recs }; })
        .catch((e) => { if (isOffline(e)) this.online = false; });
    checkLaptop();
    setInterval(checkLaptop, 20_000);
    // POST /progress every 10 s while playing
    setInterval(() => this.#report(), 10_000);
  }

  #schedulePrefetch(ids: string[]) {
    clearTimeout(this.#prefetchTimer);
    this.#prefetchTimer = setTimeout(() => {
      const remote = ids.filter((id) => id.startsWith("yt:") && this.downloads[id]?.status !== "ready");
      const key = remote.join(",");
      if (!remote.length || key === this.#lastPrefetch) return;
      this.#lastPrefetch = key;
      api.prefetch(ids).catch((e) => this.#fail(e));
    }, 400);
  }

  /** A remote song still on its way to the laptop library (shown as a skeleton). */
  isFetching(t: Track): boolean {
    if (t.source !== "remote") return false;
    const s = this.downloads[t.id]?.status;
    return s === "queued" || s === "downloading" || s === "importing";
  }

  /** A failed laptop download: one manual retry. */
  async retryDownload(t: Track) {
    this.downloads = { ...this.downloads, [t.id]: { status: "queued", percent: 0 } };
    try { await api.retry(t.id); } catch (e) { this.#fail(e); }
  }

  art(t: Track | null): string {
    return t ? absoluteArt(this.gatewayUrl, t.art_url) : "";
  }

  #fail(e: unknown) {
    if (isOffline(e)) this.online = false;
    this.error = String(e);
    setTimeout(() => (this.error = ""), 6000);
  }

  // ---------------------------------------------------------------- mpv events
  #onPlayer(ev: any) {
    switch (ev.kind) {
      case "time":
        this.pos = ev.pos;
        this.posAt = performance.now();
        if (ev.dur > 0) this.dur = ev.dur;
        if (!this.#mediaSynced && ev.pos > 0.5) {
          this.#mediaSynced = true;
          this.#media(); // Discord / Windows overlay: the song really started now, with its real length
        }
        break;
      case "pause":
        this.paused = ev.paused;
        this.#media();
        break;
      case "file":
        // mpv moved on by itself (gapless) to the preloaded next song
        if (this.current && pathIsTrack(ev.path, this.current.id)) return;
        if (this.queue[0] && pathIsTrack(ev.path, this.queue[0].id)) {
          if (this.current) this.history = [...this.history, this.current];
          this.current = this.queue[0];
          this.queue = this.queue.slice(1);
          this.#afterTrackChange(false);
        }
        break;
      case "idle":
        if (this.current && this.queue.length === 0 && !this.paused) {
          if (this.repeat === "all" && this.history.length) {
            const all = [...this.history, this.current];
            this.history = [];
            this.queue = all.slice(1);
            this.#start(all[0]);
          } else this.paused = true;
        }
        break;
      case "error":
        this.#fail(ev.message);
        break;
    }
  }

  // ---------------------------------------------------------------- core
  async #start(t: Track) {
    this.current = t;
    this.pos = 0;
    this.dur = t.duration || 0;
    try {
      await api.play(t.id, this.#nextId());
      this.paused = false;
    } catch (e) {
      this.#fail(e);
    }
    this.#afterTrackChange(true);
  }

  #nextId(): string | undefined {
    if (this.repeat === "one" && this.current) return this.current.id;
    return this.queue[0]?.id;
  }

  async #afterTrackChange(loaded: boolean) {
    this.#lastReport = 0;
    this.#mediaSynced = false;
    if (!loaded) api.setNext(this.#nextId()).catch((e) => this.#fail(e));
    this.#media();
    this.#presenceLyrics();
    await this.#refill();
  }

  /** Discord shows the line being sung: hand it the song's timed lines (karaoke, else synced LRC). */
  #presenceLyrics() {
    const t = this.current;
    if (!t) return;
    api.lyrics(t.id)
      .then((l) => {
        if (this.current?.id !== t.id) return;
        const lines = presenceLines(l);
        if (lines.length) api.presenceLyrics(t.title, lines).catch(() => {});
      })
      .catch(() => {});
  }

  async #refill() {
    if (!this.radio || this.#filling || !this.current || this.queue.length >= 3) return;
    this.#filling = true;
    try {
      const seed = this.queue.at(-1) ?? this.current;
      const more = await api.queueNext(seed.id, 5);
      const hadNext = this.queue.length > 0;
      this.queue = appendUnique(this.queue, more, this.current.id);
      if (!hadNext && this.queue.length) await api.setNext(this.#nextId());
      this.online = true;
    } catch (e) {
      this.#fail(e);
    } finally {
      this.#filling = false;
    }
  }

  #report() {
    if (!this.current || this.paused || this.pos <= 0) return;
    if (Date.now() - this.#lastReport < 9_000) return;
    this.#lastReport = Date.now();
    api
      .progress(this.current.id, Math.round(this.pos * 1000), Math.round((this.dur || this.current.duration) * 1000))
      .then(() => (this.online = true))
      .catch((e) => {
        if (isOffline(e)) this.online = false;
      });
  }

  #media() {
    const t = this.current;
    if (!t) return;
    api
      .mediaUpdate({
        title: t.title, artist: t.artist, album: t.album, cover: this.art(t) || null,
        duration: this.dur || t.duration, position: this.pos, playing: !this.paused,
      })
      .catch(() => {});
  }

  // ---------------------------------------------------------------- actions
  /** Play `t`; `context` (e.g. album tracks after it) becomes the queue, else recommendations fill it. */
  async playNow(t: Track, context: Track[] = []) {
    if (this.current) this.history = [...this.history, this.current];
    this.queue = this.shuffle ? shuffled(context) : context.slice();
    await this.#start(t);
  }

  async playList(tracks: Track[], startIndex = 0) {
    const list = tracks.slice(startIndex);
    if (list.length) await this.playNow(list[0], list.slice(1));
  }

  enqueue(t: Track, nextUp = false) {
    const had = this.queue[0]?.id;
    this.queue = nextUp ? [t, ...this.queue.filter((x) => x.id !== t.id)] : appendUnique(this.queue, [t], this.current?.id);
    if (!this.current) this.#start(this.queue.shift()!);
    else if (this.queue[0]?.id !== had) api.setNext(this.#nextId()).catch((e) => this.#fail(e));
  }

  removeAt(i: number) {
    const first = i === 0;
    this.queue = this.queue.filter((_, j) => j !== i);
    if (first) api.setNext(this.#nextId()).catch((e) => this.#fail(e));
  }

  async jumpTo(i: number) {
    const t = this.queue[i];
    if (!t) return;
    if (this.current) this.history = [...this.history, this.current];
    this.queue = this.queue.slice(i + 1);
    await this.#start(t);
  }

  async next() {
    const cur = this.current;
    if (cur && this.pos < 30) api.skip(cur.id).catch(() => {});
    if (!this.queue.length) await this.#refill();
    const t = this.queue[0];
    if (!t) return;
    if (cur) this.history = [...this.history, cur];
    this.queue = this.queue.slice(1);
    await this.#start(t);
  }

  async previous() {
    if (previousRestarts(this.pos) || !this.history.length) return this.seek(0);
    const prev = this.history.at(-1)!;
    this.history = this.history.slice(0, -1);
    if (this.current) this.queue = [this.current, ...this.queue];
    await this.#start(prev);
  }

  togglePause() {
    if (!this.current) return;
    api.toggle().catch((e) => this.#fail(e));
  }

  setPaused(p: boolean) {
    if (this.current) api.pause(p).catch((e) => this.#fail(e));
  }

  seek(seconds: number) {
    this.pos = seconds;
    this.posAt = performance.now();
    api.seek(seconds).then(() => this.#media()).catch((e) => this.#fail(e));
  }

  setVolume(v: number) {
    this.volume = v;
    api.volume(v).catch((e) => this.#fail(e));
  }

  toggleShuffle() {
    this.shuffle = !this.shuffle;
    if (this.shuffle && this.queue.length > 1) {
      this.queue = shuffled(this.queue);
      api.setNext(this.#nextId()).catch((e) => this.#fail(e));
    }
  }

  cycleRepeat() {
    this.repeat = this.repeat === "off" ? "all" : this.repeat === "all" ? "one" : "off";
    api.setNext(this.#nextId()).catch((e) => this.#fail(e));
  }

  async like(t: Track | null = this.current) {
    if (!t) return;
    try {
      await api.like(t.id);
      this.liked = new Set([...this.liked, t.id]);
    } catch (e) {
      this.#fail(e);
    }
  }

  /** "Wrong song": ban this YouTube match and swap in the gateway's next best match. */
  async wrongSong(t: Track | null = this.current) {
    if (!t || t.source !== "remote") return;
    try {
      const repl = await api.wrong(t.id);
      if (this.current?.id === t.id) {
        if (repl) await this.#start(repl);
        else await this.next();
      } else {
        this.queue = this.queue.flatMap((x) => (x.id === t.id ? (repl ? [repl] : []) : [x]));
      }
    } catch (e) {
      this.#fail(e);
    }
  }
}

export const player = new PlayerStore();
