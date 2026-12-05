//! Discord Rich Presence ("Listening to Larpify": song, artist, live time bar) over Discord's local IPC.
//! Runs on its own thread: Discord may be closed (we retry quietly) and allows only ~5 updates per 20 s,
//! so we send only when the song, play/pause, the timeline (a seek) or the lyric line really changes, not every tick.
//! Lyrics: the frontend sends the song's timed lines once; this thread picks the line being sung and shows it in
//! place of the artist (at most one update per MIN_GAP, so very short lines can be skipped).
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

/// Timed lyric lines of one song (start in seconds, text), from LRCLIB via the Gateway.
#[derive(Clone, PartialEq, Debug, Default)]
pub struct Lyrics {
    pub title: String,
    pub lines: Vec<(f64, String)>,
}

pub enum Msg {
    Now(Option<Now>),
    Lyrics(Lyrics),
}

pub struct Presence(pub Sender<Msg>);

/// Characters that fit on one row of the Discord profile card before it is cut off with "…".
const CARD_WIDTH: usize = 30;

/// Splits a lyric line that does not fit on one card row into two rows, at the space closest to the middle.
pub fn split_lyric(line: &str, width: usize) -> (String, Option<String>) {
    let chars: Vec<char> = line.chars().collect();
    if chars.len() <= width {
        return (line.to_string(), None);
    }
    let mid = chars.len() / 2;
    let cut = chars.iter().enumerate().filter(|(_, c)| **c == ' ').map(|(i, _)| i).min_by_key(|i| i.abs_diff(mid));
    match cut {
        Some(i) => (chars[..i].iter().collect::<String>().trim_end().to_string(), Some(chars[i + 1..].iter().collect::<String>().trim_start().to_string())),
        None => (line.to_string(), None),
    }
}

/// Discord shows an update about a second late: look slightly ahead so the line matches what you hear.
const LYRIC_LEAD_S: f64 = 0.8;

/// The lyric line being sung at `position`, if any (None before the first line, on an empty/instrumental line,
/// or when the lyrics belong to another song). `lines` must be sorted by start time.
pub fn lyric_at<'a>(lyrics: &'a Lyrics, title: &str, position: f64) -> Option<&'a str> {
    if lyrics.title != title {
        return None;
    }
    let at = position + LYRIC_LEAD_S;
    let i = lyrics.lines.partition_point(|(t, _)| *t <= at);
    let text = lyrics.lines.get(i.checked_sub(1)?)?.1.trim();
    (!text.is_empty()).then_some(text)
}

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

/// The frontend only reports a position on events (new song, pause, seek). While playing, the song keeps moving:
/// the position `at` seconds later is the reported one plus the time since it was received.
pub fn advance(now: &Option<Now>, received_at: f64, at: f64) -> Option<Now> {
    let mut n = now.clone()?;
    if n.playing {
        n.position += (at - received_at).max(0.0);
        if n.duration > 0.0 {
            n.position = n.position.min(n.duration);
        }
    }
    Some(n)
}

fn unix_now_f() -> f64 {
    SystemTime::now().duration_since(UNIX_EPOCH).map(|d| d.as_secs_f64()).unwrap_or(0.0)
}

fn unix_now() -> i64 {
    SystemTime::now().duration_since(UNIX_EPOCH).map(|d| d.as_secs() as i64).unwrap_or(0)
}

