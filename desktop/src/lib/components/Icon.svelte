<script lang="ts">
  // Line icons (24px grid, stroke) in the style of the reference; filled ones marked `f:`.
  const S: Record<string, string> = {
    play: "f:M8 5.14v13.72a1 1 0 001.53.85l10.6-6.86a1 1 0 000-1.7L9.53 4.29A1 1 0 008 5.14z",
    pause: "f:M6 4h4v16H6zM14 4h4v16h-4z",
    next: "f:M5 5.5v13a1 1 0 001.55.83L16 13v6h2V5h-2v6L6.55 4.67A1 1 0 005 5.5z",
    prev: "f:M19 5.5v13a1 1 0 01-1.55.83L8 13v6H6V5h2v6l9.45-6.33A1 1 0 0119 5.5z",
    shuffle: "M16 3h5v5M4 20 21 3M21 16v5h-5M15 15l6 6M4 4l5 5",
    repeat: "M17 2l4 4-4 4M3 11V9a3 3 0 013-3h15M7 22l-4-4 4-4M21 13v2a3 3 0 01-3 3H3",
    repeatOne: "M17 2l4 4-4 4M3 11V9a3 3 0 013-3h15M7 22l-4-4 4-4M21 13v2a3 3 0 01-3 3H3M11 10h1v4",
    download: "M12 3v12M7 10l5 5 5-5M5 21h14",
    heart: "M20.8 4.6a5.5 5.5 0 00-7.8 0L12 5.7l-1-1.1a5.5 5.5 0 00-7.8 7.8L12 21.2l8.8-8.8a5.5 5.5 0 000-7.8z",
    heartFill: "f:M20.8 4.6a5.5 5.5 0 00-7.8 0L12 5.7l-1-1.1a5.5 5.5 0 00-7.8 7.8L12 21.2l8.8-8.8a5.5 5.5 0 000-7.8z",
    volume: "M11 5 6 9H2v6h4l5 4zM15.5 8.5a5 5 0 010 7M19 5a10 10 0 010 14",
    mute: "M11 5 6 9H2v6h4l5 4zM22 9l-6 6M16 9l6 6",
    search: "M11 4a7 7 0 100 14 7 7 0 000-14zM21 21l-5-5",
    settings: "M12 15a3 3 0 100-6 3 3 0 000 6zM19.4 15a1.7 1.7 0 00.3 1.8l.1.1a2 2 0 11-2.8 2.8l-.1-.1a1.7 1.7 0 00-1.8-.3 1.7 1.7 0 00-1 1.5V21a2 2 0 01-4 0v-.1a1.7 1.7 0 00-1.1-1.5 1.7 1.7 0 00-1.8.3l-.1.1a2 2 0 11-2.8-2.8l.1-.1a1.7 1.7 0 00.3-1.8 1.7 1.7 0 00-1.5-1H3a2 2 0 010-4h.1a1.7 1.7 0 001.5-1.1 1.7 1.7 0 00-.3-1.8l-.1-.1a2 2 0 112.8-2.8l.1.1a1.7 1.7 0 001.8.3H9a1.7 1.7 0 001-1.5V3a2 2 0 014 0v.1a1.7 1.7 0 001 1.5 1.7 1.7 0 001.8-.3l.1-.1a2 2 0 112.8 2.8l-.1.1a1.7 1.7 0 00-.3 1.8V9a1.7 1.7 0 001.5 1H21a2 2 0 010 4h-.1a1.7 1.7 0 00-1.5 1z",
    queue: "M3 6h13M3 12h13M3 18h8M18 15V5l4 2M18 15a2.5 2.5 0 11-2.5 2.5",
    lyrics: "M4 6h16M4 11h16M4 16h10",
    mini: "M4 14v6h6M20 10V4h-6M4 20l7-7M20 4l-7 7",
    expand: "M15 3h6v6M9 21H3v-6M21 3l-7 7M3 21l7-7",
    close: "M18 6 6 18M6 6l12 12",
    flag: "M4 22V4s2-1 5-1 5 2 8 2 3-1 3-1v11s-1 1-3 1-5-2-8-2-5 1-5 1",
    add: "M12 5v14M5 12h14",
    radio: "M4.9 19.1a10 10 0 010-14.2M19.1 4.9a10 10 0 010 14.2M7.8 16.2a6 6 0 010-8.4M16.2 7.8a6 6 0 010 8.4M12 13a1 1 0 100-2 1 1 0 000 2z",
    check: "M20 6 9 17l-5-5",
    more: "f:M5 10.5a1.5 1.5 0 100 3 1.5 1.5 0 000-3zm7 0a1.5 1.5 0 100 3 1.5 1.5 0 000-3zm7 0a1.5 1.5 0 100 3 1.5 1.5 0 000-3z",
    pin: "M12 17v5M9 10.8V4h6v6.8l3 3.2v2H6v-2z",
    recent: "M3 6h12M3 12h9M3 18h6M17 10v8M14 15l3 3 3-3",
    collapse: "M4 4v16M20 12H9M13 7l-5 5 5 5",
    uncollapse: "M20 4v16M4 12h11M11 7l5 5-5 5",
    note: "f:M9 18.5V6l11-2.5V16a2.5 2.5 0 11-1.5-2.3V7.3L10.5 9v9.5a2.5 2.5 0 11-1.5-2.3z",
    speaker: "f:M11 5 6 9H2v6h4l5 4zM15.5 8.5a5 5 0 010 7l-1-1a3.6 3.6 0 000-5z",
    back: "M15 18l-6-6 6-6",
    user: "M20 21a8 8 0 00-16 0M12 13a5 5 0 100-10 5 5 0 000 10z",
    disc: "M12 22a10 10 0 100-20 10 10 0 000 20zM12 15a3 3 0 100-6 3 3 0 000 6z",
    cloud: "M17.5 19H8a6 6 0 115.7-8h.3a4.5 4.5 0 013.5 8z",
  };
  let { name, size = 24, class: cls = "", stroke = 1.8 }: { name: string; size?: number; class?: string; stroke?: number } = $props();
  const raw = $derived(S[name] ?? "");
  const filled = $derived(raw.startsWith("f:"));
  const d = $derived(filled ? raw.slice(2) : raw);
</script>

{#if filled}
  <svg width={size} height={size} viewBox="0 0 24 24" fill="currentColor" class="shrink-0 {cls}" aria-hidden="true"><path {d} /></svg>
{:else}
  <svg width={size} height={size} viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width={stroke} stroke-linecap="round" stroke-linejoin="round" class="shrink-0 {cls}" aria-hidden="true"><path {d} /></svg>
{/if}
