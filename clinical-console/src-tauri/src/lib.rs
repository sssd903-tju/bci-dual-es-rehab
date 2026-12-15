use serde::{Deserialize, Serialize};
use std::{
    env, fs,
    io::{self, BufRead, BufReader, Read},
    path::PathBuf,
    process::{Child, Command, Stdio},
    sync::{mpsc, Mutex},
    thread,
    time::{Duration, Instant},
};
use tauri::{Manager, RunEvent, State};

const READY: &str = "BCI_TCM_BRIDGE_READY ";
const HOST: &str = "127.0.0.1";

#[derive(Deserialize)]
struct Ready {
    host: String,
    port: u16,
    pid: u32,
    data_dir: String,
}

#[derive(Clone, Default, Serialize)]
struct BridgeEndpoint {
    url: String,
    port: u16,
    pid: u32,
    data_dir: String,
    launch_mode: String,
    running: bool,
    last_error: Option<String>,
}

#[derive(Default)]
struct BridgeProcess {
    child: Option<Child>,
    endpoint: BridgeEndpoint,
    exiting: bool,
}

struct BridgeManager(Mutex<BridgeProcess>);

fn bridge_command() -> io::Result<(Command, &'static str)> {
    let name = format!("bci-tcm-bridge{}", env::consts::EXE_SUFFIX);
    let adjacent = env::current_exe()?.with_file_name(name);
    if adjacent.is_file() {
        return Ok((Command::new(adjacent), "sidecar"));
    }
    #[cfg(debug_assertions)]
    {
        let shell = std::path::Path::new(env!("CARGO_MANIFEST_DIR"));
        let staged = shell.join(format!(
            "binaries/bci-tcm-bridge-{}{}",
            env!("TAURI_ENV_TARGET_TRIPLE"),
            env::consts::EXE_SUFFIX
        ));
        if staged.is_file() {
            return Ok((Command::new(staged), "staged"));
        }
        let mut python =
            Command::new(env::var_os("BCI_TCM_PYTHON").unwrap_or_else(|| "python3".into()));
        python
            .args(["-m", "bci_tcm_rehab.bridge.server"])
            .env("PYTHONPATH", shell.join("../../src"));
        Ok((python, "python"))
    }
    #[cfg(not(debug_assertions))]
    Err(io::Error::new(io::ErrorKind::NotFound, "缺少打包的桥服务"))
}

fn parse_ready(line: &str) -> Result<Ready, String> {
    let ready: Ready = serde_json::from_str(line).map_err(|e| e.to_string())?;
    if ready.host != HOST || ready.port == 0 || ready.pid == 0 || ready.data_dir.is_empty() {
        return Err("桥服务启动信息无效".into());
    }
    Ok(ready)
}

fn drain_output(stdout: impl Read + Send + 'static) -> mpsc::Receiver<Result<Ready, String>> {
    let (tx, rx) = mpsc::channel();
    thread::spawn(move || {
        let mut reader = BufReader::new(stdout);
        // Diagnostic lines may use a Windows code page. Only readiness is JSON.
        for line in reader.by_ref().split(b'\n').map_while(Result::ok) {
            if let Some(json) = line.strip_prefix(READY.as_bytes()) {
                let _ = tx.send(parse_ready(&String::from_utf8_lossy(json)));
                break;
            }
        }
        drop(tx);
        let _ = io::copy(&mut reader, &mut io::sink());
    });
    rx
}

impl BridgeProcess {
    fn start(&mut self) -> Result<BridgeEndpoint, String> {
        if self.exiting {
            return Err("正在退出".into());
        }
        self.stop();
        self.endpoint = BridgeEndpoint {
            data_dir: self.endpoint.data_dir.clone(),
            ..Default::default()
        };
        let result = self.launch();
        if let Err(message) = result {
            self.stop();
            self.endpoint.last_error = Some(message.clone());
            return Err(message);
        }
        Ok(self.endpoint.clone())
    }

