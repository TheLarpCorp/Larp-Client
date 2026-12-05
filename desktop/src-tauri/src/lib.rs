mod discord;
mod gateway;
mod media;
mod mp3;
mod player;
mod sidecar;

use std::path::PathBuf;
use std::sync::Mutex;

use serde::{Deserialize, Serialize};
use serde_json::{json, Value};
use tauri::menu::{Menu, MenuItem};
use tauri::tray::{MouseButton, MouseButtonState, TrayIconBuilder, TrayIconEvent};
use tauri::{AppHandle, Emitter, LogicalSize, Manager, RunEvent, State, WindowEvent};

use gateway::Gateway;
use media::Media;
use player::Player;
use sidecar::Sidecar;

// ------------------------------------------------------------------ settings
#[derive(Clone, Serialize, Deserialize)]
#[serde(default)]
pub struct Settings {
    pub gateway_url: String,
    /// Where gateway\install-local.ps1 put the Gateway; the app runs it in the background.
    pub gateway_dir: String,
    pub volume: f64,
}

impl Default for Settings {
    fn default() -> Self {
        Self {
            gateway_url: "http://127.0.0.1:4600".into(),
            gateway_dir: sidecar::default_dir().to_string_lossy().into_owned(),
            volume: 70.0,
        }
    }
}

fn settings_path(app: &AppHandle) -> PathBuf {
    app.path().app_config_dir().expect("config dir").join("settings.json")
}

fn load_settings(app: &AppHandle) -> Settings {
    let mut s: Settings =
        std::fs::read_to_string(settings_path(app)).ok().and_then(|s| serde_json::from_str(&s).ok()).unwrap_or_default();
    if gateway::is_laptop_service_url(&s.gateway_url) {
        // self-heal: a laptop service address was saved as the Gateway URL (every call would 404)
        eprintln!("gateway_url {} is a laptop service, not the Gateway; using the default", s.gateway_url);
        s.gateway_url = Settings::default().gateway_url;
        let _ = save_settings(app, &s);
    }
    s
}

fn save_settings(app: &AppHandle, s: &Settings) -> Result<(), String> {
    let p = settings_path(app);
    std::fs::create_dir_all(p.parent().unwrap()).map_err(|e| e.to_string())?;
    std::fs::write(p, serde_json::to_string_pretty(s).unwrap()).map_err(|e| e.to_string())
}

struct AppState {
    settings: Mutex<Settings>,
}

type R<T> = Result<T, String>;

// ------------------------------------------------------------------ settings commands
#[tauri::command]
fn get_settings(st: State<AppState>) -> Settings {
    st.settings.lock().unwrap().clone()
}

#[tauri::command]
async fn set_gateway_url(app: AppHandle, st: State<'_, AppState>, gw: State<'_, Gateway>, url: String) -> R<String> {
    let url = gateway::normalize(&url);
    let not_gateway = "That address is not the Larpify Gateway. It looks like one of the laptop's services         (ytm-recs, Navidrome…). The Gateway runs on this PC: http://127.0.0.1:4600";
    if gateway::is_laptop_service_url(&url) {
        return Err(not_gateway.into());
    }
    // if something answers there, it must be a Gateway (an offline Gateway may still be saved)
    let probe = reqwest::Client::builder().timeout(std::time::Duration::from_secs(4)).build().map_err(|e| e.to_string())?;
    if let Ok(r) = probe.get(format!("{url}/health")).send().await {
        let body: Value = r.json().await.unwrap_or(Value::Null);
        if !gateway::looks_like_gateway(&body) {
            return Err(not_gateway.into());
        }
    }
    gw.set_base(&url);
    let mut s = st.settings.lock().unwrap();
    s.gateway_url = url.clone();
    save_settings(&app, &s)?;
    Ok(url)
}

#[tauri::command]
async fn discover_gateway() -> R<String> {
    gateway::discover().await
}

