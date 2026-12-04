//! Discord Rich Presence ("Listening to Larpify": song, artist, live time bar) over Discord's local IPC.
//! Runs on its own thread: Discord may be closed (we retry quietly) and allows only ~5 updates per 20 s,
//! so we send only when the song, play/pause or the timeline really changes (a seek), not every tick.
use std::sync::mpsc::{channel, RecvTimeoutError, Sender};
use std::thread;
use std::time::{Duration, Instant, SystemTime, UNIX_EPOCH};

use discord_rich_presence::activity::{Activity, ActivityType, Assets, StatusDisplayType, Timestamps};
use discord_rich_presence::{DiscordIpc, DiscordIpcClient};

/// From .env.local / DISCORD_APP_ID at build time (see build.rs); empty = presence disabled.
pub const APP_ID: &str = env!("LARPIFY_DISCORD_APP_ID");
const MIN_GAP: Duration = Duration::from_secs(4);      // stay well under Discord's rate limit
const RETRY: Duration = Duration::from_secs(15);       // reconnect attempts while Discord is closed
const DRIFT_S: i64 = 3;                                // a timeline shift larger than this = seek -> resend

#[derive(Clone, PartialEq, Debug)]
pub struct Now {
    pub title: String,
    pub artist: String,
    pub album: String,
    pub cover: Option<String>,
    pub duration: f64,
    pub position: f64,
    pub playing: bool,
}

pub struct Presence(pub Sender<Option<Now>>);

/// Wall-clock start of the song (unix seconds) given the position now; Discord draws the bar from start..end.
pub fn timeline(now_unix: i64, position: f64, duration: f64) -> (i64, Option<i64>) {
    let start = now_unix - position.max(0.0).round() as i64;
    let end = (duration > 0.0).then(|| start + duration.round() as i64);
    (start, end)
}

/// Discord can only show cover images it can fetch itself: public http(s) URLs, not the local Gateway.
pub fn public_cover(cover: Option<&str>) -> Option<&str> {
    let c = cover?;
    let lower = c.to_ascii_lowercase();
    let local = ["//127.", "//localhost", "//192.168.", "//10.", "//[::1]"].iter().any(|p| lower.contains(p));
    ((lower.starts_with("https://") || lower.starts_with("http://")) && !local).then_some(c)
}

fn clip(s: &str) -> String {
    // Discord fields must be 2..=128 chars
    let mut t: String = s.chars().take(128).collect();
    while t.chars().count() < 2 {
        t.push(' ');
    }
    t
}

fn unix_now() -> i64 {
    SystemTime::now().duration_since(UNIX_EPOCH).map(|d| d.as_secs() as i64).unwrap_or(0)
}

fn send(client: &mut DiscordIpcClient, now: &Option<Now>) -> Result<(), String> {
    let Some(n) = now else {
        return client.clear_activity().map_err(|e| e.to_string());
    };
    let details = clip(&n.title);
    let state = clip(if n.artist.is_empty() { "Unknown artist" } else { &n.artist });
    let large_text = clip(if n.album.is_empty() { "Larpify" } else { &n.album });
    let mut assets = Assets::new().large_text(&large_text);
    // cover if Discord can fetch it, else the "logo" art asset uploaded in the Developer Portal (Rich Presence > Art Assets)
    assets = assets.large_image(public_cover(n.cover.as_deref()).unwrap_or("logo"));
    let paused_text = "Paused";
    if !n.playing {
        assets = assets.small_text(paused_text);
    }
    let mut act = Activity::new()
        .activity_type(ActivityType::Listening)
        .status_display_type(StatusDisplayType::Details)
        .details(&details)
        .state(&state)
        .assets(assets);
    if n.playing {
        let (start, end) = timeline(unix_now(), n.position, n.duration);
        let mut ts = Timestamps::new().start(start);
        if let Some(e) = end {
            ts = ts.end(e);
        }
        act = act.timestamps(ts);
    }
    client.set_activity(act).map_err(|e| e.to_string())
}

/// Does `new` need a resend compared with what Discord shows (`shown`, sent at `shown_at`)?
pub fn changed(shown: &Option<Now>, shown_at: i64, new: &Option<Now>, now_unix: i64) -> bool {
    match (shown, new) {
        (None, None) => false,
        (Some(a), Some(b)) => {
            if a.title != b.title || a.artist != b.artist || a.playing != b.playing || a.cover != b.cover {
                return true;
            }
            if !b.playing {
                return false;
            }
            let expected = a.position + (now_unix - shown_at) as f64; // where Discord's bar is now
            (b.position - expected).abs() as i64 > DRIFT_S
        }
        _ => true,
    }
}