    fn launch(&mut self) -> Result<(), String> {
        let (mut command, mode) = bridge_command().map_err(|e| e.to_string())?;
        self.endpoint.launch_mode = mode.into();
        command
            .args(["--host", HOST, "--port", "0", "--no-static", "--data-dir"])
            .arg(&self.endpoint.data_dir)
            .env("BCI_TCM_SUPERVISED", "1")
            .stdin(Stdio::piped())
            .stdout(Stdio::piped())
            .stderr(Stdio::piped());
        #[cfg(unix)]
        {
            use std::os::unix::process::CommandExt;
            command.process_group(0);
        }
        #[cfg(windows)]
        {
            use std::os::windows::process::CommandExt;
            command.creation_flags(0x08000000); // CREATE_NO_WINDOW
        }
        let mut child = command
            .spawn()
            .map_err(|e| format!("启动桥服务失败 ({mode}): {e}"))?;
        let stdout = child.stdout.take().unwrap();
        let stderr = child.stderr.take().unwrap();
        self.child = Some(child);
        thread::spawn(move || {
            let mut reader = BufReader::new(stderr);
            if io::copy(&mut reader, &mut io::stderr()).is_err() {
                let _ = io::copy(&mut reader, &mut io::sink());
            }
        });
        let ready = drain_output(stdout)
            .recv_timeout(Duration::from_secs(15))
            .map_err(|e| format!("未收到桥服务启动信息: {e}"))??;
        self.endpoint.url = format!("http://{HOST}:{}", ready.port);
        self.endpoint.port = ready.port;
        self.endpoint.pid = ready.pid;
        self.endpoint.data_dir = ready.data_dir;
        self.endpoint.running = true;
        Ok(())
    }

    fn status(&mut self) -> BridgeEndpoint {
        if let Some(child) = self.child.as_mut() {
            match child.try_wait() {
                Ok(None) => (),
                Ok(Some(status)) => {
                    self.child = None;
                    self.endpoint.running = false;
                    self.endpoint.last_error = Some(format!("桥服务已退出 ({status})"));
                }
                Err(err) => self.endpoint.last_error = Some(err.to_string()),
            }
        }
        self.endpoint.clone()
    }

    fn stop(&mut self) {
        self.endpoint.running = false;
        let Some(mut child) = self.child.take() else {
            return;
        };
        if let Ok(Some(_)) = child.try_wait() {
            return;
        }

        // Prefer the Python worker in our private group so the one-file
        // bootloader can wait for it and remove its extraction directory.
        #[cfg(unix)]
        unsafe {
            let group = child.id() as libc::pid_t;
            let worker = self.endpoint.pid as libc::pid_t;
            let target = if worker > 0 && libc::getpgid(worker) == group {
                worker
            } else {
                -group
            };
            libc::kill(target, libc::SIGTERM);
        }
        drop(child.stdin.take());
        let deadline = Instant::now() + Duration::from_millis(2500);
        while Instant::now() < deadline {
            if let Ok(Some(_)) = child.try_wait() {
                return;
            }
            thread::sleep(Duration::from_millis(25));
        }

        #[cfg(unix)]
        unsafe {
            libc::kill(-(child.id() as libc::pid_t), libc::SIGKILL);
        }
        #[cfg(windows)]
        {
            use std::os::windows::process::CommandExt;
            let _ = Command::new("taskkill")
                .creation_flags(0x08000000)
                .args(["/T", "/F", "/PID", &child.id().to_string()])
                .status();
        }
        let _ = child.kill();
        let _ = child.wait();
    }
}

impl Drop for BridgeProcess {
    fn drop(&mut self) {
        self.stop();
    }
}

#[tauri::command]
fn get_bridge_endpoint(state: State<'_, BridgeManager>) -> BridgeEndpoint {
    match state.0.try_lock() {
        Ok(mut bridge) => bridge.status(),
        Err(_) => BridgeEndpoint::default(), // startup or restart in progress
    }
}

#[tauri::command]
async fn restart_bridge(app: tauri::AppHandle) -> Result<BridgeEndpoint, String> {
    tauri::async_runtime::spawn_blocking(move || {
        app.state::<BridgeManager>().0.lock().unwrap().start()
    })
    .await
    .map_err(|e| e.to_string())?
}

