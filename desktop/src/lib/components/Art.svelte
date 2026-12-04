<script lang="ts">
  import type { Track } from "../api";
  import { player } from "../player.svelte";
  import { absoluteArt } from "../pure";
  let { track = null, src = "", size = 48, rounded = "rounded-lg", big = false, class: cls = "" }:
    { track?: Track | null; src?: string; size?: number; rounded?: string; big?: boolean; class?: string } = $props();
  const url = $derived.by(() => {
    const u = src ? absoluteArt(player.gatewayUrl, src) : player.art(track);
    return big && u.includes("/art/") && !u.includes("?") ? `${u}?size=600` : u;
  });
  let broken = $state(false);
  $effect(() => { url; broken = false; });
</script>

{#if url && !broken}
  <img src={url} alt="" class="{rounded} {cls} object-cover shrink-0 bg-white/5" style={size ? `width:${size}px;height:${size}px` : ""} onerror={() => (broken = true)} loading="lazy" draggable="false" />
{:else}
  <div class="{rounded} {cls} shrink-0 bg-white/[0.06] grid place-items-center text-white/50" style={size ? `width:${size}px;height:${size}px` : ""}>
    <svg width="40%" height="40%" viewBox="0 0 24 24" fill="currentColor"><path d="M9 18.5V6l11-2.5V16a2.5 2.5 0 11-1.5-2.3V7.3L10.5 9v9.5a2.5 2.5 0 11-1.5-2.3z" /></svg>
  </div>
{/if}
