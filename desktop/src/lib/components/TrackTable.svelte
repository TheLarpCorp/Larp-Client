<script lang="ts">
  import type { Track } from "../api";
  import { player } from "../player.svelte";
  import { nav } from "../nav.svelte";
  import { fmtTime } from "../pure";
  import Art from "./Art.svelte";
  import Icon from "./Icon.svelte";
  let { tracks, onplay, album = true }: { tracks: Track[]; onplay: (i: number) => void; album?: boolean } = $props();
  let menu = $state(-1);
  let w = $state(900);
  const showAlbum = $derived(album && w >= 720);
  const showSource = $derived(w >= 520);

  function status(t: Track): string {
    if (t.source === "library") return "Library";
    const d = player.downloads[t.id];
    if (d?.status === "ready") return "Library";
    if (d?.status === "downloading") return "Downloading…";
    if (d?.status === "importing") return "Adding to library…";
    if (d?.status === "queued") return "Queued…";
    if (d?.status === "error") return "Failed";
    return "YouTube Music";
  }
  const cols = $derived(
    showAlbum ? "grid-cols-[44px_minmax(0,1.5fr)_minmax(0,1fr)_150px_56px_36px]"
    : showSource ? "grid-cols-[44px_minmax(0,1fr)_150px_56px_36px]" : "grid-cols-[36px_minmax(0,1fr)_52px_32px]");
</script>

<svelte:window onclick={() => (menu = -1)} />

<div class="px-3 pb-3" bind:clientWidth={w}>
  <div class="grid {cols} items-center gap-4 px-4 h-11 text-[13px] text-white/50 border-b border-white/5">
    <span class="text-center">#</span><span>Title</span>{#if showAlbum}<span>Album</span>{/if}{#if showSource}<span>Source</span>{/if}<span class="text-right">Time</span><span></span>
  </div>
  {#each tracks as t, i (t.id + i)}
    {@const playing = player.current?.id === t.id}
    {@const st = status(t)}
    <div class="group relative grid {cols} items-center gap-4 px-4 py-2 rounded-xl hover:bg-white/[0.07] {playing ? 'bg-white/[0.09]' : ''}"
         role="row" tabindex="0" ondblclick={() => onplay(i)} onkeydown={(e) => e.key === "Enter" && onplay(i)}>
      <button class="text-center text-[15px] text-white/55 tabular-nums" onclick={() => onplay(i)} title="Play">
        {#if playing && !player.paused}<Icon name="speaker" size={18} class="mx-auto text-accent" />
        {:else}<span class="group-hover:hidden {playing ? 'hidden' : ''}">{i + 1}</span><Icon name="play" size={16} class="mx-auto text-white {playing ? '' : 'hidden group-hover:block'}" />{/if}
      </button>
      <div class="flex items-center gap-3.5 min-w-0">
        <Art track={t} size={46} rounded="rounded-md" />
        <div class="min-w-0">
          <div class="truncate text-[15px] {playing ? 'text-accent' : 'text-white'}">{t.title}</div>
          <button class="block truncate text-[13px] text-white/55 hover:text-white hover:underline max-w-full text-left" onclick={() => nav.go("artist", t.artist)}>{t.artist}</button>
        </div>
      </div>
      {#if showAlbum}<span class="truncate text-[14px] text-white/65">{t.album}</span>{/if}
      {#if !showSource}{:else if st === "Failed"}
        <span class="min-w-0 flex items-center gap-2 text-[13px] text-red-400" title={player.downloads[t.id]?.error ?? ""}>
          <span class="truncate">{player.downloads[t.id]?.error || "Failed"}</span>
          <button class="shrink-0 px-2 py-0.5 rounded-md bg-white/10 hover:bg-white/20 text-white" onclick={() => player.retryDownload(t)}>Retry</button>
        </span>
      {:else}
        <span class="truncate text-[13px] {st === 'Library' ? 'text-white/60' : st.endsWith('…') ? 'text-amber-300' : 'text-red-300/80'}"
              title={player.downloads[t.id]?.error ?? ""}>{st}</span>
      {/if}
      <span class="text-right text-[14px] text-white/65 tabular-nums">{fmtTime(t.duration)}</span>
      <button class="opacity-0 group-hover:opacity-100 {menu === i ? 'opacity-100' : ''} text-white/70 hover:text-white" title="More"
              onclick={(e) => { e.stopPropagation(); menu = menu === i ? -1 : i; }}><Icon name="more" size={20} /></button>
      {#if menu === i}
        <div class="absolute right-4 top-12 z-30 w-52 py-1.5 rounded-xl bg-[#141010] border border-white/10 shadow-2xl text-[14px]" role="menu" tabindex="-1" onclick={(e) => e.stopPropagation()} onkeydown={() => {}}>
          <button class="menu-item" onclick={() => { player.enqueue(t, true); menu = -1; }}>Play next</button>
          <button class="menu-item" onclick={() => { player.enqueue(t); menu = -1; }}>Add to queue</button>
          <button class="menu-item" onclick={() => { player.like(t); menu = -1; }}>{player.liked.has(t.id) ? "Liked ✓" : "Like"}</button>
          <button class="menu-item" onclick={() => { nav.go("artist", t.artist); menu = -1; }}>Go to artist</button>
          {#if t.source === "remote"}<button class="menu-item text-red-300" onclick={() => { player.wrongSong(t); menu = -1; }}>Wrong song</button>{/if}
        </div>
      {/if}
    </div>
  {/each}
</div>

<style>
  .menu-item { display: block; width: 100%; text-align: left; padding: 7px 14px; }
  .menu-item:hover { background: rgb(255 255 255 / 0.08); }
</style>