fn send(client: &mut DiscordIpcClient, now: &Option<Now>, line: Option<&str>) -> Result<(), String> {
    let Some(n) = now else {
        return client.clear_activity().map_err(|e| e.to_string());
    };
    let artist = if n.artist.is_empty() { "Unknown artist" } else { &n.artist };
    let details = clip(&n.title);
    let artist_album = if n.album.is_empty() { artist.to_string() } else { format!("{artist} • {}", n.album) };
    // The card cuts each row at ~30 characters. The line being sung takes the artist's row, and a long line
    // continues on the next row (the cover's hover text, which the card shows under it).
    let (state, large_text) = match line {
        Some(l) if n.playing => {
            let (a, b) = split_lyric(l, CARD_WIDTH);
            (format!("♪ {a}"), b.unwrap_or(artist_album))
        }
        _ => (artist.to_string(), artist_album),
    };
    let (state, large_text) = (clip(&state), clip(&large_text));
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
/// `new` must already be advanced to `now` (see `advance`); `shown` is what Discord got at `shown_at`.
pub fn changed(shown: &Option<Now>, shown_at: f64, new: &Option<Now>, now: f64) -> bool {
    match (shown, new) {
        (None, None) => false,
        (Some(a), Some(b)) => {
            if a.title != b.title || a.artist != b.artist || a.playing != b.playing || a.cover != b.cover {
                return true;
            }
            if !b.playing {
                return false;
            }
            let expected = a.position + (now - shown_at); // where Discord's bar is now
            (b.position - expected).abs() > DRIFT_S as f64
        }
        _ => true,
    }
}

pub fn start() -> Presence {
    let (tx, rx) = channel::<Msg>();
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
        let mut shown_at = 0f64;
        let mut want: Option<Now> = None;
        let mut want_at = 0f64;   // when `want` (and its position) was reported
        let mut lyrics = Lyrics::default();
        let mut shown_line: Option<String> = None;
        loop {
            match rx.recv_timeout(Duration::from_millis(500)) {
                Ok(m) => {
                    // keep only the newest state
                    if continue_drain(m, &rx, &mut want, &mut lyrics) {
                        want_at = unix_now_f();
                    }
                }
                Err(RecvTimeoutError::Timeout) => {}
                Err(RecvTimeoutError::Disconnected) => break,
            }
            let now = unix_now_f();
            let cur = advance(&want, want_at, now);
            let line = cur.as_ref().filter(|n| n.playing).and_then(|n| lyric_at(&lyrics, &n.title, n.position)).map(str::to_string);
            let dirty = client.is_none() || changed(&shown, shown_at, &cur, now) || (cur.is_some() && line != shown_line);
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
            match send(c, &cur, line.as_deref()) {
                Ok(()) => {
                    shown = cur;
                    shown_at = now;
                    shown_line = line;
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

/// Applies `first` and everything else already queued. Returns whether the playback state changed.
fn continue_drain(first: Msg, rx: &std::sync::mpsc::Receiver<Msg>, want: &mut Option<Now>, lyrics: &mut Lyrics) -> bool {
    let mut now_changed = false;
    for m in std::iter::once(first).chain(std::iter::from_fn(|| rx.try_recv().ok())) {
        match m {
            Msg::Now(n) => { *want = n; now_changed = true; }
            Msg::Lyrics(l) => *lyrics = l,
        }
    }
    now_changed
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
        assert!(!changed(&shown, 100.0, &now(20.0, true), 110.0));   // normal playback: bar already right
        assert!(changed(&shown, 100.0, &now(90.0, true), 110.0));    // seek
        assert!(changed(&shown, 100.0, &now(20.0, false), 110.0));   // paused
        assert!(changed(&None, 0.0, &now(0.0, true), 0.0));          // first song
        assert!(changed(&shown, 100.0, &None, 110.0));               // stopped
    }

    #[test]
    fn stale_report_does_not_reset_the_bar() {
        // The bug: one report at song start (pos 0), nothing more while playing. Every later check must see
        // the song where it really is, so it never resends and never jumps Discord's bar back.
        let report = now(0.0, true);
        let sent = advance(&report, 1000.0, 1000.5);         // first send, half a second later
        for t in [1004.0, 1010.0, 1060.0, 1150.0] {
            let cur = advance(&report, 1000.0, t);
            assert!(!changed(&sent, 1000.5, &cur, t), "resent at {t}");
        }
        assert_eq!(advance(&report, 1000.0, 1010.0).unwrap().position, 10.0);
        assert_eq!(advance(&now(30.0, false), 1000.0, 1010.0).unwrap().position, 30.0);  // paused: frozen
        assert_eq!(advance(&report, 1000.0, 5000.0).unwrap().position, 203.0);           // capped at the end
    }

    #[test]
    fn picks_the_line_being_sung() {
        let l = Lyrics { title: "Levitating".into(), lines: vec![(10.0, "first".into()), (14.0, "".into()), (20.0, "second".into())] };
        assert_eq!(lyric_at(&l, "Levitating", 5.0), None);               // before the first line
        assert_eq!(lyric_at(&l, "Levitating", 9.5), Some("first"));      // shown slightly early
        assert_eq!(lyric_at(&l, "Levitating", 12.0), Some("first"));
        assert_eq!(lyric_at(&l, "Levitating", 15.0), None);              // instrumental gap
        assert_eq!(lyric_at(&l, "Levitating", 99.0), Some("second"));
        assert_eq!(lyric_at(&l, "Other song", 12.0), None);              // stale lyrics are ignored
    }

    #[test]
    fn long_lines_wrap_onto_two_rows() {
        assert_eq!(split_lyric("short line", 30), ("short line".into(), None));
        assert_eq!(split_lyric("Make 'em wanna find out everything about me", 30),
                   ("Make 'em wanna find".into(), Some("out everything about me".into())));
        assert_eq!(split_lyric("Supercalifragilisticexpialidocious!!", 30).1, None); // no space: left whole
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
        super::send(&mut c, &Some(now), Some("If you wanna run away with me")).expect("set_activity");
        println!("presence set; check your Discord profile now (8 s)");
        std::thread::sleep(std::time::Duration::from_secs(8));
        c.clear_activity().expect("clear");
        let _ = c.close();
    }
}
