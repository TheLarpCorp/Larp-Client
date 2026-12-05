//! Gateway HTTP client, SSE listener and LAN auto-discovery.
use std::net::{IpAddr, UdpSocket};
use std::sync::{Arc, RwLock};
use std::time::Duration;

use eventsource_stream::Eventsource;
use futures_util::StreamExt;
use serde::Serialize;
use serde_json::Value;
use tauri::{AppHandle, Emitter};
use tokio::sync::Notify;

pub const DEFAULT_PORT: u16 = 4600;

#[derive(Clone)]
pub struct Gateway {
    base: Arc<RwLock<String>>,
    http: reqwest::Client,
    changed: Arc<Notify>,
}

#[derive(Clone, Serialize)]
pub struct GwEvent {
    pub event: String,
    pub data: Value,
}

impl Gateway {
    pub fn new(base: String) -> Self {
        let http = reqwest::Client::builder()
            .connect_timeout(Duration::from_secs(3))
            .timeout(Duration::from_secs(30))
            .build()
            .expect("http client");
        Self { base: Arc::new(RwLock::new(normalize(&base))), http, changed: Arc::new(Notify::new()) }
    }

    pub fn base(&self) -> String {
        self.base.read().unwrap().clone()
    }

    pub fn set_base(&self, url: &str) {
        *self.base.write().unwrap() = normalize(url);
        self.changed.notify_waiters();
    }

    fn err(e: reqwest::Error) -> String {
        if e.is_connect() || e.is_timeout() {
            "OFFLINE: gateway unreachable".into()
        } else {
            e.to_string()
        }
    }

    async fn finish(r: reqwest::Response) -> Result<Value, String> {
        let status = r.status();
        let text = r.text().await.map_err(Self::err)?;
        if !status.is_success() {
            let detail = serde_json::from_str::<Value>(&text)
                .ok()
                .and_then(|v| v.get("detail").map(|d| d.to_string()))
                .unwrap_or(text);
            return Err(format!("gateway {status}: {detail}"));
        }
        if text.is_empty() {
            return Ok(Value::Null);
        }
        serde_json::from_str(&text).map_err(|e| e.to_string())
    }

    pub async fn get(&self, path: &str, query: &[(&str, String)]) -> Result<Value, String> {
        let r = self.http.get(format!("{}{}", self.base(), path)).query(query).send().await.map_err(Self::err)?;
        Self::finish(r).await
    }

    pub async fn post(&self, path: &str, body: Option<Value>) -> Result<Value, String> {
        let mut rb = self.http.post(format!("{}{}", self.base(), path));
        if let Some(b) = body {
            rb = rb.json(&b);
        }
        Self::finish(rb.send().await.map_err(Self::err)?).await
    }

    /// Long-running: forward /events to the frontend, reconnect on failure or URL change.
    pub fn spawn_sse(&self, app: AppHandle) {
        let gw = self.clone();
        tauri::async_runtime::spawn(async move {
            let sse_http = reqwest::Client::builder().connect_timeout(Duration::from_secs(3)).build().unwrap();
            loop {
                let url = format!("{}/events", gw.base());
                let res = sse_http.get(&url).send().await;
                match res {
                    Ok(r) if r.status().is_success() => {
                        let _ = app.emit("gw-status", true);
                        let mut stream = r.bytes_stream().eventsource();
                        loop {
                            tokio::select! {
                                _ = gw.changed.notified() => break,
                                // keepalives arrive every 15 s; 40 s of silence means a dead connection
                                item = tokio::time::timeout(Duration::from_secs(40), stream.next()) => match item {
                                    Ok(Some(Ok(ev))) => {
                                        if ev.event.is_empty() || ev.event == "message" { continue; }
                                        let data = serde_json::from_str(&ev.data).unwrap_or(Value::Null);
                                        let _ = app.emit("gw-event", GwEvent { event: ev.event, data });
                                    }
                                    _ => break,
                                }
                            }
                        }
                    }
                    _ => {}
                }
                let _ = app.emit("gw-status", false);
                tokio::select! {
                    _ = gw.changed.notified() => {},
                    _ = tokio::time::sleep(Duration::from_secs(3)) => {},
                }
            }
        });
    }
}

