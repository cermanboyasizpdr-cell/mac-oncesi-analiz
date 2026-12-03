use std::process::{Child, Command};
use std::sync::Mutex;
use tauri::Manager;

struct BackendProcess(Mutex<Option<Child>>);

#[tauri::command]
fn backend_status(state: tauri::State<BackendProcess>) -> bool {
    if let Ok(mut guard) = state.0.lock() {
        if let Some(child) = guard.as_mut() {
            return matches!(child.try_wait(), Ok(None));
        }
    }
    false
}

fn spawn_python_backend(app: &tauri::App) -> Option<Child> {
    let app_data_dir = app
        .path()
        .app_data_dir()
        .unwrap_or_else(|_| std::path::PathBuf::from("."));
    let _ = std::fs::create_dir_all(&app_data_dir);

    let candidates = [
        "backend/.venv/Scripts/python.exe",
        "../backend/.venv/Scripts/python.exe",
        "python",
        "python3",
    ];

    for py in candidates {
        let mut cmd = Command::new(py);
        cmd.args(["-m", "uvicorn", "app.main:app", "--host", "127.0.0.1", "--port", "8765"])
            .env("MAC_ONCESI_DATA_DIR", &app_data_dir);

        if std::path::Path::new("backend/app/main.py").exists() {
            cmd.current_dir("backend");
        } else if std::path::Path::new("../backend/app/main.py").exists() {
            cmd.current_dir("../backend");
        }

        if let Ok(child) = cmd.spawn() {
            return Some(child);
        }
    }
    None
}

#[cfg_attr(mobile, tauri::mobile_entry_point)]
pub fn run() {
    tauri::Builder::default()
        .manage(BackendProcess(Mutex::new(None)))
        .setup(|app| {
            let child = spawn_python_backend(app);
            if let Ok(mut guard) = app.state::<BackendProcess>().0.lock() {
                *guard = child;
            }
            Ok(())
        })
        .on_window_event(|window, event| {
            if let tauri::WindowEvent::Destroyed = event {
                if let Ok(mut guard) = window.state::<BackendProcess>().0.lock() {
                    if let Some(mut child) = guard.take() {
                        let _ = child.kill();
                    }
                }
            }
        })
        .invoke_handler(tauri::generate_handler![backend_status])
        .run(tauri::generate_context!())
        .expect("Tauri uygulaması başlatılırken hata oluştu");
}