// ------------------------------------------------------------------ gateway commands
#[tauri::command]
async fn gw_health(gw: State<'_, Gateway>) -> R<Value> {
    gw.get("/health", &[]).await
}
#[tauri::command]
async fn gw_search(gw: State<'_, Gateway>, q: String, limit: Option<u32>) -> R<Value> {
    gw.get("/search", &[("q", q), ("limit", limit.unwrap_or(20).to_string())]).await
}
#[tauri::command]
async fn gw_queue_next(gw: State<'_, Gateway>, after: String, n: Option<u32>) -> R<Value> {
    gw.get("/queue/next", &[("after", after), ("n", n.unwrap_or(5).to_string())]).await
}
#[tauri::command]
async fn gw_progress(gw: State<'_, Gateway>, id: String, position_ms: u64, duration_ms: u64) -> R<Value> {
    gw.post("/progress", Some(json!({"id": id, "position_ms": position_ms, "duration_ms": duration_ms}))).await
}
#[tauri::command]
async fn gw_like(gw: State<'_, Gateway>, id: String) -> R<Value> {
    gw.post(&format!("/like/{id}"), None).await
}
#[tauri::command]
async fn gw_skip(gw: State<'_, Gateway>, id: String) -> R<Value> {
    gw.post(&format!("/skip/{id}"), None).await
}
#[tauri::command]
async fn gw_prefetch(gw: State<'_, Gateway>, ids: Vec<String>) -> R<Value> {
    gw.post("/prefetch", Some(serde_json::json!({ "ids": ids }))).await
}
#[tauri::command]
async fn gw_retry(gw: State<'_, Gateway>, id: String) -> R<Value> {
    gw.post(&format!("/retry/{id}"), None).await
}
/// Download MP3 of a track; Ok(Some(path)) saved, Ok(None) cancelled.
#[tauri::command]
async fn download_mp3(app: AppHandle, gw: State<'_, Gateway>, id: String, artist: String, title: String) -> R<Option<String>> {
    mp3::download(app, gw.base(), id, artist, title).await
}
#[tauri::command]
async fn gw_wrong(gw: State<'_, Gateway>, id: String) -> R<Value> {
    gw.post(&format!("/wrong/{id}"), None).await
}
#[tauri::command]
async fn gw_home(gw: State<'_, Gateway>) -> R<Value> {
    gw.get("/home", &[]).await
}
#[tauri::command]
async fn gw_albums(gw: State<'_, Gateway>, sort: String, size: u32, offset: u32) -> R<Value> {
    gw.get("/library/albums", &[("sort", sort), ("size", size.to_string()), ("offset", offset.to_string())]).await
}
#[tauri::command]
async fn gw_album(gw: State<'_, Gateway>, id: String) -> R<Value> {
    gw.get(&format!("/library/album/{id}"), &[]).await
}
#[tauri::command]
async fn gw_mix(gw: State<'_, Gateway>, name: String) -> R<Value> {
    gw.get(&format!("/mix/{name}"), &[("n", "50".into())]).await
}
#[tauri::command]
async fn gw_lyrics(gw: State<'_, Gateway>, id: String) -> R<Value> {
    gw.get(&format!("/lyrics/{id}"), &[]).await
}

// ------------------------------------------------------------------ player commands
fn stream_url(gw: &Gateway, id: &str) -> String {
    format!("{}/stream/{}", gw.base(), id)
}

#[tauri::command]
fn player_play(p: State<Player>, gw: State<Gateway>, id: String, next_id: Option<String>) -> R<String> {
    let url = stream_url(&gw, &id);
    p.load(&url, next_id.map(|n| stream_url(&gw, &n)).as_deref())?;
    Ok(url)
}
#[tauri::command]
fn player_set_next(p: State<Player>, gw: State<Gateway>, next_id: Option<String>) -> R<()> {
    p.set_next(next_id.map(|n| stream_url(&gw, &n)).as_deref())
}
#[tauri::command]
fn player_toggle(p: State<Player>) -> R<()> {
    p.toggle()
}
#[tauri::command]
fn player_pause(p: State<Player>, paused: bool) -> R<()> {
    p.set_pause(paused)
}
#[tauri::command]
fn player_seek(p: State<Player>, seconds: f64) -> R<()> {
    p.seek(seconds)
}
#[tauri::command]
fn player_volume(app: AppHandle, p: State<Player>, st: State<AppState>, volume: f64) -> R<()> {
    p.set_volume(volume)?;
    let mut s = st.settings.lock().unwrap();
    s.volume = volume;
    save_settings(&app, &s)
}
#[tauri::command]
fn player_stop(p: State<Player>) -> R<()> {
    p.stop()
}

// ------------------------------------------------------------------ OS integration commands
#[tauri::command]
#[allow(clippy::too_many_arguments)]
fn media_update(media: State<Media>, presence: State<discord::Presence>, title: String, artist: String, album: String,
                cover: Option<String>, duration: f64, position: f64, playing: bool) {
    media::update(&media, &title, &artist, &album, cover.as_deref(), duration, position, playing);
    let _ = presence.0.send(discord::Msg::Now(Some(discord::Now { title, artist, album, cover, duration, position, playing })));
}

