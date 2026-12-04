<script lang="ts">
  import { api, type AlbumDetail } from "../api";
  import { player } from "../player.svelte";
  import { nav } from "../nav.svelte";
  import { fmtTotal } from "../pure";
  import Hero from "../components/Hero.svelte";
  import Icon from "../components/Icon.svelte";
  import TrackTable from "../components/TrackTable.svelte";
  let { id }: { id: string } = $props();
  let album = $state<AlbumDetail | null>(null);
  let err = $state("");
  $effect(() => { album = null; err = ""; api.album(id).then((a) => (album = a)).catch((e) => (err = String(e))); });
  const total = $derived(album?.tracks.reduce((s, t) => s + (t.duration || 0), 0) ?? 0);
</script>

{#if err}<p class="p-8 text-sm text-red-400">{err}</p>{/if}
{#if album}
  <Hero title={album.name} art={album.art_url}
        meta={`Album • ${album.artist}${album.year ? ` • ${album.year}` : ""} • ${album.song_count} songs • ${fmtTotal(total)}`}
        onplay={() => player.playList(album!.tracks)}>
    {#snippet actions()}
      <button class="hover:text-white" title="Back" onclick={() => nav.back()}><Icon name="back" size={22} /></button>
      <button class="hover:text-white" title="Shuffle play" onclick={() => { player.shuffle = true; player.playList(album!.tracks); }}><Icon name="shuffle" size={22} /></button>
      <button class="hover:text-white text-[15px]" onclick={() => nav.go("artist", album!.artist)}>{album!.artist}</button>
    {/snippet}
  </Hero>
  <TrackTable tracks={album.tracks} album={false} onplay={(i) => player.playList(album!.tracks, i)} />
{:else if !err}
  <div class="h-[264px] rounded-t-[18px] bg-white/5 animate-pulse"></div>
{/if}
