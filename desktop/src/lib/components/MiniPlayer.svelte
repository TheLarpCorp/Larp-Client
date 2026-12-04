<script lang="ts">
  import { player } from "../player.svelte";
  import { fmtTime } from "../pure";
  import Art from "./Art.svelte";
  import Icon from "./Icon.svelte";
  let { onexpand }: { onexpand: () => void } = $props();
  const dur = $derived(player.dur || player.current?.duration || 0);
</script>

<div class="h-full flex items-center gap-3 px-3 bg-[#070707]">
  <Art track={player.current} size={72} />
  <div class="min-w-0 flex-1">
    <div class="truncate text-sm font-medium">{player.current?.title ?? "Nothing playing"}</div>
    <div class="truncate text-xs text-white/60">{player.current?.artist ?? ""}</div>
    <div class="flex items-center gap-1 mt-1">
      <button class="p-1" onclick={() => player.previous()}><Icon name="prev" size={20} /></button>
      <button class="p-1" onclick={() => player.togglePause()}><Icon name={player.paused ? "play" : "pause"} size={26} /></button>
      <button class="p-1" onclick={() => player.next()}><Icon name="next" size={20} /></button>
      <span class="ml-auto text-[11px] text-white/45 tabular-nums">{fmtTime(player.pos)} / {fmtTime(dur)}</span>
    </div>
  </div>
  <button class="self-start p-1 text-white/45 hover:text-white" title="Back to full window" onclick={onexpand}><Icon name="expand" size={18} /></button>
</div>
