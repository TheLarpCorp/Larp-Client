import { api, type Track } from "./api";

type Mp3State = { kind: "pending" | "saved" | "error"; text: string };

class Mp3Store {
  state = $state<Record<string, Mp3State>>({});
  #timers: Record<string, ReturnType<typeof setTimeout>> = {};

  #set(id: string, s: Mp3State | null, clearAfter = 0) {
    clearTimeout(this.#timers[id]);
    const next = { ...this.state };
    if (s) next[id] = s; else delete next[id];
    this.state = next;
    if (clearAfter) this.#timers[id] = setTimeout(() => this.#set(id, null), clearAfter);
  }

  async download(t: Track) {
    if (this.state[t.id]?.kind === "pending") return; // one at a time per song
    this.#set(t.id, { kind: "pending", text: "Preparing MP3…" });
    try {
      const path = await api.downloadMp3(t.id, t.artist, t.title);
      if (path) this.#set(t.id, { kind: "saved", text: `Saved to ${path}` }, 6000);
      else this.#set(t.id, null);
    } catch (e) {
      this.#set(t.id, { kind: "error", text: String(e) }, 8000);
    }
  }
}

export const mp3 = new Mp3Store();
