<script lang="ts">
  // Like button with a spring "pop" and a small burst of hearts when a song gets liked.
  import { Spring } from "svelte/motion";
  import type { Track } from "../api";
  import { player } from "../player.svelte";
  import Icon from "./Icon.svelte";
  let { track, size = 20 }: { track: Track; size?: number } = $props();
  const scale = new Spring(1, { stiffness: 0.22, damping: 0.35 });
  let burst = $state(0);
  const liked = $derived(player.liked.has(track.id));

  async function click() {
    scale.set(0.7, { instant: true });
    scale.target = 1;
    if (!liked) burst++;
    await player.like(track);
  }
</script>

<button class="relative p-1.5 {liked ? 'text-accent' : 'text-white/70 hover:text-white'}" title="Like (also on YouTube Music)" onclick={click}>
  <span class="block" style="transform: scale({scale.current})"><Icon name="heartFill" {size} /></span>
  {#key burst}
    {#if burst}
      {#each [-60, -20, 20, 60] as a, i}
        <span class="heart-bit" style="--a:{a}deg; --d:{i * 40}ms"><Icon name="heartFill" size={9} /></span>
      {/each}
    {/if}
  {/key}
</button>

<style>
  .heart-bit {
    position: absolute; left: 50%; top: 50%; color: var(--color-accent); pointer-events: none; opacity: 0;
    animation: bit 650ms cubic-bezier(.2,.7,.3,1) var(--d) forwards;
  }
  @keyframes bit {
    0%   { opacity: 1; transform: translate(-50%, -50%) rotate(var(--a)) translateY(0) scale(.6); }
    100% { opacity: 0; transform: translate(-50%, -50%) rotate(var(--a)) translateY(-26px) scale(1); }
  }
</style>
