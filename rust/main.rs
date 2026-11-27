#![cfg_attr(not(debug_assertions), windows_subsystem = "windows")]

mod report;

use base64::{engine::general_purpose::STANDARD as BASE64, Engine as _};
use serde::Deserialize;
use serde_json::{json, Value};
use std::borrow::Cow;
use std::env;
use std::fs;
use std::io::{BufRead, BufReader, Read, Write};
use std::path::{Path, PathBuf};
use std::process::{Child, ChildStdin, Command, Stdio};
use std::sync::{Arc, Mutex};
use std::time::{SystemTime, UNIX_EPOCH};
use tao::dpi::LogicalSize;
use tao::event::{Event, WindowEvent};
use tao::event_loop::{ControlFlow, EventLoopBuilder};
use tao::window::{Icon, WindowBuilder};
use wry::http::{header::CONTENT_TYPE, Response};
use wry::{WebContext, WebViewBuilder};

#[cfg(windows)]
use std::os::windows::process::CommandExt;

#[cfg(windows)]
const CREATE_NO_WINDOW: u32 = 0x08000000;

enum UserEvent {
    DispatchJs {
        event_name: String,
        payload: Value,
    },
    IpcResponse {
        id: u64,
        result: Value,
    },
    Quit,
}

#[derive(Deserialize)]
struct IpcRequest {
    id: u64,
    cmd: String,
    #[serde(default)]
    args: Value,
}

struct StreamState {
    child: Option<Child>,
    stdin: Option<ChildStdin>,
    interval: f64,
}

impl StreamState {
    fn new() -> Self {
        Self {
            child: None,
            stdin: None,
            interval: 0.5,
        }
    }

    fn stop(&mut self) {
        self.stdin = None;
        if let Some(mut child) = self.child.take() {
            let _ = child.kill();
            let _ = child.wait();
        }
    }
}

fn app_base_dir() -> PathBuf {
    if let Ok(exe) = env::current_exe() {
        if let Some(dir) = exe.parent() {
            if dir.join("src").join("index.html").exists() {
                return dir.to_path_buf();
            }
            if let Some(p1) = dir.parent() {
                if let Some(p2) = p1.parent() {
                    if p2.join("src").join("index.html").exists() {
                        return p2.to_path_buf();
                    }
                }
            }
        }
    }
    env::current_dir().unwrap_or_else(|_| PathBuf::from("."))
}

fn get_src_dir(base: &Path) -> PathBuf {
    base.join("src")
}

fn get_script_path(base: &Path) -> PathBuf {
    let direct = base.join("backend").join("sysinfo_collector.py");
    if direct.exists() {
        return direct;
    }
    let res = base
        .join("resources")
        .join("backend")
        .join("sysinfo_collector.py");
    if res.exists() {
        return res;
    }
    direct
}

fn get_backend_cwd(base: &Path) -> PathBuf {
    let res_backend = base.join("resources").join("backend");
    if res_backend.exists() {
        return res_backend;
    }
    base.to_path_buf()
}

fn get_python_command(base: &Path) -> String {
    let res_py = base.join("resources").join("python").join("python.exe");
    if res_py.exists() {
        return res_py.to_string_lossy().into_owned();
    }
    let local_py = base.join("python").join("python.exe");
    if local_py.exists() {
        return local_py.to_string_lossy().into_owned();
    }
    if let Ok(local_app_data) = env::var("LOCALAPPDATA") {
        let win_apps = PathBuf::from(local_app_data)
            .join("Microsoft")
            .join("WindowsApps")
            .join("python.exe");
        if win_apps.exists() {
            return win_apps.to_string_lossy().into_owned();
        }
    }
    "python".to_string()
}

fn new_hidden_command(program: &str) -> Command {
    let mut cmd = Command::new(program);
    #[cfg(windows)]
    cmd.creation_flags(CREATE_NO_WINDOW);
    cmd
}

