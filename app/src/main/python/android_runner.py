import os
import threading
import traceback
from pathlib import Path

_server_thread = None
_lock = threading.Lock()

def _apply_env(cfg):
    data_dir = cfg.get("data_dir") or "."
    Path(data_dir).mkdir(parents=True, exist_ok=True)
    songs = cfg.get("songs_dir") or str(Path(data_dir) / "songs")
    Path(songs).mkdir(parents=True, exist_ok=True)
    os.environ["BOT_DATA_DIR"] = data_dir
    os.environ["BOT_DB_PATH"] = cfg.get("db_path") or str(Path(data_dir) / "bot_data.sqlite3")
    os.environ["BOT_SONGS_DIR"] = songs
    os.environ["BOT_LOG_PATH"] = cfg.get("log_path") or str(Path(data_dir) / "bot.log")
    os.environ.setdefault("APP_ADMIN_PIN", str(cfg.get("admin_pin") or "1234"))

def start_backend(cfg):
    global _server_thread
    with _lock:
        if _server_thread and _server_thread.is_alive():
            return "already_running"
        _apply_env(cfg or {})

        def _target():
            try:
                import app_backend
                app_backend.run_server()
            except Exception:
                log_path = os.environ.get("BOT_LOG_PATH")
                if log_path:
                    try:
                        with open(log_path, "a", encoding="utf-8") as f:
                            f.write("\n[android_runner] backend crash:\n")
                            f.write(traceback.format_exc())
                    except Exception:
                        pass

        _server_thread = threading.Thread(target=_target, name="SingerEssamBackend", daemon=True)
        _server_thread.start()
        return "started"

def is_running():
    t = _server_thread
    return bool(t and t.is_alive())
