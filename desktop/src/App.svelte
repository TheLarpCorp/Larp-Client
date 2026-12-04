<script lang="ts">
  import { onMount } from "svelte";
  import { api } from "./lib/api";
  import { player } from "./lib/player.svelte";
  import { lib, nav, type View } from "./lib/nav.svelte";
  import Icon from "./lib/components/Icon.svelte";
  import PlayerBar from "./lib/components/PlayerBar.svelte";
  import Sidebar from "./lib/components/Sidebar.svelte";
  import RightPanel from "./lib/components/RightPanel.svelte";
  import MiniPlayer from "./lib/components/MiniPlayer.svelte";
  import Home from "./lib/views/Home.svelte";
  import Search from "./lib/views/Search.svelte";
  import Playlists from "./lib/views/Playlists.svelte";
  import Albums from "./lib/views/Albums.svelte";
  import Artists from "./lib/views/Artists.svelte";
  import Album from "./lib/views/Album.svelte";
  import Artist from "./lib/views/Artist.svelte";
  import Lyrics from "./lib/views/Lyrics.svelte";
  import Settings from "./lib/views/Settings.svelte";

  let mini = $state(false);
  let ready = $state(false);
  let collapsed = $state(false);
  let right = $state<"artists" | "queue">("artists");
  let q = $state("");
  let width = $state(1480);
  let timer: ReturnType<typeof setTimeout> | undefined;

  onMount(async () => {
    await player.init();
    ready = true;
  });
  $effect(() => { if (player.online) lib.load(); });

  async function setMini(on: boolean) {
    mini = on;
    await api.setMini(on);
  }
  function onKey(e: KeyboardEvent) {
    if ((e.target as HTMLElement).tagName === "INPUT") return;
    if (e.code === "Space") { e.preventDefault(); player.togglePause(); }
    if (e.key === "/" || (e.ctrlKey && e.key === "k")) { e.preventDefault(); document.getElementById("search")?.focus(); }
  }
  function onSearch() {
    clearTimeout(timer);
    timer = setTimeout(() => {
      nav.query = q.trim();
      if (nav.query && nav.view !== "search") nav.go("search");
    }, 300);
  }

  const tabs: { id: View; label: string; also: View[] }[] = [
    { id: "home", label: "Home", also: [] },
    { id: "playlists", label: "Playlists", also: [] },
    { id: "albums", label: "Albums", also: ["album"] },
    { id: "artists", label: "Artists", also: ["artist"] },
  ];
  // first playlist when "Playlists" is opened without one chosen
  function openTab(id: View) {
    if (id === "playlists") nav.go("playlists", nav.view === "playlists" ? nav.id : lib.playlists[0]?.key ?? "liked");
    else nav.go(id);
  }
</script>

<svelte:window onkeydown={onKey} bind:innerWidth={width} />

{#if !ready}
  <div class="h-full grid place-items-center text-white/40">Starting…</div>
{:else if mini}
  <MiniPlayer onexpand={() => setMini(false)} />
{:else}
  <div class="h-full flex flex-col bg-[#070707] relative">
    <!-- ambient tint from the current cover -->
    <!-- backdrop the glass panels blur: the current cover, heavily blurred -->
    <div class="pointer-events-none absolute inset-0 overflow-hidden">
      {#if player.current?.art_url}
        <img src={player.art(player.current)} alt="" class="absolute inset-0 w-full h-full object-cover opacity-30 blur-[90px] scale-125" />
      {/if}
      <div class="absolute inset-0 bg-[#050505]/70"></div>
    </div>

    <header class="relative h-[76px] shrink-0 flex items-center gap-2 px-6 min-w-0">
      <img src="/logo.svg" alt="Larpify" class="w-12 h-12 shrink-0 mr-2 lg:mr-4" draggable="false" />
      {#each tabs as t (t.id)}
        <button class="shrink-0 px-3 lg:px-4 h-10 rounded-xl text-[16px] lg:text-[17px] {nav.view === t.id || t.also.includes(nav.view) ? 'glass text-white font-medium' : 'text-white/75 hover:text-white border border-transparent'}"
                onclick={() => openTab(t.id)}>{t.label}</button>
      {/each}
      <label class="ml-auto w-[470px] min-w-[120px] shrink h-12 flex items-center gap-3 px-4 rounded-xl glass focus-within:bg-white/[0.14] text-white/60">
        <Icon name="search" size={22} />
        <input id="search" bind:value={q} oninput={onSearch} onfocus={() => q.trim() && nav.go("search")}
               onkeydown={(e) => { if (e.key === "Enter") { nav.query = q.trim(); nav.go("search"); } if (e.key === "Escape") (e.currentTarget as HTMLInputElement).blur(); }}
               placeholder="What do you want to listen to?" class="flex-1 min-w-0 bg-transparent outline-none text-[17px] text-white placeholder:text-white/50" />
      </label>
      <button class="w-12 h-12 shrink-0 rounded-xl glass hover:bg-white/[0.14] grid place-items-center text-white/80 {right === 'queue' ? 'text-accent' : ''}" title="Up next"
              onclick={() => (right = right === "queue" ? "artists" : "queue")}><Icon name="more" size={22} /></button>
      <button class="relative w-12 h-12 shrink-0 rounded-xl glass hover:bg-white/[0.14] grid place-items-center text-white/80" title="Settings" onclick={() => nav.go("settings")}>
        <Icon name="settings" size={22} />
        {#if !player.online || player.sidecarError}<span class="absolute top-3 right-3 w-2 h-2 rounded-full bg-accent"></span>{/if}
      </button>
    </header>

    {#if !player.online}
      <div class="relative mx-6 mb-2 rounded-xl bg-amber-500/15 text-amber-100 text-sm px-4 py-2 flex justify-between">
        <span>Can't reach the gateway at {player.gatewayUrl}. Retrying… Songs that are already playing continue.</span>
        <button class="underline" onclick={() => nav.go("settings")}>Settings</button>
      </div>
    {/if}
    {#if player.error}<div class="relative mx-6 mb-2 rounded-xl bg-red-500/15 text-red-100 text-sm px-4 py-2 truncate">{player.error}</div>{/if}

    <div class="relative flex-1 flex min-h-0 gap-3 pr-3 pb-3">
      <Sidebar bind:collapsed narrow={width < 1000} />
      <main class="panel flex-1 min-w-0 overflow-y-auto overflow-x-hidden">
        {#if nav.view === "home"}<Home />
        {:else if nav.view === "search"}<Search />
        {:else if nav.view === "playlists"}<Playlists />
        {:else if nav.view === "albums"}<Albums />
        {:else if nav.view === "artists"}<Artists />
        {:else if nav.view === "album"}<Album id={nav.id} />
        {:else if nav.view === "artist"}<Artist name={nav.id} />
        {:else if nav.view === "lyrics"}<Lyrics />
        {:else}<Settings />{/if}
      </main>
      {#if width >= 1200 || right === "queue"}<RightPanel bind:mode={right} />{/if}
    </div>
    <PlayerBar compact={width < 1200} queueOpen={right === "queue"} onqueue={() => (right = right === "queue" ? "artists" : "queue")} onmini={() => setMini(true)} />
  </div>
{/if}
