# Larpify desktop (Phase 3)

Tauri 2 + Svelte 5 + TypeScript + Tailwind 4; Rust backend with libmpv (playback), souvlaki (media keys / Windows overlay), reqwest (Gateway client + SSE).

## How it fits together
```
Larpify.exe ──starts in background──> Gateway (127.0.0.1:4600, %USERPROFILE%\Larpify\gateway)
     │ mpv plays http://127.0.0.1:4600/stream/<id>          │
     └──────────── commands / SSE ──────────────────────────┤
                                                             ├─> laptop Navidrome :4533 (library, streaming)
                                                             └─> laptop ytm-recs  :4610 (search, radio, mixes, downloads)
```
Songs not yet in the library are downloaded **on the laptop** (ytm-recs) and then played from Navidrome; nothing is stored on this PC.

## Prerequisites (this PC)
- Rust stable **x86_64-pc-windows-gnu** + MinGW-w64 gcc on PATH (this repo was built with WinLibs GCC 16.1); Node 24.
- WebView2 runtime (ships with Windows 11).

## Setup and build
```powershell
cd gateway; .\install-local.ps1            # once: Gateway into %USERPROFILE%\Larpify\gateway (asks for the Navidrome password)
cd ..\desktop
npm ci
powershell -ExecutionPolicy Bypass -File scripts\fetch-libmpv.ps1   # libmpv-2.dll + libmpv.dll.a into src-tauri\libmpv
npm test; npm run check                    # pure-logic tests, type check
npx tauri dev                              # run
npx tauri build                            # -> src-tauri\target\release\bundle\nsis\Larpify_0.1.0_x64-setup.exe
```

## Notes
- `crate-type = ["rlib"]` only: MinGW cannot link the cdylib (more than 65,535 exports), and mobile is out of scope.
- Closing the window keeps playing in the tray; Quit (tray menu) stops the app and the background Gateway.
- Settings are saved in `%APPDATA%\local.larpify.desktop\settings.json` (`gateway_url`, `gateway_dir`, `volume`).
