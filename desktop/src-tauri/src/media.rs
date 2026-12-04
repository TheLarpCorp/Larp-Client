//! Windows media overlay + hardware media keys (System Media Transport Controls via souvlaki).
use std::sync::Mutex;
use std::time::Duration;

use souvlaki::{MediaControlEvent, MediaControls, MediaMetadata, MediaPlayback, MediaPosition, PlatformConfig};
use tauri::{AppHandle, Emitter, WebviewWindow};

pub struct Media(pub Mutex<Option<MediaControls>>);

pub fn init(app: &AppHandle, window: &WebviewWindow) -> Media {
    let hwnd = match window.hwnd() {
        Ok(h) => Some(h.0 as *mut std::ffi::c_void),
        Err(e) => {
            eprintln!("no HWND for media controls: {e}");
            return Media(Mutex::new(None));
        }
    };
    let config = PlatformConfig { display_name: "Larpify", dbus_name: "larpify", hwnd };
    let mut controls = match MediaControls::new(config) {
        Ok(c) => c,
        Err(e) => {
            eprintln!("media controls unavailable: {e:?}");
            return Media(Mutex::new(None));
        }
    };
    let app2 = app.clone();
    let _ = controls.attach(move |ev: MediaControlEvent| {
        let action = match ev {
            MediaControlEvent::Play => "play",
            MediaControlEvent::Pause => "pause",
            MediaControlEvent::Toggle => "toggle",
            MediaControlEvent::Next => "next",
            MediaControlEvent::Previous => "previous",
            MediaControlEvent::Stop => "pause",
            _ => return,
        };
        let _ = app2.emit("media-key", action);
    });
    Media(Mutex::new(Some(controls)))
}

pub fn update(media: &Media, title: &str, artist: &str, album: &str, cover: Option<&str>, duration: f64,
              position: f64, playing: bool) {
    let mut guard = media.0.lock().unwrap();
    let Some(c) = guard.as_mut() else { return };
    let _ = c.set_metadata(MediaMetadata {
        title: Some(title),
        artist: Some(artist),
        album: Some(album),
        cover_url: cover,
        duration: (duration > 0.0).then(|| Duration::from_secs_f64(duration)),
    });
    let progress = Some(MediaPosition(Duration::from_secs_f64(position.max(0.0))));
    let _ = c.set_playback(if playing { MediaPlayback::Playing { progress } } else { MediaPlayback::Paused { progress } });
}
