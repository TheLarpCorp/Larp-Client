<script lang="ts">
  import { api, type Track } from "../api";
  import { player } from "../player.svelte";
  import { lib, nav } from "../nav.svelte";
  import Art from "../components/Art.svelte";
  import TrackTable from "../components/TrackTable.svelte";

  let results = $state<Track[]>([]);
  let busy = $state(false);
  let err = $state("");
  let seq = 0;
  $effect(() => {
    const q = nav.query;
    if (!q) { results = []; return; }
    const my = ++seq;
    busy = true; err = "";
    api.search(q, 30).then((r) => { if (my === seq) results = r; })
      .catch((e) => { if (my === seq) err = String(e); })
      .finally(() => { if (my === seq) busy = false; });
  });
  const lc = $derived(nav.query.toLowerCase());
  const artists = $derived(lc ? lib.artists.filter((a) => a.name.toLowerCase().includes(lc)).slice(0, 6) : []);
  const albums = $derived(lc ? lib.albums.filter((a) => a.name.toLowerCase().includes(lc)).slice(0, 6) : []);
  const local = $derived(results.filter((t) => t.source === "library"));
  const remote = $derived(results.filter((t) => t.source === "remote"));
</script>

<div class="pt-8 pb-8">
  <h1 class="px-8 text-[44px] font-extrabold tracking-tight leading-[1.2] pb-1 truncate">{nav.query ? `“${nav.query}”` : "Search"}</h1>
  <p class="px-8 mt-3 text-white/50 text-[15px]">{busy ? "Searching your library and YouTube Music…" : nav.query ? `${results.length} songs` : "Type in the search box above."}</p>
  {#if err}<p class="px-8 mt-4 text-sm text-red-400">{err}</p>{/if}

  {#if artists.length || albums.length}
    <div class="px-8 mt-6 flex gap-5 overflow-x-auto pb-2">
      {#each artists as a (a.name)}
        <button class="w-[140px] shrink-0 text-center" onclick={() => nav.go("artist", a.name)}>
          <Art src={a.art_url} size={140} rounded="rounded-full" /><div class="mt-2 truncate text-[15px]">{a.name}</div><div class="text-[13px] text-white/50">Artist</div>
        </button>
      {/each}
      {#each albums as a (a.id)}
        <button class="w-[140px] shrink-0 text-left" onclick={() => nav.go("album", a.id)}>
          <Art src={a.art_url} size={140} rounded="rounded-2xl" /><div class="mt-2 truncate text-[15px]">{a.name}</div><div class="truncate text-[13px] text-white/50">Album • {a.artist}</div>
        </button>
      {/each}
    </div>
  {/if}

  {#if local.length}
    <h2 class="px-8 pt-6 pb-1 text-[22px] font-bold">In your library</h2>
    <TrackTable tracks={local} onplay={(i) => player.playNow(local[i])} />
  {/if}
  {#if remote.length}
    <h2 class="px-8 pt-6 pb-1 text-[22px] font-bold">From YouTube Music</h2>
    <TrackTable tracks={remote} onplay={(i) => player.playNow(remote[i])} />
  {/if}
</div>