fn check_process_elevated() -> bool {
    new_hidden_command("fltmc")
        .stdout(Stdio::null())
        .stderr(Stdio::null())
        .status()
        .map(|s| s.success())
        .unwrap_or(false)
}

fn check_user_is_admin_account() -> bool {
    new_hidden_command("whoami")
        .arg("/groups")
        .output()
        .map(|out| {
            out.status.success()
                && String::from_utf8_lossy(&out.stdout).contains("S-1-5-32-544")
        })
        .unwrap_or(false)
}

fn relaunch_elevated() -> bool {
    let exe = env::var_os("PORTABLE_EXECUTABLE_FILE")
        .map(PathBuf::from)
        .filter(|p| p.exists())
        .or_else(|| env::current_exe().ok());
    let Some(exe) = exe else {
        return false;
    };
    let exe_str = exe.to_string_lossy().replace('\'', "''");
    let ps_script = format!("Start-Process -FilePath '{}' -Verb RunAs", exe_str);
    let utf16: Vec<u8> = ps_script
        .encode_utf16()
        .flat_map(|u| u.to_le_bytes())
        .collect();
    let encoded = BASE64.encode(&utf16);

    new_hidden_command("powershell")
        .args([
            "-NoProfile",
            "-ExecutionPolicy",
            "Bypass",
            "-EncodedCommand",
            &encoded,
        ])
        .status()
        .map(|s| s.success())
        .unwrap_or(false)
}

fn load_window_icon(src_dir: &Path) -> Option<Icon> {
    let icon_path = src_dir.join("assets").join("icon.png");
    let img = image::open(&icon_path).ok()?.into_rgba8();
    let (width, height) = img.dimensions();
    Icon::from_rgba(img.into_raw(), width, height).ok()
}

fn mime_for_path(path: &Path) -> &'static str {
    match path
        .extension()
        .and_then(|e| e.to_str())
        .map(|s| s.to_ascii_lowercase())
        .as_deref()
    {
        Some("html") | Some("htm") => "text/html; charset=utf-8",
        Some("css") => "text/css; charset=utf-8",
        Some("js") | Some("mjs") => "application/javascript; charset=utf-8",
        Some("json") => "application/json; charset=utf-8",
        Some("svg") => "image/svg+xml",
        Some("png") => "image/png",
        Some("ico") => "image/x-icon",
        Some("jpg") | Some("jpeg") => "image/jpeg",
        Some("woff2") => "font/woff2",
        Some("woff") => "font/woff",
        _ => "application/octet-stream",
    }
}

fn start_streaming_process(
    base_dir: &Path,
    stream_state: &Arc<Mutex<StreamState>>,
    proxy: tao::event_loop::EventLoopProxy<UserEvent>,
) {
    let mut guard = stream_state.lock().unwrap();
    if guard.child.is_some() {
        return;
    }

    let py_cmd = get_python_command(base_dir);
    let script_path = get_script_path(base_dir);
    let cwd = get_backend_cwd(base_dir);
    let interval_arg = format!("--interval={}", guard.interval);

    let mut cmd = new_hidden_command(&py_cmd);
    cmd.arg(&script_path)
        .arg("--stream")
        .arg(&interval_arg)
        .current_dir(&cwd)
        .stdin(Stdio::piped())
        .stdout(Stdio::piped())
        .stderr(Stdio::null());

    if let Ok(mut child) = cmd.spawn() {
        let stdin = child.stdin.take();
        let stdout = child.stdout.take();
        guard.stdin = stdin;
        guard.child = Some(child);

        if let Some(out) = stdout {
            let state_clone = Arc::clone(stream_state);
            std::thread::spawn(move || {
                let reader = BufReader::new(out);
                for line_res in reader.lines() {
                    let Ok(line) = line_res else {
                        break;
                    };
                    let trimmed = line.trim();
                    if trimmed.is_empty() {
                        continue;
                    }
                    if let Ok(metric) = serde_json::from_str::<Value>(trimmed) {
                        let _ = proxy.send_event(UserEvent::DispatchJs {
                            event_name: "live-metrics".to_string(),
                            payload: metric,
                        });
                    }
                }
                if let Ok(mut s) = state_clone.lock() {
                    s.child = None;
                    s.stdin = None;
                }
            });
        }
    }
}

