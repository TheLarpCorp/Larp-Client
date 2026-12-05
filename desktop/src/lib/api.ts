// Typed wrappers around the Rust #[tauri::command]s (which call the Gateway).
import { invoke } from "@tauri-apps/api/core";

export interface Track {
  id: string;
  title: string;
  artist: string;
  album: string;
  duration: number;
  art_url: string;
  source: "library" | "remote";
  video_id?: string | null;
  mbid?: string | null;
}
export interface Album {
  id: string;
  name: string;
  artist: string;
  year?: number | null;
  song_count: number;
  art_url: string;
}
export interface AlbumDetail extends Album {
  tracks: Track[];
}
export interface Home {
  recent: Track[];
  liked: Track[];
  mixes: { name: string; art_url: string }[]; // YouTube Music mixes via ytm-recs
}
export interface KaraokeWord {
  start: number; // seconds
  end: number;
  text: string; // includes its trailing space
}
export interface KaraokeLine {
  start: number;
  end: number;
  text: string;
  words: KaraokeWord[];
}
export interface Lyrics {
  synced: string | null;
  plain: string | null;
  karaoke: KaraokeLine[] | null; // word-timed lines (LRCLIB lyricsfile), when available
}
export interface Settings {
  gateway_url: string;
  gateway_dir: string;
  volume: number;
}
export type AlbumSort = "newest" | "recent" | "frequent" | "alphabeticalByName" | "alphabeticalByArtist" | "random";

export const isOffline = (e: unknown) => String(e).startsWith("OFFLINE");

export const api = {
  settings: () => invoke<Settings>("get_settings"),
  setGatewayUrl: (url: string) => invoke<string>("set_gateway_url", { url }),
  discover: () => invoke<string>("discover_gateway"),

  /** saved path, or null when the user cancelled the save dialog */
  downloadMp3: (id: string, artist: string, title: string) => invoke<string | null>("download_mp3", { id, artist, title }),
  health: () => invoke<{ ok: boolean; navidrome: boolean; ytm_recs: boolean }>("gw_health"),
  search: (q: string, limit = 20) => invoke<Track[]>("gw_search", { q, limit }),
  queueNext: (after: string, n = 5) => invoke<Track[]>("gw_queue_next", { after, n }),
  progress: (id: string, positionMs: number, durationMs: number) =>
    invoke("gw_progress", { id, positionMs, durationMs }),
  like: (id: string) => invoke("gw_like", { id }),
  skip: (id: string) => invoke("gw_skip", { id }),
  /** Play order of the queue; the gateway sends not-yet-downloaded songs to the laptop as one job. */
  prefetch: (ids: string[]) => invoke("gw_prefetch", { ids }),
  retry: (id: string) => invoke("gw_retry", { id }),
  wrong: (id: string) => invoke<Track | null>("gw_wrong", { id }),
  home: () => invoke<Home>("gw_home"),
  albums: (sort: AlbumSort, size = 60, offset = 0) => invoke<Album[]>("gw_albums", { sort, size, offset }),
  album: (id: string) => invoke<AlbumDetail>("gw_album", { id }),
  mix: (name: string) => invoke<Track[]>("gw_mix", { name }),
  lyrics: (id: string) => invoke<Lyrics>("gw_lyrics", { id }),

  play: (id: string, nextId?: string) => invoke<string>("player_play", { id, nextId: nextId ?? null }),
  setNext: (nextId?: string) => invoke("player_set_next", { nextId: nextId ?? null }),
  toggle: () => invoke("player_toggle"),
  pause: (paused: boolean) => invoke("player_pause", { paused }),
  seek: (seconds: number) => invoke("player_seek", { seconds }),
  volume: (volume: number) => invoke("player_volume", { volume }),
  stop: () => invoke("player_stop"),

  mediaUpdate: (a: { title: string; artist: string; album: string; cover: string | null; duration: number; position: number; playing: boolean }) =>
    invoke("media_update", a),
  /** Timed lyric lines [start seconds, text] for the Discord presence. */
  presenceLyrics: (title: string, lines: [number, string][]) => invoke("presence_lyrics", { title, lines }),
  setMini:(mini: boolean) => invoke("set_mini", { mini }),
};
