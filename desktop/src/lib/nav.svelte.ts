// App navigation + shared library data (Svelte 5 runes), used by the shell, sidebar and views.
import { api, type Album, type Home, type Track } from "./api";
import { groupArtists, type Artist } from "./pure";

export type View = "home" | "playlists" | "albums" | "artists" | "album" | "artist" | "search" | "settings" | "lyrics";
export interface Playlist { key: string; name: string; art_url: string; kind: "liked" | "mix" }

class Nav {
  view = $state<View>("home");
  id = $state(""); // album id, artist name or playlist key
  query = $state("");
  #back: { view: View; id: string }[] = [];

  go(view: View, id = "") {
    if (view === this.view && id === this.id) return;
    this.#back.push({ view: this.view, id: this.id });
    this.view = view;
    this.id = id;
  }
  back() {
    const b = this.#back.pop();
    if (b) { this.view = b.view; this.id = b.id; } else this.view = "home";
  }
}
export const nav = new Nav();

class LibraryData {
  home = $state<Home | null>(null);
  albums = $state<Album[]>([]);
  mixTracks = $state<Record<string, Track[]>>({});
  error = $state("");
  readonly artists: Artist[] = $derived(groupArtists(this.albums));
  readonly playlists: Playlist[] = $derived([
    { key: "liked", name: "Liked Songs", art_url: this.home?.liked[0]?.art_url ?? "", kind: "liked" as const },
    ...(this.home?.mixes ?? []).map((m) => ({ key: `mix:${m.name}`, name: m.name, art_url: m.art_url, kind: "mix" as const })),
  ]);

  async load() {
    this.error = "";
    try {
      const [home, albums] = await Promise.all([api.home(), api.albums("alphabeticalByArtist", 500, 0)]);
      this.home = home;
      this.albums = albums;
    } catch (e) {
      this.error = String(e);
    }
  }

  /** Tracks of a playlist; YTM mixes are fetched once and cached. */
  async tracks(p: Playlist): Promise<Track[]> {
    if (p.kind === "liked") return this.home?.liked ?? [];
    const name = p.key.slice(4);
    if (!this.mixTracks[name]) this.mixTracks = { ...this.mixTracks, [name]: await api.mix(name) };
    return this.mixTracks[name];
  }
  count(p: Playlist): number | null {
    if (p.kind === "liked") return this.home?.liked.length ?? 0;
    return this.mixTracks[p.key.slice(4)]?.length ?? null;
  }
}
export const lib = new LibraryData();
