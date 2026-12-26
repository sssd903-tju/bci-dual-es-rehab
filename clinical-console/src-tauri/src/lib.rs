use serde::{Deserialize, Serialize};
use std::{
    env, fs,
    io::{self, BufRead, BufReader},
    path::{Path, PathBuf},
    process::{Child, Command, Stdio},
    sync::{mpsc, Arc, Mutex},
    thread,
    time::{Duration, Instant},
};
use tauri::{Manager, RunEvent, State};

const HOST: &str = "127.0.0.1";
const PYTHON: &str = "/Library/Frameworks/Python.framework/Versions/3.11/bin/python3";
const READY_TIMEOUT: Duration = Duration::from_secs(12);
const STOP_TIMEOUT: Duration = Duration::from_millis(2500);

fn bridge_dir() -> Result<PathBuf, String> {
    // Both target/debug and target/release/bundle/macos/... live in the repo.
    // Finder may launch the app with an unrelated working directory.
    let executable = env::current_exe().unwrap_or_default();
    executable
        .ancestors()
        .chain(Path::new(env!("CARGO_MANIFEST_DIR")).ancestors())
        .filter(|base| base.join("clinical-console/src-tauri/Cargo.toml").is_file())
        .map(|base| base.join("eeg-bridge"))
        .find(|root| root.join("eeg_bridge/server.py").is_file())
        .ok_or_else(|| "未找到工作台项目中的 eeg-bridge 目录".into())
}

fn python() -> Command {
    Command::new(if Path::new(PYTHON).is_file() {
        PYTHON
    } else {
        "python3"
    })
}

fn bridge_command() -> Result<Command, String> {
    let dir = bridge_dir()?;
    // Resolve the desktop app's access to the project before starting the
    // Python readiness timeout, including any macOS folder access prompt.
    fs::File::open(dir.join("eeg_bridge/server.py"))
        .map_err(|e| format!("无法读取信号桥，请检查工作台的项目目录访问权限（{e}）"))?;
    let mut command = python();
    command
        .current_dir(&dir)
        .env("PYTHONPATH", &dir)
        // EOF on the pipe also stops Python if the desktop process crashes.
        .env("EEG_BRIDGE_PARENT_PIPE", "1")
        .args([
            "-m",
            "eeg_bridge.server",
            "--host",
            HOST,
            "--port",
            "0",
            "--no-static",
            "--recordings",
        ])
        .arg(dir.join("recordings"));
    Ok(command)
}

#[derive(Clone, Debug, Default, Serialize)]
struct BridgeEndpoint {
    url: String,
    port: u16,
    pid: u32,
    running: bool,
    error: Option<String>,
}

#[derive(Deserialize)]
struct Ready {
    host: String,
    port: u16,
    pid: u32,
}

fn read_ready(stdout: &mut impl BufRead, child_pid: u32) -> Result<BridgeEndpoint, String> {
    for line in stdout.split(b'\n') {
        let line = line.map_err(|e| e.to_string())?;
        let Some(json) = line.strip_prefix(b"EEG_BRIDGE_READY ") else {
            continue;
        };
        let ready: Ready =
            serde_json::from_slice(json).map_err(|e| format!("启动响应无效：{e}"))?;
        if ready.host != HOST || ready.port == 0 || ready.pid != child_pid {
            return Err("信号桥地址或进程标识不匹配".into());
        }
        return Ok(BridgeEndpoint {
            url: format!("http://{HOST}:{}", ready.port),
            port: ready.port,
            pid: ready.pid,
            running: true,
            error: None,
        });
    }
    Err("信号桥启动时退出，请检查 Python 环境和依赖".into())
}

struct BridgeProcess(Child);

impl BridgeProcess {
    fn spawn(
        mut command: Command,
    ) -> Result<(Self, mpsc::Receiver<Result<BridgeEndpoint, String>>), String> {
        let mut process = Self(
            command
                .stdin(Stdio::piped())
                .stdout(Stdio::piped())
                .stderr(Stdio::piped())
                .spawn()
                .map_err(|e| format!("无法启动信号桥：{e}"))?,
        );
        let pid = process.0.id();
        let mut stdout = BufReader::new(process.0.stdout.take().unwrap());
        let mut stderr = process.0.stderr.take().unwrap();
        let (sender, receiver) = mpsc::channel();
        thread::spawn(move || {
            let _ = sender.send(read_ready(&mut stdout, pid));
            let _ = io::copy(&mut stdout, &mut io::sink());
        });
        thread::spawn(move || {
            let _ = io::copy(&mut stderr, &mut io::sink());
        });
        Ok((process, receiver))
    }
}

