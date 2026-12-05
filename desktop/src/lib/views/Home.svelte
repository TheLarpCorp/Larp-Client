<script lang="ts">
  import { api, type Track } from "../api";
  import { player } from "../player.svelte";
  import { lib, nav } from "../nav.svelte";
  import Art from "../components/Art.svelte";
  import Hero from "../components/Hero.svelte";
  import Icon from "../components/Icon.svelte";
  import { pulse } from "../pulse";
  import TrackTable from "../components/TrackTable.svelte";

  let recs = $state<Track[]>([]);
  let busy = $state("");
  const home = $derived(lib.home);
  const hour = new Date().getHours();
  const greet = hour < 5 ? "Good night" : hour < 12 ? "Good morning" : hour < 18 ? "Good afternoon" : "Good evening";

  $effect(() => {
    const seed = home?.recent[0] ?? home?.liked[0];
    if (seed) api.queueNext(seed.id, 10).then((r) => (recs = r)).catch(() => {});
  });

  async function playMix(key: string) {
    const p = lib.playlists.find((x) => x.key === key);
    if (!p) return;
    busy = key;
    try { await player.playList(await lib.tracks(p)); } finally { busy = ""; }
  }
</script>

<Hero title={greet} art={home?.recent[0]?.art_url ?? home?.mixes[0]?.art_url ?? ""}
      meta={recs.length ? `Made for you • ${recs.length} songs picked from what you played` : "Your music, from the laptop and YouTube Music"}
      busy={!recs.length} onplay={() => player.playList(recs)}>
  {#snippet actions()}
    <span class="text-[14px] text-white/70">Press play for a radio built from your last song</span>
  {/snippet}
</Hero>

{#if lib.error}<p class="px-8 py-4 text-sm text-red-400">{lib.error}</p>{/if}

{#if home?.mixes.length}
  <h2 class="px-8 pt-7 pb-4 text-[22px] font-bold">Your mixes</h2>
  <div class="px-8 grid gap-4" style="grid-template-columns: repeat(auto-fill, minmax(260px, 1fr))">
    {#each lib.playlists.filter((p) => p.kind === "mix") as p (p.key)}
      <div class="group flex items-center gap-4 pr-4 rounded-2xl bg-white/[0.06] hover:bg-white/[0.1] overflow-hidden">
        <button onclick={() => nav.go("playlists", p.key)}><Art src={p.art_url} size={72} rounded="rounded-none" /></button>
        <button class="flex-1 min-w-0 text-left truncate text-[16px] font-medium" onclick={() => nav.go("playlists", p.key)}>{p.name}</button>
        <button use:pulse class="relative play-orb w-10 h-10 shrink-0 rounded-full grid place-items-center opacity-0 group-hover:opacity-100 transition disabled:opacity-60"
                disabled={busy === p.key} title="Play" onclick={() => playMix(p.key)}><Icon name="play" size={16} /></button>
      </div>
    {/each}
  </div>
{/if}

{#if home?.recent.length}
  <h2 class="px-8 pt-8 pb-4 text-[22px] font-bold">Recently played</h2>
  <div class="px-8 flex gap-5 overflow-x-auto pb-2">
    {#each home.recent as t (t.id)}
      <button class="group w-[168px] shrink-0 text-left" onclick={() => player.playNow(t)}>
        <div class="relative">
          <Art track={t} size={168} rounded="rounded-2xl" class="shadow-xl" />
          <span class="play-orb absolute right-3 bottom-3 w-11 h-11 rounded-full grid place-items-center opacity-0 group-hover:opacity-100 transition"><Icon name="play" size={18} /></span>
        </div>
        <div class="mt-3 truncate text-[15px]">{t.title}</div>
        <div class="truncate text-[13px] text-white/50">{t.artist}</div>
      </button>
    {/each}
  </div>
{/if}

{#if recs.length}
  <h2 class="px-8 pt-8 pb-1 text-[22px] font-bold">Recommended for you</h2>
  <TrackTable tracks={recs} onplay={(i) => player.playList(recs, i)} />
{/if}

{#if home && !home.recent.length && !home.liked.length && !home.mixes.length}
  <p class="px-8 py-8 text-white/50">Nothing here yet. Search for a song to start; your history, mixes and recommendations appear here.</p>
{/if}