fn handle_get_system_info(
    base_dir: &Path,
    proxy: tao::event_loop::EventLoopProxy<UserEvent>,
    req_id: u64,
) {
    let py_cmd = get_python_command(base_dir);
    let script_path = get_script_path(base_dir);
    let cwd = get_backend_cwd(base_dir);

    std::thread::spawn(move || {
        let mut cmd = new_hidden_command(&py_cmd);
        cmd.arg(&script_path)
            .current_dir(&cwd)
            .stdout(Stdio::piped())
            .stderr(Stdio::piped());

        let result = match cmd.spawn() {
            Ok(mut child) => {
                let stdout = child.stdout.take();
                let stderr = child.stderr.take();

                let proxy_err = proxy.clone();
                let stderr_handle = std::thread::spawn(move || {
                    let mut err_acc = String::new();
                    if let Some(err_pipe) = stderr {
                        let reader = BufReader::new(err_pipe);
                        for line_res in reader.lines() {
                            if let Ok(line) = line_res {
                                let trimmed = line.trim();
                                if trimmed.starts_with("{\"_progress\":") {
                                    if let Ok(parsed) = serde_json::from_str::<Value>(trimmed) {
                                        let _ = proxy_err.send_event(UserEvent::DispatchJs {
                                            event_name: "init-progress".to_string(),
                                            payload: parsed,
                                        });
                                    }
                                } else if !trimmed.is_empty() {
                                    err_acc.push_str(&line);
                                    err_acc.push('\n');
                                }
                            }
                        }
                    }
                    err_acc
                });

                let mut stdout_data = String::new();
                if let Some(mut out_pipe) = stdout {
                    let _ = out_pipe.read_to_string(&mut stdout_data);
                }

                let status = child.wait();
                let stderr_data = stderr_handle.join().unwrap_or_default();

                match status {
                    Ok(st) if st.success() && !stdout_data.trim().is_empty() => {
                        match serde_json::from_str::<Value>(stdout_data.trim()) {
                            Ok(parsed) => json!({ "success": true, "data": parsed }),
                            Err(e) => json!({
                                "success": false,
                                "error": format!("Failed to parse JSON: {}", e),
                                "raw": stdout_data
                            }),
                        }
                    }
                    Ok(st) => {
                        let err_msg = if !stderr_data.is_empty() {
                            stderr_data
                        } else {
                            format!("Python exited with code {:?}", st.code())
                        };
                        json!({ "success": false, "error": err_msg })
                    }
                    Err(e) => json!({ "success": false, "error": e.to_string() }),
                }
            }
            Err(e) => json!({
                "success": false,
                "error": format!("Failed to launch Python ({}): {}", py_cmd, e)
            }),
        };

        let _ = proxy.send_event(UserEvent::IpcResponse {
            id: req_id,
            result,
        });
    });
}

fn webview_data_dir() -> PathBuf {
    let base = env::var_os("LOCALAPPDATA")
        .map(PathBuf::from)
        .unwrap_or_else(env::temp_dir);
    let dir = base.join("SystemDetails").join("WebView2");
    let _ = fs::create_dir_all(&dir);
    dir
}

fn documents_dir() -> PathBuf {
    if let Ok(profile) = env::var("USERPROFILE") {
        let docs = PathBuf::from(profile).join("Documents");
        if docs.exists() {
            return docs;
        }
    }
    env::current_dir().unwrap_or_else(|_| PathBuf::from("."))
}

