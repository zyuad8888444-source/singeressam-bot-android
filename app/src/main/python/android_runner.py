import os
import threading
import traceback
from pathlib import Path

_bot_thread = None
_bot_lock = threading.Lock()


def _apply_env(cfg):
    data_dir = cfg.get("data_dir") or "."
    Path(data_dir).mkdir(parents=True, exist_ok=True)
    songs = cfg.get("songs_dir") or str(Path(data_dir) / "songs")
    Path(songs).mkdir(parents=True, exist_ok=True)
    os.environ["BOT_DATA_DIR"] = data_dir
    os.environ["BOT_DB_PATH"] = cfg.get("db_path") or str(Path(data_dir) / "bot_data.sqlite3")
    os.environ["BOT_SONGS_DIR"] = songs
    os.environ["BOT_LOG_PATH"] = cfg.get("log_path") or str(Path(data_dir) / "bot.log")
    token = (cfg.get("token") or "").strip()
    if token:
        os.environ["BOT_TOKEN"] = token
    admin = str(cfg.get("admin_id") or "").strip()
    if admin:
        os.environ["ADMIN_ID"] = admin
    support = (cfg.get("support_user") or "").strip().lstrip("@")
    if support:
        os.environ["SUPPORT_USER"] = support


def start_bot(cfg):
    global _bot_thread
    with _bot_lock:
        if _bot_thread and _bot_thread.is_alive():
            return "already_running"
        _apply_env(cfg or {})

        def _target():
            try:
                import SingerEssamBot as bot
                # allow restart after stop
                try:
                    bot.RUN = True
                except Exception:
                    pass
                bot.main()
            except Exception:
                log_path = os.environ.get("BOT_LOG_PATH")
                if log_path:
                    try:
                        with open(log_path, "a", encoding="utf-8") as f:
                            f.write("\n[android_runner] crash:\n")
                            f.write(traceback.format_exc())
                    except Exception:
                        pass

        _bot_thread = threading.Thread(target=_target, name="SingerEssamBot", daemon=True)
        _bot_thread.start()
        return "started"


def stop_bot():
    try:
        import SingerEssamBot as bot
        bot.RUN = False
        return "stopping"
    except Exception:
        return "not_loaded"


def is_running():
    t = _bot_thread
    return bool(t and t.is_alive())
