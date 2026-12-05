<script lang="ts">
  import { api } from "../api";
  import { player } from "../player.svelte";
  let url = $state(player.gatewayUrl);
  let msg = $state("");
  let busy = $state(false);
  let dir = $state("");
  api.settings().then((s) => (dir = s.gateway_dir));

  async function save() {
    busy = true; msg = "";
    try {
      player.gatewayUrl = await api.setGatewayUrl(url);
      url = player.gatewayUrl;
      const h = await api.health();
      msg = `Connected. Laptop library (Navidrome): ${h.navidrome ? "OK" : "unreachable"}. YouTube Music (ytm-recs): ${h.ytm_recs ? "OK" : "unreachable"}.`;
      player.online = true;
    } catch (e) {
      msg = `Saved, but the gateway did not answer: ${e}`;
    } finally { busy = false; }
  }
</script>

<div class="px-8 pt-8 max-w-2xl space-y-5">
  <h1 class="text-[44px] font-extrabold tracking-tight leading-[1.2] pb-1">Settings</h1>
  <label class="block">
    <span class="text-sm text-white/60">Gateway URL</span>
    <input bind:value={url} class="mt-1 w-full px-3 py-2 rounded-xl bg-white/[0.07] h-11 outline-none focus:bg-white/[0.12]" placeholder="http://127.0.0.1:4600" />
  </label>
  <div class="flex gap-2">
    <button disabled={busy} class="px-5 h-11 rounded-xl play-orb font-medium disabled:opacity-50" onclick={save}>Save &amp; test</button>
  </div>
  {#if msg}<p class="text-sm text-white/80">{msg}</p>{/if}
  {#if player.sidecarError}<p class="text-sm text-amber-300">{player.sidecarError}</p>{/if}
  <p class="text-xs text-white/45">The gateway runs on this PC, in the background: the app starts it from {dir} and stops it when you quit.
    It talks to the laptop (Navidrome and ytm-recs, address from .env.local). Keep the default URL unless you run it elsewhere.</p>
</div>
