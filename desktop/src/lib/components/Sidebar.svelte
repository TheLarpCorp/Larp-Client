<script lang="ts">
  import { player } from "../player.svelte";
  import { lib, nav, type Playlist } from "../nav.svelte";
  import Art from "./Art.svelte";
  import Icon from "./Icon.svelte";
  let { collapsed: wanted = $bindable(false), narrow = false }: { collapsed?: boolean; narrow?: boolean } = $props();
  const collapsed = $derived(wanted || narrow);

  const active = (p: Playlist) => nav.view === "playlists" && nav.id === p.key;
  // which playlist the current song came from is unknown; mark one if it contains the song
  const playingIn = (p: Playlist) =>
    !!player.current && !player.paused &&
    (p.kind === "liked" ? lib.home?.liked.some((t) => t.id === player.current!.id) : lib.mixTracks[p.key.slice(4)]?.some((t) => t.id === player.current!.id));
</script>

<aside class="{collapsed ? 'w-[100px]' : 'w-[290px]'} shrink-0 flex flex-col min-h-0 transition-[width]">
  <div class="flex items-center h-12 px-5 text-white/70 {collapsed ? 'justify-center' : ''}">
    {#if !collapsed}<Icon name="recent" size={20} /><span class="ml-2.5 text-[16px]">Recent</span>
      <button class="ml-auto p-1.5 hover:text-white" title="Search for songs" onclick={() => document.getElementById("search")?.focus()}><Icon name="add" size={22} /></button>{/if}
    <button class="p-1.5 hover:text-white {collapsed ? '' : 'ml-1'}" title={collapsed ? "Expand" : "Collapse"} onclick={() => (wanted = !collapsed)}>
      <Icon name={collapsed ? "uncollapse" : "collapse"} size={20} /></button>
  </div>
  <div class="flex-1 overflow-y-auto pb-3 mt-1">
    {#each lib.playlists as p (p.key)}
      {@const n = lib.count(p)}
      <button class="w-full flex items-center gap-4 px-5 py-2.5 text-left hover:bg-white/[0.06] {active(p) ? 'bg-white/[0.1]' : ''}"
              title={p.name} onclick={() => nav.go("playlists", p.key)}>
        <div class="relative shrink-0">
          {#if p.kind === "liked"}
            <div class="w-[60px] h-[60px] rounded-xl grid place-items-center glass text-accent"><Icon name="heartFill" size={26} /></div>
          {:else}<Art src={p.art_url} size={60} rounded="rounded-xl" />{/if}
          {#if n !== null}
            <span class="absolute left-1 bottom-1 flex items-center gap-0.5 text-[11px] font-semibold drop-shadow"><Icon name="note" size={11} />{n}</span>
          {/if}
        </div>
        {#if !collapsed}
          <div class="min-w-0">
            <div class="flex items-center gap-1.5 text-[16px] text-white truncate">{p.name}{#if playingIn(p)}<Icon name="speaker" size={16} />{/if}</div>
            <div class="text-[13px] text-white/50">Playlist</div>
          </div>
        {/if}
      </button>
    {:else}
      {#if !collapsed}<p class="px-5 py-4 text-sm text-white/40">Your YouTube Music mixes and liked songs appear here.</p>{/if}
    {/each}
  </div>
</aside>