#[tauri::command]
fn open_data_dir(state: State<'_, BridgeManager>) -> Result<(), String> {
    let path = state
        .0
        .try_lock()
        .map_err(|_| "桥服务启动中")?
        .endpoint
        .data_dir
        .clone();
    #[cfg(target_os = "macos")]
    let program = "open";
    #[cfg(windows)]
    let program = "explorer";
    #[cfg(not(any(target_os = "macos", windows)))]
    let program = "xdg-open";
    Command::new(program)
        .arg(path)
        .spawn()
        .map_err(|e| e.to_string())?;
    Ok(())
}

pub fn run() {
    let app = tauri::Builder::default()
        .setup(|app| {
            let data = match env::var_os("BCI_TCM_DATA_DIR").filter(|v| !v.is_empty()) {
                Some(path) => std::path::absolute(PathBuf::from(path))?,
                None => app.path().local_data_dir()?.join("bci-tcm-rehab"),
            };
            fs::create_dir_all(&data)?;
            let endpoint = BridgeEndpoint {
                data_dir: data.to_string_lossy().into_owned(),
                ..Default::default()
            };
            app.manage(BridgeManager(Mutex::new(BridgeProcess {
                endpoint,
                child: None,
                exiting: false,
            })));
            let handle = app.handle().clone();
            thread::spawn(move || {
                let state = handle.state::<BridgeManager>();
                let mut bridge = state.0.lock().unwrap();
                if let Err(e) = bridge.start() {
                    eprintln!("{e}");
                }
            });
            Ok(())
        })
        .invoke_handler(tauri::generate_handler![
            get_bridge_endpoint,
            restart_bridge,
            open_data_dir
        ])
        .build(tauri::generate_context!())
        .expect("无法启动智针脑康");

    app.run(|handle, event| {
        if matches!(event, RunEvent::ExitRequested { .. } | RunEvent::Exit) {
            let state = handle.state::<BridgeManager>();
            let mut bridge = state.0.lock().unwrap();
            bridge.exiting = true;
            bridge.stop();
        }
    });
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn reads_first_ready_line_after_diagnostics() {
        let log = b"boot\xff\nBCI_TCM_BRIDGE_READY {\"host\":\"127.0.0.1\",\"port\":32807,\"pid\":31,\"data_dir\":\"/tmp/test\"}\nmore\n";
        let ready = drain_output(&log[..])
            .recv_timeout(Duration::from_secs(1))
            .unwrap()
            .unwrap();
        assert_eq!((ready.port, ready.pid), (32807, 31));
        assert_eq!(ready.data_dir, "/tmp/test");
    }

    #[test]
    fn rejects_invalid_or_remote_endpoints() {
        for input in [
            "bad",
            r#"{"host":"127.0.0.1","port":0,"pid":1,"data_dir":"/tmp"}"#,
            r#"{"host":"0.0.0.0","port":1234,"pid":2,"data_dir":"/tmp"}"#,
        ] {
            assert!(parse_ready(input).is_err());
        }
    }

    #[cfg(unix)]
    #[test]
    fn shutdown_waits_for_worker_cleanup_and_is_idempotent() {
        use std::os::unix::process::CommandExt;
        let mut child = Command::new("/bin/sh")
            .args([
                "-c",
                "trap 'echo closed; exit 0' TERM; echo ready; while :; do sleep 0.1; done",
            ])
            .process_group(0)
            .stdout(Stdio::piped())
            .spawn()
            .unwrap();
        let mut output = BufReader::new(child.stdout.take().unwrap()).lines();
        let mut bridge = BridgeProcess::default();
        bridge.endpoint.pid = child.id();
        bridge.child = Some(child);
        assert_eq!(output.next().unwrap().unwrap(), "ready");
        bridge.stop();
        bridge.stop();
        assert!(bridge.child.is_none());
        assert_eq!(output.next().unwrap().unwrap(), "closed");
    }
}
