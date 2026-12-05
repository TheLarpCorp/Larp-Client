<script lang="ts">
  // Big banner: cover art as a dark full-bleed background, huge title, glowing play orb.
  import type { Snippet } from "svelte";
  import { player } from "../player.svelte";
  import { absoluteArt } from "../pure";
  import Icon from "./Icon.svelte";
  import { pulse } from "../pulse";
  let { title, meta = "", art = "", onplay, busy = false, height = 264, actions }:
    { title: string; meta?: string; art?: string; onplay?: () => void; busy?: boolean; height?: number; actions?: Snippet } = $props();
  const bg = $derived.by(() => {
    const u = absoluteArt(player.gatewayUrl, art);
    return u.includes("/art/") && !u.includes("?") ? `${u}?size=1000` : u;
  });
</script>

<div class="relative overflow-hidden rounded-t-[18px] shrink-0" style="height:{height}px">
  {#if bg}
    <img src={bg} alt="" class="absolute inset-0 w-full h-full object-cover scale-110 blur-[3px] opacity-60" draggable="false" />
  {:else}
    <div class="absolute inset-0 bg-white/[0.04]"></div>
  {/if}
  <div class="absolute inset-0 bg-black/45"></div>

  <div class="relative h-full flex flex-col px-8 pt-8 pb-5">
    <h1 class="text-[64px] leading-[1.2] pb-1 font-extrabold tracking-tight drop-shadow-lg truncate pr-48">{title}</h1>
    {#if meta}<p class="mt-4 text-[15px] text-white/75">{meta}</p>{/if}
    <div class="mt-auto flex items-center gap-4 text-white/80">
      {#if actions}{@render actions()}{/if}
    </div>
  </div>
  {#if onplay}
    <button use:pulse class="play-orb absolute right-12 top-1/2 -translate-y-1/2 w-[72px] h-[72px] rounded-full grid place-items-center disabled:opacity-60"
            disabled={busy} onclick={onplay} title="Play">
      <Icon name="play" size={30} />
    </button>
  {/if}
</div>
