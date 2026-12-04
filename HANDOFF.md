# Handoff: session history (2026-12-04)

The full original spec is the project brief: Phase 1 server installer, Phase 2 Gateway (FastAPI), Phase 3 Tauri desktop app. See CLAUDE.md for architecture, ports, verified facts and rules.

## Status (end of 2026-12-04)
- **Laptop**: running a hand-made setup described in ENDPOINTS.md (ytm-recs :4610, Navidrome :4533, D:\media). server\install.ps1 is superseded there.
- **Phase 2 Gateway v2**: runs on the main PC (`gateway\install-local.ps1` -> `%USERPROFILE%\Larpify\gateway`). Verified live against the laptop:
  health, merged search, ytm-recs radio for /queue/next, YTM mixes, library albums, remote->library mapping + Navidrome stream (206, 0.25 s).
  NOT yet run: a brand-new download (ytm-recs /download of a song not already on the laptop), /like (changes the real YTM account), /played.
- **Phase 3 desktop**: builds (`npx tauri dev` / `npx tauri build`); starts the Gateway in the background (verified: pythonw child of larpify.exe, /health OK).
  UI not clicked through by Claude (computer use could not target the dev exe).

## What happened on the laptop so far
1. Run 1: winget installs all OK (Deluge has no machine-scope installer, so the retry without scope succeeded). Downloads OK: the Lidarr `plugins` artifact returned 404, so `develop` 3.2.1.5196 was used; Prowlarr 3.1.0.5799, Navidrome v0.65.0. No Soulseek credentials, so slskd was skipped.
   Crashed in Write-ServarrConfig (`$x.Config` was a string). **Fixed**: uses `$x.DocumentElement`. `UrlBase` was dropped because pretty-printing turned the empty value into whitespace.
2. `$PSScriptRoot` was empty in the param default on PS 5.1. **Fixed**: `$ScriptDir` is computed in the script body.
3. Run 2: services deluged, deluge-web, lidarr, prowlarr and navidrome all started. The Deluge step failed: deluge-console printed "Could not connect to daemon ... Password does not match", and deluge-web rejected both the generated password and `deluge`.
   **Fixed (untested on the laptop)**: services are stopped, `core.conf` is edited (download_location, enabled_plugins += Label) and `web.conf` is edited (pwd_salt, pwd_sha1 = sha1(salt+password), verified against Deluge's default hash), then services restart and the script verifies the login through JSON-RPC.
   Also fixed: the Lidarr branch is now recorded in `C:\media\apps\lidarr\larpify-branch.txt`. Run 2 wrongly reported "plugins".
4. Run 3: the user saw a **blank cmd window**. The cause is unknown. Added: an early "starting" line, a "detecting LAN IP" line, and `$req.Abort()` in Get-ServarrUrl (it may have been draining a 100 MB body). Next step: check whether the window title says "Select" (QuickEdit pause) and look at the end of `C:\media\logs\install.log`.

## Resume mechanism
`C:\media\config\install-state.json` records the finished steps: packages, services, deluge, tubifarry. `install.cmd -Fresh` ignores it.

## Still untested
The Tubifarry InstallPlugin call, the Lidarr Deluge client field `musicCategory`, Prowlarr→Lidarr fields (prowlarrUrl, baseUrl, apiKey), Navidrome createAdmin, firewall, power and Defender settings, and the daily task.

## Next
- Click through the app: search, play a library song, play a YouTube song not yet downloaded (watch the queue states), mixes, lyrics, mini player, media keys, tray.
Get Phase 1 to the SUMMARY on the laptop. This now installs the Gateway too (copy server and gateway side by side). Then verify Phase 2 against the real Navidrome, then start Phase 3.