pub fn start() -> Presence {
    let (tx, rx) = channel::<Option<Now>>();
    if APP_ID.is_empty() {
        eprintln!("discord presence off: DISCORD_APP_ID not set at build time");
        thread::spawn(move || while rx.recv().is_ok() {});
        return Presence(tx);
    }
    thread::spawn(move || {
        let mut client: Option<DiscordIpcClient> = None;
        let mut last_try = Instant::now() - RETRY;
        let mut last_send = Instant::now() - MIN_GAP;
        let mut shown: Option<Now> = None;
        let mut shown_at = 0i64;
        let mut want: Option<Now> = None;
        loop {
            match rx.recv_timeout(Duration::from_secs(1)) {
                Ok(n) => {
                    // keep only the newest state
                    want = n;
                    continue_drain(&rx, &mut want);
                }
                Err(RecvTimeoutError::Timeout) => {}
                Err(RecvTimeoutError::Disconnected) => break,
            }
            let now_unix = unix_now();
            let dirty = client.is_none() || changed(&shown, shown_at, &want, now_unix);
            if !dirty || last_send.elapsed() < MIN_GAP {
                continue;
            }
            if client.is_none() {
                if want.is_none() || last_try.elapsed() < RETRY {
                    continue;
                }
                last_try = Instant::now();
                let mut c = DiscordIpcClient::new(APP_ID);
                if c.connect().is_err() {
                    continue; // Discord not running; try again later
                }
                client = Some(c);
            }
            let c = client.as_mut().unwrap();
            last_send = Instant::now();
            match send(c, &want) {
                Ok(()) => {
                    shown = want.clone();
                    shown_at = now_unix;
                }
                Err(e) => {
                    eprintln!("discord presence: {e}");
                    let _ = c.close();
                    client = None;
                    shown = None;
                }
            }
        }
        if let Some(mut c) = client {
            let _ = c.clear_activity();
            let _ = c.close();
        }
    });
    Presence(tx)
}

fn continue_drain(rx: &std::sync::mpsc::Receiver<Option<Now>>, want: &mut Option<Now>) {
    while let Ok(n) = rx.try_recv() {
        *want = n;
    }
}

#[cfg(test)]
mod tests {
    use super::*;

    fn now(pos: f64, playing: bool) -> Option<Now> {
        Some(Now { title: "Levitating".into(), artist: "Dua Lipa".into(), album: "Future Nostalgia".into(),
                   cover: None, duration: 203.0, position: pos, playing })
    }

    #[test]
    fn timeline_maps_position_to_wall_clock() {
        assert_eq!(timeline(1_000, 30.0, 200.0), (970, Some(1_170)));
        assert_eq!(timeline(1_000, 0.0, 0.0), (1_000, None));
    }

    #[test]
    fn only_real_changes_resend() {
        let shown = now(10.0, true);
        assert!(!changed(&shown, 100, &now(20.0, true), 110));   // normal playback: bar already right
        assert!(changed(&shown, 100, &now(90.0, true), 110));    // seek
        assert!(changed(&shown, 100, &now(20.0, false), 110));   // paused
        assert!(changed(&None, 0, &now(0.0, true), 0));          // first song
        assert!(changed(&shown, 100, &None, 110));               // stopped
    }

    #[test]
    fn only_public_covers() {
        assert_eq!(public_cover(Some("https://lh3.googleusercontent.com/x")), Some("https://lh3.googleusercontent.com/x"));
        assert_eq!(public_cover(Some("http://127.0.0.1:4600/art/al-1")), None);
        assert_eq!(public_cover(Some("http://192.168.0.20:4533/x")), None);
        assert_eq!(public_cover(None), None);
    }
}

#[cfg(test)]
mod live {
    /// cargo test --lib discord::live -- --ignored --nocapture   (needs the Discord desktop app running)
    #[test]
    #[ignore]
    fn shows_presence_on_discord() {
        use discord_rich_presence::{DiscordIpc, DiscordIpcClient};
        let mut c = DiscordIpcClient::new(super::APP_ID);
        c.connect().expect("connect to Discord IPC");
        let now = super::Now { title: "Levitating".into(), artist: "Dua Lipa".into(), album: "Future Nostalgia".into(),
                               cover: None, duration: 203.0, position: 42.0, playing: true };
        super::send(&mut c, &Some(now)).expect("set_activity");
        println!("presence set; check your Discord profile now (8 s)");
        std::thread::sleep(std::time::Duration::from_secs(8));
        c.clear_activity().expect("clear");
        let _ = c.close();
    }
}
