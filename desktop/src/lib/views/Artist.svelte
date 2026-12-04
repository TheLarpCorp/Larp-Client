<script lang="ts">
  // Artist page: albums from the library plus top songs (library + YouTube Music) from search.
  import { api, type Track } from "../api";
  import { player } from "../player.svelte";
  import { lib, nav } from "../nav.svelte";
  import Art from "../components/Art.svelte";
  import Hero from "../components/Hero.svelte";
  import Icon from "../components/Icon.svelte";
  import TrackTable from "../components/TrackTable.svelte";
  let { name }: { name: string } = $props();

  const albums = $derived(lib.albums.filter((a) => a.artist.toLowerCase() === name.toLowerCase()));
  const info = $derived(lib.artists.find((a) => a.name.toLowerCase() === name.toLowerCase()));
  let songs = $state<Track[]>([]);
  let err = $state("");
  $effect(() => {
    const n = name;
    songs = []; err = "";
    api.search(n, 30)
      .then((r) => { if (name === n) songs = r.filter((t) => t.artist.toLowerCase().includes(n.toLowerCase())).slice(0, 10); })
      .catch((e) => (err = String(e)));
  });
  let open = $state(false);
</script>

<Hero title={name} art={albums[0]?.art_url ?? songs[0]?.art_url ?? ""}
      meta={info ? `Artist • ${info.albums} ${info.albums === 1 ? "album" : "albums"} • ${info.songs} songs in your library` : "Artist • from YouTube Music"}
      busy={!songs.length} onplay={() => player.playList(songs)}>
  {#snippet actions()}
    <button class="hover:text-white" title="Back" onclick={() => nav.back()}><Icon name="back" size={22} /></button>
    <button class="hover:text-white" title="Shuffle play" onclick={() => { player.shuffle = true; player.playList(songs); }}><Icon name="shuffle" size={22} /></button>
  {/snippet}
</Hero>

{#if err}<p class="px-8 py-4 text-sm text-red-400">{err}</p>{/if}
{#if songs.length}
  <h2 class="px-8 pt-6 pb-1 text-[22px] font-bold">Popular</h2>
  <TrackTable tracks={open ? songs : songs.slice(0, 5)} onplay={(i) => player.playList(songs, i)} />
  {#if songs.length > 5}<button class="mx-8 -mt-1 mb-2 text-[14px] text-white/60 hover:text-white" onclick={() => (open = !open)}>{open ? "Show less" : "Show more"}</button>{/if}
{/if}

{#if albums.length}
  <h2 class="px-8 pt-6 pb-4 text-[22px] font-bold">Albums</h2>
  <div class="px-8 pb-10 grid gap-x-5 gap-y-7" style="grid-template-columns: repeat(auto-fill, minmax(170px, 1fr))">
    {#each albums as a (a.id)}
      <button class="text-left min-w-0" onclick={() => nav.go("album", a.id)}>
        <Art src={a.art_url} size={0} rounded="rounded-2xl" class="!w-full !h-auto aspect-square shadow-xl" />
        <div class="mt-3 truncate text-[15px]">{a.name}</div>
        <div class="text-[13px] text-white/50">{a.year ?? "Album"} • {a.song_count} songs</div>
      </button>
    {/each}
  </div>
{/if}
