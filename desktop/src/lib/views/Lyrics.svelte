<script lang="ts">
  // Lyrics: karaoke (word-by-word fill, from LRCLIB's word-timed lyricsfile) when available,
  // else line-synced LRC, else plain text. Click a line to jump there.
  import { onDestroy } from "svelte";
  import { api, type Lyrics } from "../api";
  import { player } from "../player.svelte";
  import { activeLine, fillFraction, parseLrc, smoothPos } from "../pure";

  let lyrics = $state<Lyrics | null>(null);
  let loading = $state(false);
  let box: HTMLDivElement | undefined = $state();

  // smooth clock (mpv reports a few times a second; words need ~60 fps)
  let t = $state(0);
  let raf = 0;
  const tick = () => {
    t = smoothPos(player.pos, player.posAt, performance.now(), player.paused);
    raf = requestAnimationFrame(tick);
  };
  raf = requestAnimationFrame(tick);
  onDestroy(() => cancelAnimationFrame(raf));

  const karaoke = $derived(lyrics?.karaoke ?? null);
  const lrc = $derived(!karaoke && lyrics?.synced ? parseLrc(lyrics.synced) : []);
  const starts = $derived(karaoke ? karaoke.map((l) => ({ time: l.start, text: l.text })) : lrc);
  const LEAD = 0.15; // light words a touch early so they feel on the beat
  const active = $derived(activeLine(starts, t + LEAD));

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

<div bind:this={box} class="h-full overflow-y-auto px-10 py-[30vh] text-center">
  {#if !player.current}
    <p class="text-white/45">Play a song to see its lyrics.</p>
  {:else if loading}
    <p class="text-white/45">Loading lyrics…</p>
  {:else if karaoke}
    {#each karaoke as line, i}
      <button data-i={i} class="block w-full py-2.5 text-[32px] leading-tight font-extrabold tracking-tight transition-[opacity,transform] duration-300
                     {i === active ? 'opacity-100 scale-[1.02]' : i < active ? 'opacity-40' : 'opacity-30'}"
              onclick={() => player.seek(line.start)}>
        {#if i === active}
          {#each line.words as w}
            <span class="kw" style="--f:{(fillFraction(w.start, w.end, t + LEAD) * 100).toFixed(1)}%">{w.text}</span>
          {/each}
        {:else}
          <span class={i < active ? "text-white" : "text-white/80"}>{line.text || "♪"}</span>
        {/if}
      </button>
    {/each}
  {:else if lrc.length}
    {#each lrc as l, i}
      <button data-i={i} class="block w-full py-2.5 text-[30px] font-extrabold tracking-tight transition-colors {i === active ? 'text-white' : i < active ? 'text-white/35' : 'text-white/25'}"
              onclick={() => player.seek(l.time)}>{l.text || "♪"}</button>
    {/each}
  {:else if lyrics?.plain}
    <pre class="whitespace-pre-wrap font-sans text-lg text-white/80">{lyrics.plain}</pre>
  {:else}
    <p class="text-white/45">No lyrics found on LRCLIB.</p>
  {/if}
</div>

<style>
  /* a word fills left to right as it is sung: sung part solid white, the rest faint */
  .kw {
    background: linear-gradient(90deg, #fff var(--f), rgb(255 255 255 / 0.3) var(--f));
    -webkit-background-clip: text;
    background-clip: text;
    color: transparent;
    white-space: pre-wrap;
  }
</style>
