<script lang="ts">
  import { api, type Album, type AlbumSort } from "../api";
  import { nav } from "../nav.svelte";
  import Art from "../components/Art.svelte";
  import Icon from "../components/Icon.svelte";

  const sorts: [AlbumSort, string][] = [
    ["newest", "Recently added"], ["recent", "Recently played"], ["frequent", "Most played"],
    ["alphabeticalByName", "A–Z"], ["alphabeticalByArtist", "By artist"], ["random", "Random"],
  ];
  let sort = $state<AlbumSort>("newest");
  let albums = $state<Album[]>([]);
  let err = $state("");
  let more = $state(true);

  async function load(reset: boolean) {
    err = "";
    try {
      const page = await api.albums(sort, 60, reset ? 0 : albums.length);
      albums = reset ? page : [...albums, ...page];
      more = page.length === 60;
    } catch (e) { err = String(e); }
  }
  $effect(() => { sort; load(true); });
</script>

<div class="px-8 pt-8 pb-10">
  <h1 class="text-[44px] font-extrabold tracking-tight leading-[1.2] pb-1">Albums</h1>
  <div class="mt-5 flex flex-wrap gap-2">
    {#each sorts as [k, label] (k)}
      <button class="px-4 h-9 rounded-full text-[14px] {sort === k ? 'bg-white text-black font-medium' : 'bg-white/[0.07] text-white/75 hover:bg-white/[0.12]'}" onclick={() => (sort = k)}>{label}</button>
    {/each}
  </div>
  {#if err}<p class="mt-4 text-sm text-red-400">{err}</p>{/if}
  <div class="mt-7 grid gap-x-5 gap-y-7" style="grid-template-columns: repeat(auto-fill, minmax(176px, 1fr))">
    {#each albums as a (a.id)}
      <button class="group text-left min-w-0" onclick={() => nav.go("album", a.id)}>
        <div class="relative aspect-square">
          <Art src={a.art_url} size={0} rounded="rounded-2xl" class="!w-full !h-full shadow-xl" />
          <span class="play-orb absolute right-3 bottom-3 w-12 h-12 rounded-full grid place-items-center opacity-0 translate-y-1 group-hover:opacity-100 group-hover:translate-y-0 transition">
            <Icon name="play" size={20} /></span>
        </div>
        <div class="mt-3 truncate text-[15px]">{a.name}</div>
        <div class="truncate text-[13px] text-white/50">{a.artist}{a.year ? ` • ${a.year}` : ""}</div>
      </button>
    {/each}
  </div>
  {#if more && albums.length}
    <button class="mt-8 px-5 h-10 rounded-xl bg-white/[0.07] hover:bg-white/[0.12] text-[14px]" onclick={() => load(false)}>Load more</button>
  {/if}
  {#if !albums.length && !err}<p class="mt-6 text-white/50">No albums yet. Lidarr imports and songs you play from YouTube Music show up here.</p>{/if}
</div>