fn handle_export_report(args: Value, proxy: tao::event_loop::EventLoopProxy<UserEvent>, req_id: u64) {
    std::thread::spawn(move || {
        let format = args
            .get("format")
            .and_then(|v| v.as_str())
            .unwrap_or("html");
        let data = args.get("data").cloned().unwrap_or_else(|| json!({}));

        let default_ext = match format {
            "json" => "json",
            "txt" => "txt",
            _ => "html",
        };
        let comp_name = data
            .get("overview")
            .and_then(|o| o.get("computerName"))
            .and_then(|v| v.as_str())
            .filter(|s| !s.is_empty())
            .unwrap_or("System");

        let ts_ms = SystemTime::now()
            .duration_since(UNIX_EPOCH)
            .map(|d| d.as_millis())
            .unwrap_or(0);

        let default_name = format!("SystemReport-{}-{}.{}", comp_name, ts_ms, default_ext);

        let dialog = rfd::FileDialog::new()
            .set_title("Export System Diagnostics Report")
            .set_directory(documents_dir())
            .set_file_name(&default_name)
            .add_filter("HTML Webpage Document (*.html)", &["html", "htm"])
            .add_filter("JSON Diagnostics Data (*.json)", &["json"])
            .add_filter("Text Diagnostic Summary (*.txt)", &["txt"]);

        let result = match dialog.save_file() {
            None => json!({ "success": false, "canceled": true }),
            Some(file_path) => {
                let lower = file_path.to_string_lossy().to_ascii_lowercase();
                let content = if lower.ends_with(".json") {
                    serde_json::to_string_pretty(&data).unwrap_or_else(|_| "{}".to_string())
                } else if lower.ends_with(".txt") {
                    report::generate_text_report(&data)
                } else {
                    report::generate_html_report(&data)
                };
                match fs::write(&file_path, content.as_bytes()) {
                    Ok(_) => json!({
                        "success": true,
                        "filePath": file_path.to_string_lossy().into_owned()
                    }),
                    Err(e) => json!({
                        "success": false,
                        "error": e.to_string()
                    }),
                }
            }
        };

        let _ = proxy.send_event(UserEvent::IpcResponse {
            id: req_id,
            result,
        });
    });
}

const PRELOAD_BRIDGE_JS: &str = r#"
(function () {
    let nextId = 1;
    const pending = new Map();
    const listeners = {
        'live-metrics': new Set(),
        'init-progress': new Set()
    };

    function callBackend(cmd, args) {
        return new Promise((resolve) => {
            const id = nextId++;
            pending.set(id, resolve);
            window.ipc.postMessage(JSON.stringify({ id, cmd, args: args || {} }));
        });
    }

    window.__rustIpcResolve = function (id, result) {
        const resolve = pending.get(id);
        if (resolve) {
            pending.delete(id);
            resolve(result);
        }
    };

    window.__rustDispatch = function (eventName, payload) {
        const set = listeners[eventName];
        if (!set) return;
        set.forEach((cb) => {
            try { cb(payload); } catch (e) { console.error(e); }
        });
    };

    window.api = {
        getSystemInfo: () => callBackend('get-system-info'),
        startStream: () => callBackend('start-stream'),
        stopStream: () => callBackend('stop-stream'),
        setStreamInterval: (interval) => callBackend('set-stream-interval', { interval }),
        relaunchAsAdmin: () => callBackend('relaunch-as-admin'),
        openExternal: (url) => callBackend('open-external', { url }),
        exportReport: (format, data) => callBackend('export-report', { format, data }),
        onLiveMetrics: (callback) => {
            listeners['live-metrics'].add(callback);
            return () => listeners['live-metrics'].delete(callback);
        },
        onInitProgress: (callback) => {
            listeners['init-progress'].add(callback);
            return () => listeners['init-progress'].delete(callback);
        }
    };

    window.addEventListener('keydown', (e) => {
        if (e.key === 'F12' || (e.ctrlKey && e.shiftKey && e.key.toLowerCase() === 'i')) {
            e.preventDefault();
            callBackend('toggle-devtools');
        }
    });
})();
"#;

