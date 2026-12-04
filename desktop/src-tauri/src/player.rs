//! Audio playback through libmpv: HTTP streaming, gapless transitions, next-track preloading.
use std::sync::Arc;
use std::time::{Duration, Instant};

use libmpv2::events::{Event, PropertyData};
use libmpv2::{Format, Mpv};
use serde::Serialize;
use tauri::{AppHandle, Emitter};

#[derive(Clone, Serialize)]
#[serde(tag = "kind", rename_all = "lowercase")]
pub enum PlayerEvent {
    Time { pos: f64, dur: f64 },
    Pause { paused: bool },
    /// mpv started a file: the frontend matches `path` against its queue (gapless advance).
    File { path: String },
    /// Playback stopped with nothing left in mpv's playlist.
    Idle,
    Error { message: String },
}

pub struct Player {
    mpv: Arc<Mpv>,
}

impl Player {
    pub fn new(app: AppHandle) -> Result<Self, String> {
        let mpv = Mpv::with_initializer(|init| {
            init.set_option("vo", "null")?;
            init.set_option("video", "no")?;
            init.set_option("audio-display", "no")?;
            init.set_option("gapless-audio", "yes")?;
            init.set_option("prefetch-playlist", "yes")?; // preload the appended next song
            init.set_option("cache", "yes")?;
            init.set_option("demuxer-max-bytes", "64MiB")?;
            init.set_option("idle", "yes")?;
            init.set_option("ytdl", "no")?;
            init.set_option("network-timeout", 300i64)?; // first play of a new song waits for the laptop download
            Ok(())
        })
        .map_err(|e| format!("libmpv init failed: {e}"))?;
        let mpv = Arc::new(mpv);
        spawn_event_loop(mpv.clone(), app);
        Ok(Self { mpv })
    }

    fn cmd(&self, name: &str, args: &[&str]) -> Result<(), String> {
        self.mpv.command(name, args).map_err(|e| format!("mpv {name}: {e}"))
    }

    /// Replace everything with `url`; queue `next` behind it for gapless playback.
    pub fn load(&self, url: &str, next: Option<&str>) -> Result<(), String> {
        self.cmd("loadfile", &[url, "replace"])?;
        self.set_next(next)?;
        self.mpv.set_property("pause", false).map_err(|e| e.to_string())
    }

    /// Drop every playlist entry except the current one, then append `next`.
    pub fn set_next(&self, next: Option<&str>) -> Result<(), String> {
        self.cmd("playlist-clear", &[])?;
        if let Some(n) = next {
            self.cmd("loadfile", &[n, "append"])?;
        }
        Ok(())
    }

    pub fn set_pause(&self, paused: bool) -> Result<(), String> {
        self.mpv.set_property("pause", paused).map_err(|e| e.to_string())
    }

    pub fn toggle(&self) -> Result<(), String> {
        self.cmd("cycle", &["pause"])
    }

    pub fn seek(&self, seconds: f64) -> Result<(), String> {
        self.cmd("seek", &[&format!("{seconds:.3}"), "absolute"])
    }

    pub fn set_volume(&self, volume: f64) -> Result<(), String> {
        self.mpv.set_property("volume", volume.clamp(0.0, 100.0)).map_err(|e| e.to_string())
    }

    pub fn stop(&self) -> Result<(), String> {
        self.cmd("stop", &[])
    }
}

fn spawn_event_loop(mpv: Arc<Mpv>, app: AppHandle) {
    std::thread::Builder::new()
        .name("mpv-events".into())
        .spawn(move || {
            let observe = [
                ("time-pos", Format::Double, 1),
                ("duration", Format::Double, 2),
                ("pause", Format::Flag, 3),
                ("path", Format::String, 4),
                ("idle-active", Format::Flag, 5),
            ];
            for (name, fmt, id) in observe {
                if let Err(e) = mpv.observe_property(name, fmt, id) {
                    eprintln!("observe {name}: {e}");
                }
            }
            let (mut pos, mut dur) = (0.0f64, 0.0f64);
            let mut last_emit = Instant::now() - Duration::from_secs(1);
            let emit = |ev: PlayerEvent| {
                let _ = app.emit("player", ev);
            };
            loop {
                match mpv.wait_event(1.0) {
                    Some(Ok(Event::PropertyChange { name, change, .. })) => match (name, change) {
                        ("time-pos", PropertyData::Double(v)) => {
                            pos = v;
                            if last_emit.elapsed() >= Duration::from_millis(250) {
                                last_emit = Instant::now();
                                emit(PlayerEvent::Time { pos, dur });
                            }
                        }
                        ("duration", PropertyData::Double(v)) => {
                            dur = v;
                            emit(PlayerEvent::Time { pos, dur });
                        }
                        ("pause", PropertyData::Flag(p)) => emit(PlayerEvent::Pause { paused: p }),
                        ("path", PropertyData::Str(p)) => {
                            pos = 0.0;
                            dur = 0.0;
                            emit(PlayerEvent::File { path: p.to_string() })
                        }
                        ("idle-active", PropertyData::Flag(true)) => emit(PlayerEvent::Idle),
                        _ => {}
                    },
                    Some(Ok(Event::Shutdown)) => break,
                    Some(Err(e)) => emit(PlayerEvent::Error { message: e.to_string() }),
                    _ => {}
                }
            }
        })
        .expect("spawn mpv event thread");
}
