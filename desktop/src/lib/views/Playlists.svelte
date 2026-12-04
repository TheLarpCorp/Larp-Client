<script lang="ts">
  import type { Track } from "../api";
  import { player } from "../player.svelte";
  import { lib, nav } from "../nav.svelte";
  import { fmtTotal } from "../pure";
  import Hero from "../components/Hero.svelte";
  import Icon from "../components/Icon.svelte";
  import TrackTable from "../components/TrackTable.svelte";

  const p = $derived(lib.playlists.find((x) => x.key === nav.id) ?? lib.playlists[0]);
  let tracks = $state<Track[]>([]);
  let loading = $state(false);
  let err = $state("");
  $effect(() => {
    const cur = p;
    if (!cur) return;
    loading = true; err = ""; tracks = [];
    lib.tracks(cur).then((t) => { if (p === cur) tracks = t; }).catch((e) => (err = String(e))).finally(() => (loading = false));
  });
  const total = $derived(tracks.reduce((s, t) => s + (t.duration || 0), 0));
</script>

{#if p}
  <Hero title={p.name} art={p.kind === "liked" ? tracks[0]?.art_url ?? "" : p.art_url}
        meta={loading ? "Playlist • loading…" : `Playlist • ${tracks.length} songs • ${fmtTotal(total)}`}
        busy={!tracks.length} onplay={() => player.playList(tracks)}>
    {#snippet actions()}
      <button class="hover:text-white" title="Shuffle play" onclick={() => { player.shuffle = true; player.playList(tracks); }}><Icon name="shuffle" size={22} /></button>
      <button class="hover:text-white" title="Add all to queue" onclick={() => tracks.forEach((t) => player.enqueue(t))}><Icon name="add" size={22} /></button>
    {/snippet}
  </Hero>
  {#if err}<p class="px-8 py-4 text-sm text-red-400">{err}</p>{/if}
  {#if !loading && !tracks.length && !err}<p class="px-8 py-6 text-white/50">{p.kind === "liked" ? "Songs you like appear here." : "This mix is empty."}</p>{/if}
  <TrackTable {tracks} onplay={(i) => player.playList(tracks, i)} />
{:else}
  <p class="p-8 text-white/50">No playlists yet.</p>
{/if}
