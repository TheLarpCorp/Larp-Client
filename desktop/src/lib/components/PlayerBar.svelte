<script lang="ts">
  import { player } from "../player.svelte";
  import { nav } from "../nav.svelte";
  import { fmtTime } from "../pure";
  import Art from "./Art.svelte";
  import Icon from "./Icon.svelte";
  import HeartButton from "./HeartButton.svelte";
  import Mp3Button from "./Mp3Button.svelte";
  import { pulse } from "../pulse";
  let { onqueue, onmini, queueOpen, compact = false }: { onqueue: () => void; onmini: () => void; queueOpen: boolean; compact?: boolean } = $props();
  let dragging = $state(false);
  let dragPos = $state(0);
  let lastVol = 70;
  const shown = $derived(dragging ? dragPos : player.pos);
  const dur = $derived(player.dur || player.current?.duration || 0);
  const t = $derived(player.current);
  const dl = $derived(t ? player.downloads[t.id] : undefined);
  const fetching = $derived(!!t && player.pos === 0 && player.isFetching(t));
  const pct = $derived(dur ? Math.min(100, (shown / dur) * 100) : 0);
</script>

<footer class="relative h-[104px] shrink-0 flex items-center px-6 gap-6 border-t border-white/[0.08] bg-white/[0.04] backdrop-blur-2xl overflow-hidden">
  <div class="relative flex items-center gap-4 min-w-0 {compact ? 'w-[230px]' : 'w-[300px]'} shrink-0">
    {#if t}
      <div class={fetching ? "skel rounded-lg" : ""}><Art track={t} size={compact ? 56 : 76} rounded="rounded-lg" /></div>
      <div class="min-w-0 {fetching ? 'flex flex-col gap-1.5' : ''}">
        <div class="truncate text-[17px] {fetching ? 'skel w-fit max-w-full' : ''}">{t.title}</div>
        <button class="block truncate text-[14px] text-white/60 hover:underline max-w-full text-left {fetching ? 'skel w-fit' : ''}" onclick={() => nav.go("artist", t.artist)}>{t.artist}</button>
        {#if dl?.status === "error"}<button class="text-[12px] px-2 py-0.5 rounded-md bg-white/10 hover:bg-white/20" onclick={() => player.retryDownload(t)}>Retry</button>{/if}
      </div>
      <span class="ml-3"><HeartButton track={t} /></span>
      {#if t.source === "remote"}<button class="p-1.5 text-white/40 hover:text-white" title="Wrong song (find another YouTube match)" onclick={() => player.wrongSong()}><Icon name="flag" size={18} /></button>{/if}
    {:else}
      <span class="text-[15px] text-white/40">Nothing playing</span>
    {/if}
  </div>

  <div class="relative flex-1 min-w-0 flex items-center gap-4 lg:gap-5">
    <button class="text-white/80 hover:text-white" title="Previous" onclick={() => player.previous()}><Icon name="prev" size={24} /></button>
    <button use:pulse class="relative w-[60px] h-[60px] shrink-0 rounded-full play-orb grid place-items-center" title="Play/Pause" onclick={() => player.togglePause()}>
      <Icon name={player.paused ? "play" : "pause"} size={24}  /></button>
    <button class="text-white/80 hover:text-white" title="Next" onclick={() => player.next()}><Icon name="next" size={24} /></button>
    <span class="max-[900px]:hidden ml-2 w-11 shrink-0 text-right text-[15px] text-white/70 tabular-nums">{fmtTime(shown)}</span>
    <input type="range" class="slim flex-1 min-w-10" min="0" max={dur || 1} step="0.1" value={shown} disabled={!t} style="--p:{pct}%"
           oninput={(e) => { dragging = true; dragPos = +e.currentTarget.value; }}
           onchange={(e) => { dragging = false; player.seek(+e.currentTarget.value); }} />
    <span class="max-[900px]:hidden w-11 shrink-0 text-[15px] text-white/70 tabular-nums">{fmtTime(dur)}</span>
  </div>

  <div class="relative shrink-0 flex items-center justify-end gap-4 text-white/70">
    <button class="hover:text-white {player.shuffle ? 'text-accent' : ''}" title="Shuffle" onclick={() => player.toggleShuffle()}><Icon name="shuffle" size={22} /></button>
    <button class="hover:text-white {player.repeat !== 'off' ? 'text-accent' : ''}" title="Repeat: {player.repeat}" onclick={() => player.cycleRepeat()}>
      <Icon name={player.repeat === "one" ? "repeatOne" : "repeat"} size={22} /></button>
    <div class="group flex items-center gap-2">
      <button class="hover:text-white" title="Mute" onclick={() => { if (player.volume) { lastVol = player.volume; player.setVolume(0); } else player.setVolume(lastVol); }}>
        <Icon name={player.volume ? "volume" : "mute"} size={22} /></button>
      <input type="range" class="slim w-0 group-hover:w-24 transition-[width] {compact ? 'hidden' : ''}" min="0" max="100" value={player.volume} style="--p:{player.volume}%"
             oninput={(e) => player.setVolume(+e.currentTarget.value)} />
    </div>
    {#if t}<Mp3Button track={t} />{/if}
    {#if !compact}<button class="hover:text-white {nav.view === 'lyrics' ? 'text-accent' : ''}" title="Lyrics" onclick={() => (nav.view === "lyrics" ? nav.back() : nav.go("lyrics"))}><Icon name="lyrics" size={22} /></button>{/if}
    <button class="hover:text-white {queueOpen ? 'text-accent' : ''}" title="Up next" onclick={onqueue}><Icon name="queue" size={22} /></button>
    <button class="{compact ? 'ml-1' : 'ml-6'} hover:text-white" title="Mini player" onclick={onmini}><Icon name="expand" size={22} /></button>
  </div>
</footer>
