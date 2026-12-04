<script lang="ts">
  // Top artists (from the library) or, when toggled, the play queue; plus the radio card.
  import { player } from "../player.svelte";
  import { lib, nav } from "../nav.svelte";
  import Art from "./Art.svelte";
  import Icon from "./Icon.svelte";
  let { mode = $bindable("artists") }: { mode?: "artists" | "queue" } = $props();
  let menuOpen = $state(false);

  function dlState(id: string, source: string): string {
    if (source === "library") return "";
    const d = player.downloads[id];
    if (!d) return "";
    return { ready: "ready ✓", error: "failed", downloading: "downloading to the laptop…", importing: "Adding to library…", queued: "queued" }[d.status];
  }
</script>

<aside class="w-[360px] shrink-0 flex flex-col gap-3 min-h-0">
  <div class="panel flex-1 min-h-0 flex flex-col">
    <div class="relative flex items-center h-14 px-6 pt-2">
      <h2 class="text-[17px] text-white/70">{mode === "artists" ? "Top Artists" : "Up Next"}</h2>
      <button class="ml-auto p-1 text-white/60 hover:text-white" title="More" onclick={() => (menuOpen = !menuOpen)}><Icon name="more" size={22} /></button>
      {#if menuOpen}
        <div class="absolute right-5 top-12 z-30 w-44 py-1.5 rounded-xl bg-[#141010] border border-white/10 shadow-2xl text-[14px]">
          <button class="block w-full text-left px-4 py-2 hover:bg-white/10" onclick={() => { mode = "artists"; menuOpen = false; }}>Top Artists</button>
          <button class="block w-full text-left px-4 py-2 hover:bg-white/10" onclick={() => { mode = "queue"; menuOpen = false; }}>Up Next</button>
          <button class="block w-full text-left px-4 py-2 hover:bg-white/10" onclick={() => { nav.go("artists"); menuOpen = false; }}>All artists</button>
        </div>
      {/if}
    </div>
    <div class="flex-1 overflow-y-auto px-3 pb-3">
      {#if mode === "artists"}
        {#each lib.artists.slice(0, 30) as a (a.name)}
          <button class="w-full flex items-center gap-4 px-3 py-2.5 rounded-xl text-left hover:bg-white/[0.06]" onclick={() => nav.go("artist", a.name)}>
            <Art src={a.art_url} size={64} rounded="rounded-xl" />
            <div class="min-w-0">
              <div class="truncate text-[16px]">{a.name}</div>
              <div class="text-[14px] text-white/50">{a.songs} songs • {a.albums} {a.albums === 1 ? "album" : "albums"}</div>
            </div>
          </button>
        {:else}
          <p class="px-3 py-4 text-sm text-white/40">Artists in your library appear here.</p>
        {/each}
      {:else}
        {#each player.queue as t, i (t.id)}
          {@const st = dlState(t.id, t.source)}
          <div class="group flex items-center gap-4 px-3 py-2 rounded-xl hover:bg-white/[0.06]">
            <button onclick={() => player.jumpTo(i)} title="Play now"><Art track={t} size={52} rounded="rounded-lg" /></button>
            <div class="min-w-0 flex-1">
              <div class="truncate text-[15px]">{t.title}</div>
              <div class="truncate text-[13px] text-white/50">{t.artist}</div>
              {#if st === "failed"}
                <div class="flex items-center gap-2 text-[12px] text-red-400">
                  <span class="truncate" title={player.downloads[t.id]?.error ?? ""}>{player.downloads[t.id]?.error || "failed"}</span>
                  <button class="shrink-0 px-2 rounded bg-white/10 hover:bg-white/20 text-white" onclick={() => player.retryDownload(t)}>Retry</button>
                </div>
              {:else if st}<div class="text-[12px] {st.startsWith('ready') ? 'text-emerald-400' : 'text-amber-300'}" title={player.downloads[t.id]?.error ?? ""}>{st}</div>{/if}
            </div>
            <button class="hidden group-hover:block p-1 text-white/50 hover:text-white" title="Remove" onclick={() => player.removeAt(i)}><Icon name="close" size={18} /></button>
          </div>
        {:else}
          <p class="px-3 py-4 text-sm text-white/40">Queue is empty. With radio on, recommendations fill it.</p>
        {/each}
      {/if}
    </div>
  </div>

  <div class="panel shrink-0 px-6 py-6">
    <h3 class="text-[22px] font-semibold">{player.radio ? "Endless radio is on" : "Endless Music Awaits"}</h3>
    <p class="mt-1 text-[14px] text-white/60">Recommendations keep the queue full; new songs are fetched to your laptop library first.</p>
    <button class="mt-4 w-full h-11 rounded-xl glass hover:bg-white/15 text-[16px] font-medium" onclick={() => (player.radio = !player.radio)}>
      {player.radio ? "Turn radio off" : "Turn radio on"}
    </button>
  </div>
</aside>