impl Drop for BridgeProcess {
    fn drop(&mut self) {
        let child = &mut self.0;
        if matches!(child.try_wait(), Ok(Some(_))) {
            return;
        }
        #[cfg(unix)]
        {
            // SAFETY: this is the owned, unreaped direct child. No other
            // thread can wait on it or release its PID during this call.
            unsafe { libc::kill(child.id() as libc::pid_t, libc::SIGTERM) };
        }
        // Also signal EOF on platforms without Unix signals.
        #[cfg(not(unix))]
        drop(child.stdin.take());
        let deadline = Instant::now() + STOP_TIMEOUT;
        while Instant::now() < deadline {
            if matches!(child.try_wait(), Ok(Some(_))) {
                return;
            }
            thread::sleep(
                Duration::from_millis(20).min(deadline.saturating_duration_since(Instant::now())),
            );
        }
        let _ = child.kill();
        let _ = child.wait();
    }
}

#[derive(Default)]
struct BridgeState {
    process: Option<BridgeProcess>,
    endpoint: BridgeEndpoint,
    exiting: bool,
}

impl BridgeState {
    fn fail(&mut self, error: String) -> String {
        self.process = None;
        self.endpoint = BridgeEndpoint {
            error: Some(error.clone()),
            ..Default::default()
        };
        error
    }

    fn status(&mut self) -> BridgeEndpoint {
        if let Some(process) = self.process.as_mut() {
            if self.endpoint.running {
                match process.0.try_wait() {
                    Ok(None) => (),
                    Ok(Some(status)) => {
                        self.fail(format!("信号桥已退出（{status}）"));
                    }
                    Err(e) => {
                        self.fail(format!("无法读取信号桥状态：{e}"));
                    }
                }
            }
        }
        self.endpoint.clone()
    }

    fn shutdown(&mut self) {
        self.exiting = true;
        self.process = None;
        self.endpoint = BridgeEndpoint::default();
    }
}

type Supervisor = Arc<Mutex<BridgeState>>;

fn start(
    supervisor: &Supervisor,
    command: Result<Command, String>,
    timeout: Duration,
) -> Result<BridgeEndpoint, String> {
    let receiver = {
        let mut state = supervisor.lock().unwrap();
        if state.exiting {
            return Err("工作台正在退出".into());
        }
        if state.process.is_some() && !state.endpoint.running {
            return Err("信号桥正在启动".into());
        }
        state.process = None;
        state.endpoint = BridgeEndpoint::default();
        let (process, receiver) = command
            .and_then(BridgeProcess::spawn)
            .map_err(|e| state.fail(e))?;
        state.process = Some(process);
        receiver
    };

    // Keep the process reachable by shutdown even while Python imports modules.
    let result = receiver
        .recv_timeout(timeout)
        .map_err(|_| "信号桥启动超时".to_string())
        .and_then(|response| response);
    let mut state = supervisor.lock().unwrap();
    if state.exiting {
        return Err("工作台正在退出".into());
    }
    state.endpoint = result.map_err(|e| state.fail(e))?;
    let endpoint = state.status();
    if let Some(error) = endpoint.error {
        return Err(error);
    }
    Ok(endpoint)
}

#[tauri::command]
fn get_bridge_endpoint(supervisor: State<'_, Supervisor>) -> BridgeEndpoint {
    supervisor.lock().unwrap().status()
}

#[tauri::command]
async fn restart_bridge(supervisor: State<'_, Supervisor>) -> Result<BridgeEndpoint, String> {
    let supervisor = supervisor.inner().clone();
    tauri::async_runtime::spawn_blocking(move || {
        start(&supervisor, bridge_command(), READY_TIMEOUT)
    })
    .await
    .map_err(|e| e.to_string())?
}

#[tauri::command]
fn open_recordings_dir() -> Result<(), String> {
    let path = bridge_dir()?.join("recordings");
    fs::create_dir_all(&path).map_err(|e| e.to_string())?;
    let opener = if cfg!(target_os = "macos") {
        "open"
    } else if cfg!(windows) {
        "explorer"
    } else {
        "xdg-open"
    };
    let status = Command::new(opener)
        .arg(path)
        .status()
        .map_err(|e| e.to_string())?;
    if !status.success() {
        return Err(format!("无法打开记录目录（{status}）"));
    }
    Ok(())
}