/// Timed lyric lines for the Discord presence (start seconds, text) of the song `title`.
#[tauri::command]
fn presence_lyrics(presence: State<discord::Presence>, title: String, lines: Vec<(f64, String)>) {
    let _ = presence.0.send(discord::Msg::Lyrics(discord::Lyrics { title, lines }));
}

#[tauri::command]
fn set_mini(app: AppHandle, mini: bool) -> R<()> {
    let w = app.get_webview_window("main").ok_or("no main window")?;
    let e = |e: tauri::Error| e.to_string();
    if mini {
        w.set_min_size(Some(LogicalSize::new(360.0, 112.0))).map_err(e)?;
        w.set_size(LogicalSize::new(380.0, 112.0)).map_err(e)?;
        w.set_always_on_top(true).map_err(e)?;
    } else {
        w.set_always_on_top(false).map_err(e)?;
        w.set_min_size(Some(LogicalSize::new(900.0, 600.0))).map_err(e)?;
        w.set_size(LogicalSize::new(1240.0, 800.0)).map_err(e)?;
    }
    Ok(())
}

fn show_main(app: &AppHandle) {
    if let Some(w) = app.get_webview_window("main") {
        let _ = w.unminimize();
        let _ = w.show();
        let _ = w.set_focus();
    }
}

#[cfg_attr(mobile, tauri::mobile_entry_point)]
pub fn run() {
    tauri::Builder::default()
        .plugin(tauri_plugin_dialog::init())
        .plugin(tauri_plugin_single_instance::init(|app, _args, _cwd| show_main(app)))
        .setup(|app| {
            let handle = app.handle().clone();
            let settings = load_settings(&handle);

            let player = Player::new(handle.clone())?;
            player.set_volume(settings.volume)?;
            app.manage(player);

            let side = Sidecar::default();
            if sidecar::is_local(&settings.gateway_url) {
                side.start(handle.clone(), gateway::normalize(&settings.gateway_url), settings.gateway_dir.clone().into());
            }
            app.manage(side);

            let gw = Gateway::new(settings.gateway_url.clone());
            gw.spawn_sse(handle.clone());
            app.manage(gw);
            app.manage(AppState { settings: Mutex::new(settings) });

            let window = app.get_webview_window("main").expect("main window");
            app.manage(media::init(&handle, &window));
            app.manage(discord::start());

            // Tray: left click shows the window; menu mirrors the media keys.
            let show = MenuItem::with_id(app, "show", "Show Larpify", true, None::<&str>)?;
            let toggle = MenuItem::with_id(app, "toggle", "Play / Pause", true, None::<&str>)?;
            let next = MenuItem::with_id(app, "next", "Next", true, None::<&str>)?;
            let quit = MenuItem::with_id(app, "quit", "Quit", true, None::<&str>)?;
            let menu = Menu::with_items(app, &[&show, &toggle, &next, &quit])?;
            TrayIconBuilder::with_id("main")
                .icon(app.default_window_icon().cloned().expect("icon"))
                .tooltip("Larpify")
                .menu(&menu)
                .show_menu_on_left_click(false)
                .on_menu_event(|app, ev| match ev.id().as_ref() {
                    "show" => show_main(app),
                    "toggle" | "next" => {
                        let _ = app.emit("media-key", ev.id().as_ref());
                    }
                    "quit" => app.exit(0),
                    _ => {}
                })
                .on_tray_icon_event(|tray, ev| {
                    if let TrayIconEvent::Click { button: MouseButton::Left, button_state: MouseButtonState::Up, .. } = ev {
                        show_main(tray.app_handle());
                    }
                })
                .build(app)?;
            Ok(())
        })
        .on_window_event(|window, event| {
            // Closing the window keeps the music playing in the tray.
            if let WindowEvent::CloseRequested { api, .. } = event {
                api.prevent_close();
                let _ = window.hide();
            }
        })
        .invoke_handler(tauri::generate_handler![
            get_settings, set_gateway_url, discover_gateway,
            gw_health, gw_search, gw_queue_next, gw_progress, gw_like, gw_skip, gw_wrong, gw_prefetch, gw_retry, download_mp3, gw_home, gw_albums,
            gw_album, gw_mix, gw_lyrics,
            player_play, player_set_next, player_toggle, player_pause, player_seek, player_volume, player_stop,
            media_update, presence_lyrics, set_mini
        ])
        .build(tauri::generate_context!())
        .expect("error while building Larpify")
        .run(|app, event| {
            if let RunEvent::Exit = event {
                app.state::<Sidecar>().stop(); // the background gateway lives and dies with the app
            }
        });
}
