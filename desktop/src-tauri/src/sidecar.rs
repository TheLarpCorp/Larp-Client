//! Runs the Gateway (installed by gateway\install-local.ps1) as a hidden background process of the app.
use std::os::windows::process::CommandExt;
use std::path::{Path, PathBuf};
use std::process::{Child, Command, Stdio};
use std::sync::{Arc, Mutex};
use std::time::{Duration, Instant};

use tauri::{AppHandle, Emitter};

const CREATE_NO_WINDOW: u32 = 0x0800_0000;

#[derive(Clone, Default)]
pub struct Sidecar {
    child: Arc<Mutex<Option<Child>>>,
    stopping: Arc<Mutex<bool>>,
}

pub fn default_dir() -> PathBuf {
    std::env::var_os("USERPROFILE").map(PathBuf::from).unwrap_or_default().join("Larpify").join("gateway")
}

/// Only a Gateway on this PC is ours to start.
pub fn is_local(url: &str) -> bool {
    let u = url.to_ascii_lowercase();
    u.contains("://127.0.0.1") || u.contains("://localhost")
}

fn spawn(dir: &Path) -> Result<Child, String> {
    let py = dir.join("venv").join("Scripts").join("pythonw.exe");
    if !py.exists() {
        return Err(format!(
            "Gateway not installed in {} (run gateway\\install-local.ps1)",
            dir.display()
        ));
    }
    let log = std::fs::File::create(dir.join("gateway.log")).map_err(|e| e.to_string())?;
    Command::new(py)
        .args(["-m", "app.main"])
        .current_dir(dir)
        .env("LARPIFY_GATEWAY_CONFIG", dir.join("config.toml"))
        .stdin(Stdio::null())
        .stdout(log.try_clone().map_err(|e| e.to_string())?)
        .stderr(log)
        .creation_flags(CREATE_NO_WINDOW)
        .spawn()
        .map_err(|e| format!("could not start the gateway: {e}"))
}

async fn healthy(url: &str) -> bool {
    // the Gateway's /health answers within ~1.5 s even when the laptop is down; leave room for that
    let c = reqwest::Client::builder().timeout(Duration::from_secs(5)).build().unwrap();
    c.get(format!("{url}/health")).send().await.map(|r| r.status().is_success()).unwrap_or(false)
}

impl Sidecar {
    /// Start the gateway unless one already answers; keep it alive while the app runs.
    pub fn start(&self, app: AppHandle, url: String, dir: PathBuf) {
        let me = self.clone();
        tauri::async_runtime::spawn(async move {
            if healthy(&url).await {
                return; // already running (e.g. started by hand): leave it alone
            }
            let mut restarts: Vec<Instant> = Vec::new();
            loop {
                if *me.stopping.lock().unwrap() {
                    return;
                }
                let alive = me.child.lock().unwrap().as_mut().map(|c| matches!(c.try_wait(), Ok(None))).unwrap_or(false);
                if !alive {
                    restarts.retain(|t| t.elapsed() < Duration::from_secs(60));
                    if restarts.len() >= 5 {
                        let _ = app.emit("gw-sidecar", "The gateway keeps crashing; see gateway.log in its folder.");
                        tokio::time::sleep(Duration::from_secs(30)).await;
                        continue;
                    }
                    match spawn(&dir) {
                        Ok(c) => {
                            *me.child.lock().unwrap() = Some(c);
                            restarts.push(Instant::now());
                        }
                        Err(e) => {
                            let _ = app.emit("gw-sidecar", e);
                            return;
                        }
                    }
                }
                tokio::time::sleep(Duration::from_secs(2)).await;
            }
        });
    }

    pub fn stop(&self) {
        *self.stopping.lock().unwrap() = true;
        if let Some(mut c) = self.child.lock().unwrap().take() {
            let _ = c.kill();
            let _ = c.wait();
        }
    }
}
