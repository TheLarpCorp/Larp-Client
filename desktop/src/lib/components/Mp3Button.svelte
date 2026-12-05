<script lang="ts">
  // "Download MP3" for the playing song (ytm-recs /downloadsong via the Gateway). The laptop may need a minute to fetch
  // the song first; playback is untouched meanwhile. One download per song at a time.
  import type { Track } from "../api";
  import Icon from "./Icon.svelte";
  import { mp3 } from "../mp3.svelte";
  let { track }: { track: Track } = $props();

  const st = $derived(mp3.state[track.id]);
</script>

  <div class="relative">
    <button class="grid place-items-center {st?.kind === 'pending' ? 'text-white' : 'hover:text-white'}" disabled={st?.kind === "pending"}
            title={st?.kind === "pending" ? "Preparing MP3…" : "Download MP3"} onclick={() => mp3.download(track)}>
      {#if st?.kind === "pending"}<span class="block w-[20px] h-[20px] rounded-full border-2 border-white/25 border-t-white animate-spin"></span>
      {:else}<Icon name="download" size={22} />{/if}
    </button>
  </div>
