<script lang="ts">
  import { lib, nav } from "../nav.svelte";
  import Art from "../components/Art.svelte";
  let filter = $state("");
  const shown = $derived(filter ? lib.artists.filter((a) => a.name.toLowerCase().includes(filter.toLowerCase())) : lib.artists);
</script>

<div class="px-8 pt-8 pb-10">
  <div class="flex items-end gap-6">
    <h1 class="text-[44px] font-extrabold tracking-tight leading-[1.2] pb-1">Artists</h1>
    <span class="text-white/50 text-[15px] pb-1">{lib.artists.length} in your library</span>
    <input bind:value={filter} placeholder="Filter artists" class="ml-auto w-64 h-10 px-4 rounded-xl bg-white/[0.07] outline-none focus:bg-white/[0.12] text-[15px] placeholder:text-white/40" />
  </div>
  {#if lib.error}<p class="mt-4 text-sm text-red-400">{lib.error}</p>{/if}
  <div class="mt-8 grid gap-x-5 gap-y-7" style="grid-template-columns: repeat(auto-fill, minmax(160px, 1fr))">
    {#each shown as a (a.name)}
      <button class="group text-center min-w-0" onclick={() => nav.go("artist", a.name)}>
        <div class="aspect-square p-1 rounded-full ring-1 ring-transparent group-hover:ring-white/30 group-hover:bg-white/[0.06] transition">
          <Art src={a.art_url} size={0} rounded="rounded-full" class="!w-full !h-full shadow-xl" />
        </div>
        <div class="mt-3 truncate text-[15px]">{a.name}</div>
        <div class="text-[13px] text-white/50">{a.albums} {a.albums === 1 ? "album" : "albums"} • {a.songs} songs</div>
      </button>
    {/each}
  </div>
  {#if !lib.artists.length && !lib.error}<p class="mt-6 text-white/50">No artists yet.</p>{/if}
</div>