fn main() {
    let no_elevate = env::args().any(|a| a == "--no-elevate");
    if !no_elevate && !check_process_elevated() && check_user_is_admin_account() {
        if relaunch_elevated() {
            return;
        }
    }

    let base_dir = app_base_dir();
    let src_dir = get_src_dir(&base_dir);
    let stream_state = Arc::new(Mutex::new(StreamState::new()));

    let event_loop = EventLoopBuilder::<UserEvent>::with_user_event().build();
    let proxy = event_loop.create_proxy();

    let mut window_builder = WindowBuilder::new()
        .with_title("Hardware Intelligence & System Diagnostics")
        .with_inner_size(LogicalSize::new(1240.0, 860.0))
        .with_min_inner_size(LogicalSize::new(1000.0, 680.0));

    if let Some(icon) = load_window_icon(&src_dir) {
        window_builder = window_builder.with_window_icon(Some(icon));
    }

    let window = window_builder.build(&event_loop).expect("Failed to create window");

    let src_root = src_dir.clone();
    let ipc_base_dir = base_dir.clone();
    let ipc_stream_state = Arc::clone(&stream_state);
    let ipc_proxy = proxy.clone();

    let mut web_context = WebContext::new(Some(webview_data_dir()));
    let webview = WebViewBuilder::new_with_web_context(&mut web_context)
        .with_background_color((10, 13, 20, 255))
        .with_devtools(true)
        .with_initialization_script(PRELOAD_BRIDGE_JS)
        .with_custom_protocol("app".into(), move |_webview_id, request| {
            let uri_path = request.uri().path();
            let rel = uri_path.trim_start_matches('/');
            let rel_path = if rel.is_empty() { "index.html" } else { rel };

            let mut target = src_root.clone();
            for comp in Path::new(rel_path).components() {
                if let std::path::Component::Normal(seg) = comp {
                    target.push(seg);
                }
            }

            match fs::read(&target) {
                Ok(bytes) => Response::builder()
                    .status(200)
                    .header(CONTENT_TYPE, mime_for_path(&target))
                    .body(Cow::Owned(bytes))
                    .unwrap(),
                Err(_) => Response::builder()
                    .status(404)
                    .header(CONTENT_TYPE, "text/plain; charset=utf-8")
                    .body(Cow::Borrowed(b"Not Found" as &[u8]))
                    .unwrap(),
            }
        })
        .with_ipc_handler(move |req| {
            let Ok(parsed) = serde_json::from_str::<IpcRequest>(req.body()) else {
                return;
            };
            let id = parsed.id;
            match parsed.cmd.as_str() {
                "get-system-info" => {
                    handle_get_system_info(&ipc_base_dir, ipc_proxy.clone(), id);
                }
                "start-stream" => {
                    start_streaming_process(&ipc_base_dir, &ipc_stream_state, ipc_proxy.clone());
                    let _ = ipc_proxy.send_event(UserEvent::IpcResponse {
                        id,
                        result: json!({ "success": true }),
                    });
                }
                "stop-stream" => {
                    if let Ok(mut st) = ipc_stream_state.lock() {
                        st.stop();
                    }
                    let _ = ipc_proxy.send_event(UserEvent::IpcResponse {
                        id,
                        result: json!({ "success": true }),
                    });
                }
                "set-stream-interval" => {
                    let val = parsed
                        .args
                        .get("interval")
                        .and_then(|v| v.as_f64())
                        .unwrap_or(0.5);
                    let mut restarted = false;
                    let interval = {
                        let mut st = ipc_stream_state.lock().unwrap();
                        if val > 0.0 && !val.is_nan() {
                            st.interval = val;
                        }
                        let cur = st.interval;
                        let mut wrote = false;
                        if let Some(ref mut stdin) = st.stdin {
                            let line = format!("interval:{}\n", cur);
                            if stdin.write_all(line.as_bytes()).is_ok() && stdin.flush().is_ok() {
                                wrote = true;
                            }
                        }
                        if !wrote && st.child.is_some() {
                            st.stop();
                            restarted = true;
                        }
                        cur
                    };
                    if restarted {
                        start_streaming_process(&ipc_base_dir, &ipc_stream_state, ipc_proxy.clone());
                    }
                    let _ = ipc_proxy.send_event(UserEvent::IpcResponse {
                        id,
                        result: json!({ "success": true, "interval": interval }),
                    });
                }
                "relaunch-as-admin" => {
                    let p = ipc_proxy.clone();
                    std::thread::spawn(move || {
                        if relaunch_elevated() {
                            let _ = p.send_event(UserEvent::Quit);
                        }
                    });
                    let _ = ipc_proxy.send_event(UserEvent::IpcResponse {
                        id,
                        result: json!({ "success": true }),
                    });
                }
                "open-external" => {
                    let url = parsed
                        .args
                        .get("url")
                        .and_then(|v| v.as_str())
                        .unwrap_or("");
                    let res = if url.starts_with("https://") || url.starts_with("http://") {
                        match new_hidden_command("cmd")
                            .args(["/C", "start", "", url])
                            .spawn()
                        {
                            Ok(_) => json!({ "success": true }),
                            Err(e) => json!({ "success": false, "error": e.to_string() }),
                        }
                    } else {
                        json!({ "success": false })
                    };
                    let _ = ipc_proxy.send_event(UserEvent::IpcResponse { id, result: res });
                }
                "export-report" => {
                    handle_export_report(parsed.args, ipc_proxy.clone(), id);
                }
                "toggle-devtools" => {
                    let _ = ipc_proxy.send_event(UserEvent::DispatchJs {
                        event_name: "__toggle_devtools".to_string(),
                        payload: Value::Null,
                    });
                    let _ = ipc_proxy.send_event(UserEvent::IpcResponse {
                        id,
                        result: json!({ "success": true }),
                    });
                }
                _ => {
                    let _ = ipc_proxy.send_event(UserEvent::IpcResponse {
                        id,
                        result: json!({ "success": false, "error": "Unknown command" }),
                    });
                }
            }
        })
        .with_url("app://localhost/index.html")
        .build(&window)
        .expect("Failed to create WebView");

    event_loop.run(move |event, _, control_flow| {
        *control_flow = ControlFlow::Wait;

        match event {
            Event::WindowEvent {
                event: WindowEvent::CloseRequested,
                ..
            } => {
                if let Ok(mut st) = stream_state.lock() {
                    st.stop();
                }
                *control_flow = ControlFlow::Exit;
            }
            Event::UserEvent(user_ev) => match user_ev {
                UserEvent::DispatchJs {
                    event_name,
                    payload,
                } => {
                    if event_name == "__toggle_devtools" {
                        if webview.is_devtools_open() {
                            webview.close_devtools();
                        } else {
                            webview.open_devtools();
                        }
                    } else {
                        let ev_json = serde_json::to_string(&event_name).unwrap_or_default();
                        let pay_json = serde_json::to_string(&payload).unwrap_or_else(|_| "null".into());
                        let js = format!("window.__rustDispatch({}, {});", ev_json, pay_json);
                        let _ = webview.evaluate_script(&js);
                    }
                }
                UserEvent::IpcResponse { id, result } => {
                    let res_json = serde_json::to_string(&result).unwrap_or_else(|_| "null".into());
                    let js = format!("window.__rustIpcResolve({}, {});", id, res_json);
                    let _ = webview.evaluate_script(&js);
                }
                UserEvent::Quit => {
                    if let Ok(mut st) = stream_state.lock() {
                        st.stop();
                    }
                    *control_flow = ControlFlow::Exit;
                }
            },
            _ => {}
        }
    });
}
