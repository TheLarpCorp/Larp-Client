<script lang="ts">
  import { Spring } from "svelte/motion";
  import { fly } from "svelte/transition";
  import { mp3 } from "./lib/mp3.svelte";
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
  // navbar motion: a glass pill that springs to the active tab, a search box that grows on focus,
  // a settings cog that turns when opened
  let tabEls: Record<string, HTMLButtonElement> = $state({});
  const pillX = new Spring(0, { stiffness: 0.18, damping: 0.7 });
  const pillW = new Spring(0, { stiffness: 0.18, damping: 0.7 });
  let pillReady = $state(false);
  const activeTab = $derived(tabs.find((t) => nav.view === t.id || t.also.includes(nav.view))?.id);
  $effect(() => {
    void width;
    const el = activeTab ? tabEls[activeTab] : undefined;
    if (!el) return;
    const opts = pillReady ? undefined : { instant: true };
    pillX.set(el.offsetLeft, opts);
    pillW.set(el.offsetWidth, opts);
    pillReady = true;
  });
  let searchFocus = $state(false);
  const searchGrow = new Spring(0, { stiffness: 0.2, damping: 0.6 });
  $effect(() => { searchGrow.target = searchFocus ? 1 : 0; });
  const cog = new Spring(0, { stiffness: 0.08, damping: 0.5 });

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

    <header class="panel relative mx-3 mt-3 mb-3 h-[50px] shrink-0 flex items-center gap-1 px-2 !rounded-2xl min-w-0">
      {#if activeTab && pillReady}<span class="absolute top-1/2 -translate-y-1/2 h-8 rounded-xl glass pointer-events-none" style="left:{pillX.current}px; width:{pillW.current}px"></span>{/if}
      {#each tabs as t (t.id)}
        <button bind:this={tabEls[t.id]} class="press relative shrink-0 px-3 lg:px-3.5 h-8 rounded-xl text-[14px] transition-colors duration-200 {activeTab === t.id ? 'text-white font-medium' : 'text-white/65 hover:text-white'}"
                onclick={() => openTab(t.id)}>{t.label}</button>
      {/each}
      <label class="ml-auto min-w-[120px] shrink h-9 flex items-center gap-2 px-3 rounded-xl glass focus-within:bg-white/[0.14] text-white/60" style="width:{340 + searchGrow.current * 60}px; box-shadow: 0 0 0 {searchGrow.current * 2}px rgb(212 42 42 / {searchGrow.current * 0.45})">
        <Icon name="search" size={17} />
        <input id="search" bind:value={q} oninput={onSearch} onfocus={() => { searchFocus = true; if (q.trim()) nav.go("search"); }} onblur={() => (searchFocus = false)}
               onkeydown={(e) => { if (e.key === "Enter") { nav.query = q.trim(); nav.go("search"); } if (e.key === "Escape") (e.currentTarget as HTMLInputElement).blur(); }}
               placeholder="What do you want to listen to?" class="flex-1 min-w-0 bg-transparent outline-none text-white placeholder:text-white/50 text-[14px]" />
      </label>
      <button class="press w-9 h-9 shrink-0 rounded-xl glass hover:bg-white/[0.14] grid place-items-center text-white/80 {right === 'queue' ? 'text-accent' : ''}" title="Up next"
              onclick={() => (right = right === "queue" ? "artists" : "queue")}><Icon name="more" size={18} /></button>
      <button class="relative press w-9 h-9 shrink-0 rounded-xl glass hover:bg-white/[0.14] grid place-items-center text-white/80" title="Settings" onclick={() => { cog.target += 120; nav.go("settings"); }}>
        <span class="block" style="transform: rotate({cog.current}deg)"><Icon name="settings" size={18} /></span>
        {#if !player.online || player.sidecarError}<span class="absolute top-2 right-2 w-2 h-2 rounded-full bg-accent"></span>{/if}
      </button>
    </header>

    {#if !player.online}
      <div class="relative mx-6 mb-2 rounded-xl bg-amber-500/15 text-amber-100 text-sm px-4 py-2 flex justify-between">
        <span>Can't reach the gateway at {player.gatewayUrl}. Retrying… Songs that are already playing continue.</span>
        <button class="underline" onclick={() => nav.go("settings")}>Settings</button>
      </div>
    {/if}
    {#if player.online && player.laptop && (!player.laptop.navidrome || !player.laptop.ytm_recs)}
      <div class="relative mx-6 mb-2 rounded-xl bg-amber-500/15 text-amber-100 text-sm px-4 py-2">
        The server laptop isn't answering:
        {[!player.laptop.navidrome && "library (Navidrome)", !player.laptop.ytm_recs && "YouTube Music (ytm-recs)"].filter(Boolean).join(" and ")}.
        Check that the laptop is on and its services are running. Retrying every 20 s.
      </div>
    {/if}
    {#each Object.entries(mp3.state) as [id, m] (id)}
      <div class="relative mx-6 mb-2 rounded-xl text-sm px-4 py-2 flex items-center gap-3 truncate
                  {m.kind === 'error' ? 'bg-red-500/15 text-red-100' : m.kind === 'saved' ? 'bg-emerald-500/15 text-emerald-100' : 'panel text-white/85'}">
        {#if m.kind === "pending"}<span class="w-4 h-4 shrink-0 rounded-full border-2 border-white/25 border-t-white animate-spin"></span>{/if}
        <span class="truncate" title={m.text}>{m.kind === "error" ? "MP3 download failed: " : ""}{m.text}</span>
      </div>
    {/each}
    {#if player.error}<div class="relative mx-6 mb-2 rounded-xl bg-red-500/15 text-red-100 text-sm px-4 py-2 truncate">{player.error}</div>{/if}

    <div class="relative flex-1 flex min-h-0 gap-3 pr-3 pb-3">
      <Sidebar bind:collapsed narrow={width < 1000} />
      <main class="panel flex-1 min-w-0 overflow-y-auto overflow-x-hidden">
        {#key nav.view + (nav.id ?? "")}<div class="h-full" in:fly={{ y: 10, duration: 220 }}>
        {#if nav.view === "home"}<Home />
        {:else if nav.view === "search"}<Search />
        {:else if nav.view === "playlists"}<Playlists />
        {:else if nav.view === "albums"}<Albums />
        {:else if nav.view === "artists"}<Artists />
        {:else if nav.view === "album"}<Album id={nav.id} />
        {:else if nav.view === "artist"}<Artist name={nav.id} />
        {:else if nav.view === "lyrics"}<Lyrics />
        {:else}<Settings />{/if}
        </div>{/key}
      </main>
      {#if width >= 1200 || right === "queue"}<RightPanel bind:mode={right} />{/if}
    </div>
    <PlayerBar compact={width < 1200} queueOpen={right === "queue"} onqueue={() => (right = right === "queue" ? "artists" : "queue")} onmini={() => setMini(true)} />
  </div>
{/if}
