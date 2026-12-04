<script lang="ts">
  import { api, type Lyrics } from "../api";
  import { player } from "../player.svelte";
  import { activeLine, parseLrc } from "../pure";

  let lyrics = $state<Lyrics | null>(null);
  let loading = $state(false);
  let box: HTMLDivElement | undefined = $state();
  const lines = $derived(lyrics?.synced ? parseLrc(lyrics.synced) : []);
  const active = $derived(activeLine(lines, player.pos + 0.3));

  $effect(() => {
    const id = player.current?.id;
    lyrics = null;
    if (!id) return;
    loading = true;
    api.lyrics(id).then((l) => { if (player.current?.id === id) lyrics = l; }).catch(() => {}).finally(() => (loading = false));
  });
  $effect(() => {
    if (active < 0 || !box) return;
    box.querySelector(`[data-i="${active}"]`)?.scrollIntoView({ block: "center", behavior: "smooth" });
  });
</script>

<div bind:this={box} class="h-full overflow-y-auto px-10 py-16 text-center">
  {#if !player.current}
    <p class="text-neutral-500">Play a song to see its lyrics.</p>
  {:else if loading}
    <p class="text-neutral-500">Loading lyrics…</p>
  {:else if lines.length}
    {#each lines as l, i}
      <button data-i={i} class="block w-full py-2 text-[30px] font-extrabold tracking-tight transition-colors {i === active ? 'text-white' : i < active ? 'text-white/35' : 'text-white/25'}"
              onclick={() => player.seek(l.time)}>{l.text || "♪"}</button>
    {/each}
  {:else if lyrics?.plain}
    <pre class="whitespace-pre-wrap font-sans text-lg text-neutral-300">{lyrics.plain}</pre>
  {:else}
    <p class="text-neutral-500">No lyrics found on LRCLIB.</p>
  {/if}
</div>
