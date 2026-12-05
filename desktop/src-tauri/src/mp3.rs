//! "Download MP3": the Gateway relays ytm-recs GET /downloadsong (may take minutes while the laptop fetches the song),
//! then the user picks where to save it.
use std::time::Duration;

use serde_json::Value;
use tauri::AppHandle;
use tauri_plugin_dialog::DialogExt;

const TIMEOUT: Duration = Duration::from_secs(340); // server: up to 5 minutes

fn unhex(b: u8) -> Option<u8> {
    (b as char).to_digit(16).map(|d| d as u8)
}

/// Percent-decoding (decodeURIComponent for UTF-8).
pub fn percent_decode(s: &str) -> String {
    let b = s.as_bytes();
    let mut out = Vec::with_capacity(b.len());
    let mut i = 0;
    while i < b.len() {
        if b[i] == b'%' && i + 2 < b.len() {
            if let (Some(h), Some(l)) = (unhex(b[i + 1]), unhex(b[i + 2])) {
                out.push(h * 16 + l);
                i += 3;
                continue;
            }
        }
        out.push(b[i]);
        i += 1;
    }
    String::from_utf8_lossy(&out).into_owned()
}

/// File name from Content-Disposition: `filename*=utf-8''<pct-encoded>` first, then plain `filename="..."`.
pub fn disposition_filename(h: &str) -> Option<String> {
    for part in h.split(';').map(str::trim) {
        let lower = part.to_ascii_lowercase();
        if let Some(v) = lower.strip_prefix("filename*=") {
            let raw = &part[part.len() - v.len()..];
            let enc = raw.splitn(2, "''").nth(1).unwrap_or(raw);
            return Some(percent_decode(enc.trim_matches('"')));
        }
    }
    h.split(';').map(str::trim).find_map(|p| {
        p.to_ascii_lowercase().strip_prefix("filename=").map(|v| p[p.len() - v.len()..].trim_matches('"').to_string())
    })
}

/// Characters Windows refuses in file names.
pub fn safe_filename(name: &str) -> String {
    let s: String = name.chars().map(|c| if r#"<>:"/\|?*"#.contains(c) || c.is_control() { '_' } else { c }).collect();
    let s = s.trim().trim_end_matches('.').to_string();
    if s.is_empty() { "song.mp3".into() } else { s }
}

/// Fallback name: "<artist> - <title>.mp3".
pub fn fallback_name(artist: &str, title: &str) -> String {
    if artist.is_empty() { format!("{title}.mp3") } else { format!("{artist} - {title}.mp3") }
}

/// Downloads, asks where to save, writes. Ok(Some(path)) saved, Ok(None) the user cancelled, Err(server message).
pub async fn download(app: AppHandle, base: String, id: String, artist: String, title: String) -> Result<Option<String>, String> {
    let http = reqwest::Client::builder()
        .connect_timeout(Duration::from_secs(5))
        .timeout(TIMEOUT)
        .build()
        .map_err(|e| e.to_string())?;
    let r = http.get(format!("{base}/mp3/{id}")).send().await.map_err(|e| {
        if e.is_timeout() { "The server took too long to prepare the MP3.".to_string() } else { format!("Can't reach the gateway: {e}") }
    })?;
    let status = r.status();
    if !status.is_success() {
        let body: Value = r.json().await.unwrap_or(Value::Null);
        return Err(body["error"]["message"].as_str().map(str::to_string).unwrap_or_else(|| format!("HTTP {status}")));
    }
    let name = r
        .headers()
        .get(reqwest::header::CONTENT_DISPOSITION)
        .and_then(|v| v.to_str().ok())
        .and_then(disposition_filename)
        .unwrap_or_else(|| fallback_name(&artist, &title));
    let bytes = r.bytes().await.map_err(|e| format!("Download interrupted: {e}"))?;

    let mut dlg = app.dialog().file().set_title("Save MP3").set_file_name(safe_filename(&name)).add_filter("MP3 audio", &["mp3"]);
    if let Some(dir) = dirs_downloads() {
        dlg = dlg.set_directory(dir);
    }
    let (tx, rx) = tokio::sync::oneshot::channel();
    dlg.save_file(move |p| {
        let _ = tx.send(p);
    });
    let Some(path) = rx.await.ok().flatten() else { return Ok(None) };
    let path = path.into_path().map_err(|e| e.to_string())?;
    tokio::fs::write(&path, &bytes).await.map_err(|e| format!("Couldn't save: {e}"))?;
    Ok(Some(path.display().to_string()))
}

fn dirs_downloads() -> Option<std::path::PathBuf> {
    std::env::var_os("USERPROFILE").map(|p| std::path::PathBuf::from(p).join("Downloads")).filter(|p| p.is_dir())
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn reads_the_server_filename() {
        assert_eq!(disposition_filename("attachment; filename*=utf-8''Dua%20Lipa%20-%20Levitating.mp3").as_deref(),
                   Some("Dua Lipa - Levitating.mp3"));
        assert_eq!(disposition_filename("attachment; filename*=UTF-8''Beyonc%C3%A9%20-%20Halo.mp3").as_deref(), Some("Beyoncé - Halo.mp3"));
        assert_eq!(disposition_filename(r#"attachment; filename="a b.mp3""#).as_deref(), Some("a b.mp3"));
        assert_eq!(disposition_filename("attachment"), None);
    }

    #[test]
    fn names_are_safe_on_windows() {
        assert_eq!(safe_filename("AC/DC - What?.mp3"), "AC_DC - What_.mp3");
        assert_eq!(fallback_name("Dua Lipa", "Levitating"), "Dua Lipa - Levitating.mp3");
        assert_eq!(percent_decode("100%"), "100%");
    }
}