pub fn run() {
    tauri::Builder::default()
        .manage(Supervisor::default())
        .setup(|app| {
            let supervisor = app.state::<Supervisor>().inner().clone();
            tauri::async_runtime::spawn_blocking(move || {
                if let Err(error) = start(&supervisor, bridge_command(), READY_TIMEOUT) {
                    eprintln!("信号桥启动失败：{error}");
                }
            });
            Ok(())
        })
        .invoke_handler(tauri::generate_handler![
            get_bridge_endpoint,
            restart_bridge,
            open_recordings_dir
        ])
        .build(tauri::generate_context!())
        .expect("工作台初始化失败")
        .run(|app, event| {
            if matches!(event, RunEvent::ExitRequested { .. } | RunEvent::Exit) {
                app.state::<Supervisor>().lock().unwrap().shutdown();
            }
        });
}

#[cfg(test)]
mod tests {
    use super::*;

    fn script(code: &str) -> Result<Command, String> {
        let mut command = python();
        command.args(["-c", code]);
        Ok(command)
    }

    #[test]
    fn finds_project_without_using_working_directory() {
        let dir = bridge_dir().unwrap();
        let command = bridge_command().unwrap();
        assert_eq!(command.get_current_dir(), Some(dir.as_path()));
        assert_eq!(
            command.get_args().last(),
            Some(dir.join("recordings").as_os_str())
        );
    }

    #[test]
    fn accepts_only_bound_loopback_endpoint_from_our_child() {
        let valid = "log\nEEG_BRIDGE_READY {\"host\":\"127.0.0.1\",\"port\":40123,\"pid\":45}\n";
        let endpoint = read_ready(&mut valid.as_bytes(), 45).unwrap();
        assert_eq!(endpoint.url, "http://127.0.0.1:40123");
        assert_eq!(endpoint.pid, 45);
        assert!(read_ready(&mut valid.as_bytes(), 46).is_err());
        for invalid in [
            valid.replace("127.0.0.1", "0.0.0.0"),
            valid.replace("40123", "0"),
            valid.replace("40123", "65536"),
            "EEG_BRIDGE_READY invalid".to_string(),
            "log only".to_string(),
        ] {
            assert!(read_ready(&mut invalid.as_bytes(), 45).is_err());
        }
    }

    #[test]
    fn restart_and_exit_reap_children_with_busy_output_pipes() {
        // Exercise real OS pipes and signals without binding a network port.
        let stub = r#"
import os, signal, sys
signal.signal(signal.SIGTERM, lambda *_: sys.exit(0))
sys.stderr.write("x" * 262144)
print('EEG_BRIDGE_READY {"host":"127.0.0.1","port":40123,"pid":%d}' % os.getpid(), flush=True)
sys.stdout.write("x" * 262144)
sys.stdin.read()
"#;
        let supervisor = Supervisor::default();
        let first = start(&supervisor, script(stub), READY_TIMEOUT).unwrap();
        let second = start(&supervisor, script(stub), READY_TIMEOUT).unwrap();
        assert_ne!(first.pid, second.pid);
        let mut state = supervisor.lock().unwrap();
        assert_eq!(state.status().pid, second.pid);
        state.shutdown();
        state.shutdown();
        assert!(!state.status().running);
        #[cfg(unix)]
        for pid in [first.pid, second.pid] {
            // Signal 0 checks whether the process still exists without killing it.
            assert_eq!(unsafe { libc::kill(pid as libc::pid_t, 0) }, -1);
            assert_eq!(io::Error::last_os_error().raw_os_error(), Some(libc::ESRCH));
        }
    }

    #[test]
    fn silent_process_times_out_and_cannot_publish_a_stale_endpoint() {
        let supervisor = Supervisor::default();
        let result = start(
            &supervisor,
            script("import time; time.sleep(60)"),
            Duration::from_millis(100),
        );
        assert!(result.unwrap_err().contains("超时"));
        let mut state = supervisor.lock().unwrap();
        assert!(state.process.is_none());
        let endpoint = state.status();
        assert!(endpoint.error.is_some());
        assert!(!endpoint.running);
        assert!(endpoint.url.is_empty());
    }

    #[test]
    fn exit_while_starting_cancels_readiness_and_prevents_relaunch() {
        let supervisor = Supervisor::default();
        let worker = supervisor.clone();
        let launch = thread::spawn(move || {
            start(
                &worker,
                script("import sys; sys.stdin.read()"),
                READY_TIMEOUT,
            )
        });
        let deadline = Instant::now() + READY_TIMEOUT;
        while supervisor.lock().unwrap().process.is_none() {
            assert!(!launch.is_finished() && Instant::now() < deadline);
            thread::sleep(Duration::from_millis(5));
        }
        supervisor.lock().unwrap().shutdown();
        assert!(launch.join().unwrap().is_err());
        assert!(start(&supervisor, script("pass"), READY_TIMEOUT)
            .unwrap_err()
            .contains("正在退出"));
        assert!(supervisor.lock().unwrap().process.is_none());
    }
}