/// Ports of the laptop's own services (ENDPOINTS.md). The Gateway is never on these: an address with one of them
/// is a mistake (e.g. the ytm-recs URL typed into Settings) and would make every Gateway call 404.
pub const LAPTOP_SERVICE_PORTS: [u16; 5] = [4533, 4610, 8686, 9697, 8113];

pub fn port_of(url: &str) -> Option<u16> {
    let rest = url.split("://").nth(1).unwrap_or(url);
    let host_port = rest.split('/').next().unwrap_or("");
    host_port.rsplit_once(':').and_then(|(_, p)| p.parse().ok())
}

pub fn is_laptop_service_url(url: &str) -> bool {
    port_of(url).map(|p| LAPTOP_SERVICE_PORTS.contains(&p)).unwrap_or(false)
}

/// Only the Larpify Gateway's /health has these fields (ytm-recs answers {"ok":true,...} without them).
pub fn looks_like_gateway(health: &Value) -> bool {
    health.get("recs_source").is_some() && health.get("navidrome").is_some()
}

pub fn normalize(url: &str) -> String {
    let u = url.trim().trim_end_matches('/');
    if u.starts_with("http://") || u.starts_with("https://") {
        u.to_string()
    } else {
        format!("http://{u}")
    }
}

/// The LAN IPv4 of this PC (UDP connect sends no packets; it only selects the outgoing interface).
fn local_ipv4() -> Option<std::net::Ipv4Addr> {
    let s = UdpSocket::bind("0.0.0.0:0").ok()?;
    s.connect("192.0.2.1:9").ok()?; // TEST-NET-1, never routed
    match s.local_addr().ok()?.ip() {
        IpAddr::V4(v4) if !v4.is_loopback() => Some(v4),
        _ => None,
    }
}

/// Probe x.x.x.1-254:4600/health on this PC's /24. Returns the first gateway that answers.
pub async fn discover() -> Result<String, String> {
    let ip = local_ipv4().ok_or("could not determine this PC's LAN address")?;
    let [a, b, c, _] = ip.octets();
    let http = reqwest::Client::builder().timeout(Duration::from_millis(800)).build().map_err(|e| e.to_string())?;
    let probes = (1..=254u8).map(|d| {
        let http = http.clone();
        let base = format!("http://{a}.{b}.{c}.{d}:{DEFAULT_PORT}");
        async move {
            let ok = http
                .get(format!("{base}/health"))
                .send()
                .await
                .ok()
                .filter(|r| r.status().is_success())
                .is_some();
            ok.then_some(base)
        }
    });
    let found: Vec<Option<String>> = futures_util::stream::iter(probes).buffer_unordered(64).collect().await;
    found.into_iter().flatten().next().ok_or_else(|| format!("no gateway found on {a}.{b}.{c}.0/24"))
}

#[cfg(test)]
mod url_tests {
    use super::*;

    #[test]
    fn laptop_service_urls_are_rejected() {
        assert!(is_laptop_service_url("http://192.168.0.20:4610"));
        assert!(is_laptop_service_url("http://192.168.0.20:4533/"));
        assert!(!is_laptop_service_url("http://127.0.0.1:4600"));
        assert!(!is_laptop_service_url("http://gateway.local"));
        assert_eq!(port_of("http://127.0.0.1:4600/x"), Some(4600));
    }

    #[test]
    fn gateway_health_shape() {
        assert!(looks_like_gateway(&serde_json::json!({"ok": true, "navidrome": true, "ytm_recs": false, "recs_source": "ytmusic"})));
        assert!(!looks_like_gateway(&serde_json::json!({"ok": true})));   // ytm-recs /health
    }
}
