#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
════════════════════════════════════════════════════════════════════
  Singer Essam Bot — v5.0  (ملف واحد متكامل)
════════════════════════════════════════════════════════════════════
  المزايا:
    • توليد أغاني فعلية (mail.tm → magic-link → محرك التوليد → تنزيل mp3)
    • نظام نقاط: كل أغنية 5 نقاط، تعديل الوصف 2 نقاط (قابلة للتعديل)
    • روابط دعوة: الداعي يأخذ نقاطًا، المدعو يأخذ نقاطًا (يحددها الأدمن)
    • اشتراك إجباري في القنوات (يضيفها الأدمن) والتحقق قبل الاستخدام
    • وضع صيانة: لا أحد يستخدم البوت غير الأدمن
    • شحن وخصم نقاط من لوحة الإدارة + سجل حركة النقاط
    • باقات نجوم تيليجرام (Stars) مباشرة + التواصل مع الأدمن
    • حظر / فك حظر / بث / إحصائيات / نسخة احتياطية / مشرفون
    • حماية: تحقق صلاحيات على كل زر، حدود معدّل، تحقق من الدفع،
             استعلامات مُعاملة، تنقية الأسماء، منع حقن HTML، حد تزامن
    • توفير مساحة: يُحذف الصوت والغلاف من السيرفر فور نجاح الإرسال،
             وإعادة الإرسال من المكتبة تتم بـfile_id من تيليجرام (بدون ملف)

  التشغيل:
      pip install requests
      python3 SingerEssamBot.py

  متغيرات اختيارية:
      BOT_TOKEN / ADMIN_ID / DB_PATH / MAX_JOBS / LOG_LEVEL
════════════════════════════════════════════════════════════════════
"""

from __future__ import annotations

import html
import json
import logging
import os
import random
import re
import shutil
import signal
import sqlite3
import string
import sys
import tempfile
import threading
import time
from logging.handlers import RotatingFileHandler
from pathlib import Path
from typing import Any, Optional

try:
    import requests
except ImportError:  # pragma: no cover
    sys.exit("المكتبة المطلوبة غير موجودة. نفّذ:  pip install requests")

# ═════════════════════════════ إعدادات عامة ═════════════════════════════

APP_NAME = "Singer Essam"
APP_VER = "5.5"

BOT_TOKEN = os.environ.get("BOT_TOKEN", "").strip() or (
    "9125369084:AAFBZB9sCxFmt3ChJaNwHxJTTwoGRRQcbAI"
)
ADMIN_ID = int(os.environ.get("ADMIN_ID", "9114608450"))

SUPPORT_USER = os.environ.get("SUPPORT_USER", "SHLIBRINT").strip().lstrip("@") or "SHLIBRINT"
SUPPORT_URL = f"https://t.me/{SUPPORT_USER}"

BASE_DIR = Path(__file__).resolve().parent
DB_PATH = Path(os.environ.get("DB_PATH", "").strip() or (BASE_DIR / "bot.db"))
SONGS_DIR = Path(os.environ.get('BOT_SONGS_DIR') or (BASE_DIR / 'songs'))
LOG_PATH = Path(os.environ.get('BOT_LOG_PATH') or (BASE_DIR / 'bot.log'))

MAX_JOBS = max(1, int(os.environ.get("MAX_JOBS", "2")))
MIN_DISK_MB = max(50, int(os.environ.get("MIN_DISK_MB", "150")))
LOG_LEVEL = os.environ.get("LOG_LEVEL", "INFO").upper()

PROMPT_MIN, PROMPT_MAX = 5, 600
PROMPT_STORE_MAX = max(120, int(os.environ.get("PROMPT_STORE_MAX", "280")))
RATE_LIMIT_MESSAGES = 12
RATE_LIMIT_WINDOW = 10.0
SUB_CACHE_OK = 180.0
SUB_CACHE_MISS = 20.0
SUB_CACHE_MAX = 2000
RATE_CACHE_MAX = 3000
STATE_MAX = 2000
POINTS_LOG_DAYS = max(3, int(os.environ.get("POINTS_LOG_DAYS", "14")))
POINTS_LOG_PER_USER = max(20, int(os.environ.get("POINTS_LOG_PER_USER", "60")))
SONGS_PER_USER = max(10, int(os.environ.get("SONGS_PER_USER", "40")))
PAYMENTS_KEEP_DAYS = max(7, int(os.environ.get("PAYMENTS_KEEP_DAYS", "30")))
ENGINE_ACCOUNTS_MAX = max(3, int(os.environ.get("ENGINE_ACCOUNTS_MAX", "8")))
DB_VACUUM_EVERY = max(6, int(os.environ.get("DB_VACUUM_EVERY", "24")))  # maintenance ticks

# ═════════════════════════════ سجلات ═════════════════════════════

log = logging.getLogger("singer")


def setup_logging() -> None:
    log.setLevel(getattr(logging, LOG_LEVEL, logging.INFO))
    fmt = logging.Formatter("%(asctime)s | %(levelname)-7s | %(message)s", "%Y-%m-%d %H:%M:%S")
    try:
        fh = RotatingFileHandler(LOG_PATH, maxBytes=400_000, backupCount=1, encoding="utf-8")
        fh.setFormatter(fmt)
        log.addHandler(fh)
    except OSError:
        pass
    sh = logging.StreamHandler(sys.stdout)
    sh.setFormatter(fmt)
    log.addHandler(sh)


def redact(text: str) -> str:
    """يمنع ظهور التوكن في أي سجل."""
    if not text:
        return text
    return text.replace(BOT_TOKEN, "***") if BOT_TOKEN else text


# ═════════════════════════════ قاعدة البيانات ═════════════════════════════

DB_LOCK = threading.RLock()
_conn: Optional[sqlite3.Connection] = None


def db() -> sqlite3.Connection:
    global _conn
    if _conn is None:
        DB_PATH.parent.mkdir(parents=True, exist_ok=True)
        con = sqlite3.connect(str(DB_PATH), check_same_thread=False, timeout=30.0)
        con.row_factory = sqlite3.Row
        con.execute("PRAGMA journal_mode=WAL")
        con.execute("PRAGMA synchronous=NORMAL")
        con.execute("PRAGMA busy_timeout=10000")
        con.execute("PRAGMA foreign_keys=ON")
        con.execute("PRAGMA temp_store=FILE")
        con.execute("PRAGMA cache_size=-2048")
        con.execute("PRAGMA mmap_size=0")
        _conn = con
    return _conn


def q(sql: str, params: tuple = ()) -> list:
    with DB_LOCK:
        return db().execute(sql, params).fetchall()


def q1(sql: str, params: tuple = ()) -> Optional[Any]:
    with DB_LOCK:
        return db().execute(sql, params).fetchone()


def x(sql: str, params: tuple = ()) -> int:
    with DB_LOCK:
        con = db()
        cur = con.execute(sql, params)
        con.commit()
        return cur.rowcount


DEFAULT_SETTINGS = {
    "song_price": "5",
    "edit_price": "2",
    "maintenance": "0",
    "invite_enabled": "1",
    "invite_reward": "1",
    "invitee_reward": "0",
    "welcome_bonus": "0",
    "force_sub": "1",
    "offset": "0",
    "bot_username": "",
    "keep_files": "0",  # 0 = يُحذف الصوت من السيرفر فور الإرسال
    "transfer_enabled": "1",
    "transfer_min": "5",
    "transfer_fee_pct": "0",
    "balance_notify": "1",
    "max_songs_per_user": "40",
    "points_log_days_cfg": "14",
    "tracks_limit": "2",
    "keep_cover": "1",
}

SCHEMA = """
CREATE TABLE IF NOT EXISTS users (
    user_id        INTEGER PRIMARY KEY,
    username       TEXT    DEFAULT '',
    first_name     TEXT    DEFAULT '',
    points         INTEGER DEFAULT 0,
    invited_by     INTEGER,
    invited_count  INTEGER DEFAULT 0,
    invite_credited INTEGER DEFAULT 0,
    banned         INTEGER DEFAULT 0,
    blocked        INTEGER DEFAULT 0,
    joined_ok      INTEGER DEFAULT 0,
    songs          INTEGER DEFAULT 0,
    stars_paid     INTEGER DEFAULT 0,
    created_at     TEXT    DEFAULT '',
    last_seen      TEXT    DEFAULT ''
);

CREATE TABLE IF NOT EXISTS admins (
    user_id  INTEGER PRIMARY KEY,
    added_by INTEGER,
    added_at TEXT DEFAULT ''
);

CREATE TABLE IF NOT EXISTS channels (
    id          INTEGER PRIMARY KEY AUTOINCREMENT,
    chat_id     TEXT UNIQUE NOT NULL,
    title       TEXT DEFAULT '',
    invite_link TEXT DEFAULT '',
    created_at  TEXT DEFAULT ''
);

CREATE TABLE IF NOT EXISTS songs (
    id         INTEGER PRIMARY KEY AUTOINCREMENT,
    user_id    INTEGER NOT NULL,
    title      TEXT DEFAULT '',
    prompt     TEXT DEFAULT '',
    audio_path TEXT DEFAULT '',
    cover_path TEXT DEFAULT '',
    file_id       TEXT DEFAULT '',
    cover_file_id TEXT DEFAULT '',
    status     TEXT DEFAULT 'done',
    created_at TEXT DEFAULT ''
);

CREATE INDEX IF NOT EXISTS idx_songs_user ON songs(user_id);

CREATE TABLE IF NOT EXISTS points_log (
    id     INTEGER PRIMARY KEY AUTOINCREMENT,
    user_id INTEGER NOT NULL,
    delta  INTEGER NOT NULL,
    reason TEXT DEFAULT '',
    ts     TEXT DEFAULT ''
);

CREATE INDEX IF NOT EXISTS idx_points_user ON points_log(user_id);

CREATE TABLE IF NOT EXISTS packages (
    id     INTEGER PRIMARY KEY AUTOINCREMENT,
    points INTEGER NOT NULL,
    stars  INTEGER NOT NULL,
    active INTEGER DEFAULT 1,
    created_at TEXT DEFAULT ''
);

CREATE TABLE IF NOT EXISTS payments (
    id         INTEGER PRIMARY KEY AUTOINCREMENT,
    payload    TEXT UNIQUE NOT NULL,
    user_id    INTEGER NOT NULL,
    points     INTEGER NOT NULL,
    stars      INTEGER NOT NULL,
    status     TEXT DEFAULT 'pending',
    charge_id  TEXT DEFAULT '',
    created_at TEXT DEFAULT '',
    paid_at    TEXT DEFAULT ''
);

CREATE TABLE IF NOT EXISTS settings (
    key   TEXT PRIMARY KEY,
    value TEXT DEFAULT ''
);

CREATE TABLE IF NOT EXISTS reply_tokens (
    token      TEXT PRIMARY KEY,
    user_id    INTEGER NOT NULL,
    admin_id   INTEGER NOT NULL,
    used       INTEGER DEFAULT 0,
    created_at TEXT DEFAULT ''
);
CREATE INDEX IF NOT EXISTS idx_reply_tokens_user ON reply_tokens(user_id, used);
"""


def _ensure_columns() -> None:
    """ترقية تلقائية: قواعد قديمة ما فيها أعمدة file_id → نضيفها بلا فقدان بيانات."""
    wanted = {
        "songs": {
            "file_id": "TEXT DEFAULT ''",
            "cover_file_id": "TEXT DEFAULT ''",
        },
    }
    for table, cols in wanted.items():
        try:
            have = {row["name"] for row in q(f"PRAGMA table_info({table})")}
        except sqlite3.Error:
            continue
        for col, decl in cols.items():
            if col in have:
                continue
            try:
                x(f"ALTER TABLE {table} ADD COLUMN {col} {decl}")
                log.info("db upgrade: %s.%s added", table, col)
            except sqlite3.Error as exc:
                log.warning("db upgrade failed %s.%s: %s", table, col, exc)


def _prune_engine_accounts() -> None:
    """يحذف الحسابات المستنفدة القديمة ويحدّد العدد الإجمالي لتخفيف القاعدة."""
    try:
        _accounts_table()
        x(
            "DELETE FROM engine_accounts WHERE status IN ('spent','dead','empty')"
            " AND created_at < datetime('now','-3 days')"
        )
        # إبقاء أحدث حسابات جاهزة فقط
        rows = q("SELECT id FROM engine_accounts WHERE status='ok' ORDER BY COALESCE(last_ok, created_at) DESC")
        for r in rows[ENGINE_ACCOUNTS_MAX:]:
            x("DELETE FROM engine_accounts WHERE id=?", (int(r["id"]),))
        # حد أقصى عام
        rows2 = q("SELECT id FROM engine_accounts ORDER BY id DESC")
        for r in rows2[ENGINE_ACCOUNTS_MAX * 2:]:
            x("DELETE FROM engine_accounts WHERE id=?", (int(r["id"]),))
    except Exception:
        pass


def init_db() -> None:
    with DB_LOCK:
        con = db()
        con.executescript(SCHEMA)
        # فهارس خفيفة للأداء/التنظيف
        con.execute("CREATE INDEX IF NOT EXISTS idx_users_last_seen ON users(last_seen)")
        con.execute("CREATE INDEX IF NOT EXISTS idx_points_ts ON points_log(ts)")
        con.execute("CREATE INDEX IF NOT EXISTS idx_payments_status ON payments(status, created_at)")
        con.execute("CREATE INDEX IF NOT EXISTS idx_songs_created ON songs(created_at)")
        con.commit()
    _ensure_columns()
    for k, v in DEFAULT_SETTINGS.items():
        if q1("SELECT 1 FROM settings WHERE key=?", (k,)) is None:
            x("INSERT INTO settings(key, value) VALUES(?, ?)", (k, v))
    if not q1("SELECT 1 FROM packages LIMIT 1"):
        now = utcnow()
        for pts, stars in ((50, 50), (200, 150), (500, 300), (1000, 500)):
            x(
                "INSERT INTO packages(points, stars, active, created_at) VALUES(?,?,1,?)",
                (pts, stars, now),
            )
    try:
        cleanup_db(light=True)
    except Exception:
        pass


def utcnow() -> str:
    return time.strftime("%Y-%m-%d %H:%M:%S", time.gmtime())


def _trim_text(v: Any, n: int) -> str:
    t = str(v or "")
    return t if len(t) <= n else t[: max(0, n - 1)] + "…"


def cleanup_db(light: bool = False) -> dict:
    """تنظيف دوري يبقي قاعدة البيانات صغيرة جدًا حتى مع كثرة المستخدمين."""
    stats = {"points_log": 0, "songs": 0, "payments": 0, "accounts": 0, "paths": 0}
    try:
        days = max(3, setting_int("points_log_days_cfg", POINTS_LOG_DAYS))
        songs_per_user = max(10, setting_int("max_songs_per_user", SONGS_PER_USER))
        # 1) سجل النقاط: احتفظ بآخر فترة + آخر N لكل مستخدم
        x("DELETE FROM points_log WHERE ts < datetime('now', ?)", (f"-{days} days",))
        rows = q(
            "SELECT user_id, COUNT(*) c FROM points_log GROUP BY user_id HAVING c > ?",
            (POINTS_LOG_PER_USER,),
        )
        for r in rows:
            uid = int(r["user_id"])
            keep = q(
                "SELECT id FROM points_log WHERE user_id=? ORDER BY id DESC LIMIT ?",
                (uid, POINTS_LOG_PER_USER),
            )
            if keep:
                min_keep = int(keep[-1]["id"])
                x("DELETE FROM points_log WHERE user_id=? AND id < ?", (uid, min_keep))
                stats["points_log"] += 1

        # 2) الأغاني: احتفظ بآخر N لكل مستخدم + احذف المسارات الميتة
        rows = q(
            "SELECT user_id, COUNT(*) c FROM songs GROUP BY user_id HAVING c > ?",
            (songs_per_user,),
        )
        for r in rows:
            uid = int(r["user_id"])
            keep = q("SELECT id FROM songs WHERE user_id=? ORDER BY id DESC LIMIT ?", (uid, songs_per_user))
            if keep:
                min_keep = int(keep[-1]["id"])
                x("DELETE FROM songs WHERE user_id=? AND id < ?", (uid, min_keep))
                stats["songs"] += 1
        # مسارات الملفات المحلية لا معنى لها بعد الحذف الفوري
        stats["paths"] = x(
            "UPDATE songs SET audio_path='', cover_path='' WHERE (audio_path<>'' OR cover_path<>'') AND file_id<>''"
        )

        # 3) المدفوعات المعلقة القديمة
        stats["payments"] = x(
            "DELETE FROM payments WHERE status='pending' AND created_at < datetime('now', ?)",
            (f"-{PAYMENTS_KEEP_DAYS} days",),
        )

        # 4) حسابات المحرك
        _prune_engine_accounts()

        # 4c) رموز الرد لمرة واحدة
        x("DELETE FROM reply_tokens WHERE created_at < datetime('now','-7 days') OR used=1 AND created_at < datetime('now','-2 days')")
        rows = q("SELECT token FROM reply_tokens ORDER BY created_at DESC")
        for r in rows[2000:]:
            x("DELETE FROM reply_tokens WHERE token=?", (r["token"],))

        # 5) تقليص حجم WAL
        with DB_LOCK:
            con = db()
            con.execute("PRAGMA wal_checkpoint(TRUNCATE)")
            if not light and (_MAINT.get("ticks", 0) % DB_VACUUM_EVERY == 0):
                con.execute("VACUUM")
            con.commit()
    except Exception as exc:
        log.warning("cleanup_db: %s", exc)
    return stats


# ═════════════════════════════ الإعدادات ═════════════════════════════


def setting_get(key: str, default: str = "") -> str:
    row = q1("SELECT value FROM settings WHERE key=?", (key,))
    if row is None:
        return default
    return row["value"] if row["value"] is not None else default


def setting_int(key: str, default: int = 0) -> int:
    try:
        return int(setting_get(key, str(default)))
    except (TypeError, ValueError):
        return default


def setting_set(key: str, value: Any) -> None:
    x(
        "INSERT INTO settings(key, value) VALUES(?,?) "
        "ON CONFLICT(key) DO UPDATE SET value=excluded.value",
        (key, str(value)),
    )


def flag(key: str) -> bool:
    return setting_get(key, "0") == "1"


def maintenance_on() -> bool:
    return flag("maintenance")


def force_sub_on() -> bool:
    return flag("force_sub")


def invite_on() -> bool:
    return flag("invite_enabled")


# ═════════════════════════════ المستخدمون والنقاط ═════════════════════════════


def esc(value: Any) -> str:
    return html.escape(str(value if value is not None else ""), quote=False)


def is_owner(uid: Optional[int]) -> bool:
    return bool(uid) and int(uid) == ADMIN_ID


def is_admin(uid: Optional[int]) -> bool:
    if not uid:
        return False
    if int(uid) == ADMIN_ID:
        return True
    return q1("SELECT 1 FROM admins WHERE user_id=?", (int(uid),)) is not None


def is_banned(uid: Optional[int]) -> bool:
    if not uid:
        return False
    row = q1("SELECT banned FROM users WHERE user_id=?", (int(uid),))
    return bool(row and row["banned"])


def get_user(uid: int) -> Optional[sqlite3.Row]:
    return q1("SELECT * FROM users WHERE user_id=?", (int(uid),))


def ensure_user(user: dict) -> sqlite3.Row:
    uid = int(user["id"])
    now = utcnow()
    uname = (user.get("username") or "")[:64]
    fname = (user.get("first_name") or "")[:128]
    with DB_LOCK:
        con = db()
        cur = con.execute(
            "INSERT OR IGNORE INTO users(user_id, username, first_name, points, created_at, last_seen)"
            " VALUES(?,?,?,?,?,?)",
            (uid, uname, fname, setting_int("welcome_bonus", 0), now, now),
        )
        is_new = cur.rowcount > 0
        con.execute(
            "UPDATE users SET username=?, first_name=?, last_seen=?, blocked=0 WHERE user_id=?",
            (uname, fname, now, uid),
        )
        con.commit()
    if is_new:
        bonus = setting_int("welcome_bonus", 0)
        if bonus:
            x(
                "INSERT INTO points_log(user_id, delta, reason, ts) VALUES(?,?,?,?)",
                (uid, bonus, "welcome", now),
            )
        log.info("user new: %s", uid)
    row = get_user(uid)
    if row is None:
        row = q1("SELECT * FROM users WHERE user_id=?", (uid,))
    if row is None:
        x("INSERT OR IGNORE INTO users(user_id, username, first_name, points, created_at, last_seen) VALUES(?,?,?,?,?,?)",
          (uid, uname, fname, 0, now, now))
        row = get_user(uid)
    return row


def add_points(uid: int, delta: int, reason: str, notify: bool = False, note: str = "") -> None:
    if not delta:
        return
    with DB_LOCK:
        con = db()
        con.execute(
            "UPDATE users SET points = MAX(0, points + ?) WHERE user_id=?", (int(delta), int(uid))
        )
        con.execute(
            "INSERT INTO points_log(user_id, delta, reason, ts) VALUES(?,?,?,?)",
            (int(uid), int(delta), reason[:64], utcnow()),
        )
        con.commit()
    if notify and setting_int("balance_notify", 1):
        try:
            bal = points_of(uid)
            sign = "+" if delta > 0 else ""
            title = "💰 <b>تم شحن حسابك</b>" if delta > 0 else "💸 <b>تم خصم من حسابك</b>"
            body = (
                f"{title}\n"
                "━━━━━━━━━━━━━━━\n"
                f"المبلغ: <b>{sign}{int(delta)}</b> نقطة\n"
                f"السبب: <b>{esc(note or reason)}</b>\n"
                f"الرصيد الحالي: <b>{bal if not is_admin(uid) else '♾️'}</b>\n"
                "━━━━━━━━━━━━━━━"
            )
            send(uid, body, kb([[btn("📊 حسابي", "m:me"), btn("🔙 القائمة", "m:home")]]))
        except Exception:
            pass


def spend_points(uid: int, amount: int, reason: str, notify: bool = False, note: str = "") -> bool:
    if amount <= 0:
        return True
    if is_admin(uid):
        return True
    now = utcnow()
    with DB_LOCK:
        con = db()
        cur = con.execute(
            "UPDATE users SET points = points - ? WHERE user_id=? AND points >= ?",
            (int(amount), int(uid), int(amount)),
        )
        ok = cur.rowcount > 0
        if ok:
            con.execute(
                "INSERT INTO points_log(user_id, delta, reason, ts) VALUES(?,?,?,?)",
                (int(uid), -int(amount), reason[:64], now),
            )
        con.commit()
    if ok and notify and setting_int("balance_notify", 1):
        try:
            bal = points_of(uid)
            body = (
                "💸 <b>تم خصم من حسابك</b>\n"
                "━━━━━━━━━━━━━━━\n"
                f"المبلغ: <b>-{int(amount)}</b> نقطة\n"
                f"السبب: <b>{esc(note or reason)}</b>\n"
                f"الرصيد الحالي: <b>{bal}</b>\n"
                "━━━━━━━━━━━━━━━"
            )
            send(uid, body, kb([[btn("📊 حسابي", "m:me"), btn("🔙 القائمة", "m:home")]]))
        except Exception:
            pass
    return ok


def set_points(uid: int, value: int, notify: bool = False, note: str = "") -> None:
    value = max(0, int(value))
    with DB_LOCK:
        con = db()
        old = con.execute("SELECT points FROM users WHERE user_id=?", (int(uid),)).fetchone()
        delta = value - (int(old["points"]) if old else 0)
        con.execute("UPDATE users SET points=? WHERE user_id=?", (value, int(uid)))
        con.execute(
            "INSERT INTO points_log(user_id, delta, reason, ts) VALUES(?,?,?,?)",
            (int(uid), delta, "admin_set", utcnow()),
        )
        con.commit()
    if notify and delta and setting_int("balance_notify", 1):
        try:
            title = "💰 <b>تم شحن حسابك</b>" if delta > 0 else "💸 <b>تم خصم من حسابك</b>"
            send(
                uid,
                f"{title}\n"
                "━━━━━━━━━━━━━━━\n"
                f"المبلغ: <b>{'+' if delta > 0 else ''}{int(delta)}</b> نقطة\n"
                f"السبب: <b>{esc(note or 'تعديل رصيد من الإدارة')}</b>\n"
                f"الرصيد الحالي: <b>{value}</b>\n"
                "━━━━━━━━━━━━━━━",
                kb([[btn("📊 حسابي", "m:me"), btn("🔙 القائمة", "m:home")]]),
            )
        except Exception:
            pass


def points_of(uid: int) -> int:
    if is_admin(uid):
        return 999999999
    row = q1("SELECT points FROM users WHERE user_id=?", (int(uid),))
    return int(row["points"]) if row else 0


# ═════════════════════════════ حدود المعدّل ═════════════════════════════

_RATE: dict[int, list] = {}
_RATE_LOCK = threading.Lock()


def rate_ok(uid: int) -> bool:
    now = time.time()
    with _RATE_LOCK:
        arr = _RATE.setdefault(int(uid), [])
        arr[:] = [t for t in arr if now - t < RATE_LIMIT_WINDOW]
        if len(arr) >= RATE_LIMIT_MESSAGES:
            return False
        arr.append(now)
        if len(_RATE) > RATE_CACHE_MAX:
            # احذف أقدم مفاتيح بسرعة
            for k in list(_RATE.keys())[: max(200, len(_RATE) - RATE_CACHE_MAX + 200)]:
                _RATE.pop(k, None)
        return True


# ═════════════════════════════ حالة المحادثة ═════════════════════════════

STATE: dict[int, dict] = {}
STATE_LOCK = threading.Lock()
ACTIVE_JOBS: set = set()
JOB_SEM = threading.Semaphore(MAX_JOBS)
# إعادة محاولة تلقائية للطلبات التي يعطّلها المحرك — بدون خسارة نقاط المستخدم
JOB_RETRY_DELAY = max(20, int(os.environ.get("JOB_RETRY_DELAY", "90")))
JOB_MAX_AUTO_RETRIES = max(0, int(os.environ.get("JOB_MAX_AUTO_RETRIES", "2")))
_JOB_ATTEMPTS: dict = {}


def set_state(user_id: int, kind: str, **data) -> None:
    with STATE_LOCK:
        STATE[int(user_id)] = {"kind": kind, "data": data, "ts": time.time()}
        if len(STATE) > STATE_MAX:
            # احذف أقدم الحالات
            items = sorted(STATE.items(), key=lambda kv: float((kv[1] or {}).get("ts", 0)))
            for k, _ in items[: max(100, len(STATE) - STATE_MAX + 100)]:
                STATE.pop(k, None)


def get_state(uid: int) -> Optional[dict]:
    with STATE_LOCK:
        st = STATE.get(int(uid))
        if st and time.time() - float(st.get("ts", 0)) > 3600:
            STATE.pop(int(uid), None)
            return None
        return st


def clear_state(uid: int) -> None:
    with STATE_LOCK:
        STATE.pop(int(uid), None)


# ═════════════════════════════ واجهة تيليجرام ═════════════════════════════


class ApiError(Exception):
    def __init__(self, code: int, desc: str, retry_after: Optional[int] = None):
        super().__init__(f"{code}: {desc}")
        self.code = code
        self.desc = desc
        self.retry_after = retry_after


def _flat(params: dict) -> dict:
    out = {}
    for k, v in params.items():
        if v is None:
            continue
        if isinstance(v, bool):
            out[k] = "true" if v else "false"
        elif isinstance(v, (list, dict)):
            out[k] = json.dumps(v, ensure_ascii=False)
        else:
            out[k] = str(v)
    return out


class Api:
    def __init__(self, token: str):
        self.base = f"https://api.telegram.org/bot{token}/"
        self.s = requests.Session()
        self.s.headers["User-Agent"] = f"SingerEssamBot/{APP_VER}"
        adapter = requests.adapters.HTTPAdapter(pool_connections=8, pool_maxsize=16, max_retries=0)
        self.s.mount("https://", adapter)

    def call(
        self,
        method: str,
        params: Optional[dict] = None,
        files: Optional[dict] = None,
        timeout: int = 45,
        retries: int = 3,
    ) -> Any:
        payload = _flat(params or {})
        last_err = "unknown error"
        for attempt in range(max(1, retries)):
            handles = []
            try:
                fd = {}
                if files:
                    for field, spec in files.items():
                        if isinstance(spec, (tuple, list)):
                            path, upload_name = str(spec[0]), str(spec[1] or os.path.basename(str(spec[0])))
                        else:
                            path, upload_name = str(spec), os.path.basename(str(spec))
                        fh = open(path, "rb")
                        handles.append(fh)
                        fd[field] = (upload_name, fh)
                resp = self.s.post(
                    self.base + method,
                    data=payload,
                    files=fd or None,
                    timeout=(15, timeout),
                )
                try:
                    body = resp.json()
                except ValueError:
                    last_err = f"HTTP {resp.status_code}"
                    time.sleep(1.5 * (attempt + 1))
                    continue
                if body.get("ok"):
                    return body.get("result")
                code = int(body.get("error_code") or resp.status_code)
                desc = str(body.get("description") or "error")
                retry_after = (body.get("parameters") or {}).get("retry_after")
                if code == 429:
                    wait = int(retry_after or 3)
                    log.warning("%s: flood wait %ss", method, wait)
                    time.sleep(min(wait, 30))
                    last_err = desc
                    continue
                raise ApiError(code, desc, retry_after)
            except requests.RequestException as exc:
                last_err = exc.__class__.__name__
                log.warning("%s: network %s (try %s)", method, last_err, attempt + 1)
                time.sleep(min(1.2 * (attempt + 1), 5))
            finally:
                for fh in handles:
                    try:
                        fh.close()
                    except Exception:
                        pass
        raise ApiError(0, last_err)


API: Optional[Api] = None
BOT_USERNAME = ""


def api() -> Api:
    assert API is not None, "api not ready"
    return API


def send(chat: int, text: str, kb: Optional[dict] = None) -> Optional[dict]:
    try:
        return api().call(
            "sendMessage",
            {
                "chat_id": chat,
                "text": text[:4000],
                "parse_mode": "HTML",
                "disable_web_page_preview": True,
                "reply_markup": kb,
            },
        )
    except ApiError as err:
        if err.code in (400, 403):
            if "blocked" in err.desc.lower() or err.code == 403:
                x("UPDATE users SET blocked=1 WHERE user_id=?", (int(chat),))
            log.info("send to %s failed: %s", chat, err.desc)
            return None
        raise


def edit(chat: int, message_id: int, text: str, kb: Optional[dict] = None) -> bool:
    try:
        api().call(
            "editMessageText",
            {
                "chat_id": chat,
                "message_id": message_id,
                "text": text[:4000],
                "parse_mode": "HTML",
                "disable_web_page_preview": True,
                "reply_markup": kb,
            },
        )
        return True
    except ApiError as err:
        if "not modified" in err.desc.lower():
            return True
        log.info("edit failed: %s", err.desc)
        return False


def answer_cb(cb_id: str, text: str = "", alert: bool = False) -> None:
    try:
        api().call(
            "answerCallbackQuery",
            {"callback_query_id": cb_id, "text": text[:190], "show_alert": bool(alert)},
        )
    except ApiError:
        pass


# ═════════════════════════════ أزرار ═════════════════════════════


def kb(rows: list) -> dict:
    return {"inline_keyboard": rows}


def btn(text: str, data: str) -> dict:
    return {"text": text, "callback_data": data}


def urlbtn(text: str, url: str) -> dict:
    return {"text": text, "url": url}


# ═════════════════════════════ توليد الأغنية ═════════════════════════════


class GenError(Exception):
    pass


UA = (
    "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 "
    "(KHTML, like Gecko) Chrome/124.0 Safari/537.36"
)
CREVID_BASE = "https://crevid.ai"
AUTH_TRIES = 3
AUTH_DOMAINS = ("example.com", "example.net", "example.org")
MAX_STORED_ACCOUNTS = max(3, int(os.environ.get("MAX_STORED_ACCOUNTS", "6")))
POLL_TIMEOUT = 420
POLL_STEP = 2
# ── استمرارية المحرك: نحفظ حسابات جاهزة قبل الحاجة إليها حتى لا يتعطّل التوليد أبدًا ──
ENGINE_POOL_TARGET = max(1, int(os.environ.get("ENGINE_POOL_TARGET", "3")))
ENGINE_RETRIES = max(3, int(os.environ.get("ENGINE_RETRIES", "5")))
ENGINE_PROXY = os.environ.get("ENGINE_PROXY", "").strip()


def _session() -> requests.Session:
    s = requests.Session()
    s.headers.update({"accept": "*/*", "User-Agent": UA})
    if ENGINE_PROXY:
        s.proxies.update({"http": ENGINE_PROXY, "https": ENGINE_PROXY})
    return s


def _req(
    s: requests.Session,
    method: str,
    url: str,
    *,
    json_body: Optional[dict] = None,
    attempts: int = 3,
    stream: bool = False,
) -> requests.Response:
    last: Optional[Exception] = None
    for i in range(max(1, attempts)):
        try:
            r = s.request(
                method,
                url,
                json=json_body,
                timeout=(15, 60),
                allow_redirects=True,
                stream=stream,
            )
            if r.status_code == 429:
                ra = r.headers.get("Retry-After", "")
                try:
                    wait = float(ra)
                except (TypeError, ValueError):
                    wait = 2.0 * (i + 1)
                time.sleep(min(max(wait, 1.0), 30.0))
                last = GenError("429")
                continue
            if 500 <= r.status_code < 600:
                time.sleep(min(1.0 * (2 ** i), 8.0))
                last = GenError(f"http {r.status_code}")
                continue
            return r
        except requests.RequestException as exc:
            last = exc
            time.sleep(min(1.0 * (2 ** i), 8.0))
    raise GenError(f"request failed: {last}")


def _rand(alphabet: str, n: int) -> str:
    return "".join(random.SystemRandom().choice(alphabet) for _ in range(n))


def _html_unescape(s: str) -> str:
    return (
        s.replace("&amp;", "&")
        .replace("&quot;", '"')
        .replace("&#39;", "'")
        .replace("&lt;", "<")
        .replace("&gt;", ">")
    )


# ═══════════════════════ بريد مؤقت مجاني متعدد (فعلي + تدوير تلقائي) ═══════════════════════
# خدمات كثيرة: 1secmail / mail.tm / mail.gw / guerrillamail / tempmail.lol / dropmail-style API
# الهدف: حسابات محرك بإيميلات حقيقية تعمل، مع تحقق magic-link/OTP عند الحاجة.


class AuthLost(GenError):
    """الجلسة سقطت (401) — نجدّد الحساب ونكمل بدون ما يحس المستخدم."""


class EngineDown(GenError):
    """المحرك نفسه غير متاح (شبكة/حجب/تسجيل مرفوض) — نؤجّل بدل ما نخسّر المستخدم."""


class TempMailError(GenError):
    pass


def _auth_session() -> requests.Session:
    s = _session()
    s.headers.update(
        {
            "content-type": "application/json",
            "origin": CREVID_BASE,
            "referer": CREVID_BASE + "/",
        }
    )
    return s


def _dump_cookies(s: requests.Session) -> str:
    return json.dumps(
        [{"name": c.name, "value": c.value, "domain": c.domain, "path": c.path} for c in s.cookies]
    )


def _load_cookies(s: requests.Session, blob: str) -> None:
    try:
        items = json.loads(blob or "[]")
    except ValueError:
        return
    for c in items:
        try:
            s.cookies.set(c["name"], c["value"], domain=c.get("domain") or "", path=c.get("path") or "/")
        except (KeyError, TypeError):
            continue


def _has_session_cookie(s: requests.Session) -> bool:
    return bool(s.cookies.get("better-auth.session_token") or s.cookies.get("better-auth.session_data"))


def _session_alive(s: requests.Session) -> bool:
    try:
        r = _req(s, "GET", CREVID_BASE + "/api/auth/get-session", attempts=2)
        if r.status_code != 200:
            return False
        data = r.json() or {}
        return isinstance(data, dict) and bool(data.get("user"))
    except Exception:
        return False


def _accounts_table() -> None:
    x(
        "CREATE TABLE IF NOT EXISTS engine_accounts ("
        "id INTEGER PRIMARY KEY AUTOINCREMENT, email TEXT UNIQUE, password TEXT,"
        "cookies TEXT, status TEXT DEFAULT 'ok', created_at TEXT, last_ok TEXT)"
    )


def _save_account(email: str, password: str, s: requests.Session) -> int:
    _accounts_table()
    x(
        "INSERT INTO engine_accounts(email,password,cookies,status,created_at,last_ok)"
        " VALUES(?,?,?,'ok',?,?)"
        " ON CONFLICT(email) DO UPDATE SET cookies=excluded.cookies, status='ok',"
        " last_ok=excluded.last_ok",
        (email, password, _dump_cookies(s), utcnow(), utcnow()),
    )
    row = q1("SELECT id FROM engine_accounts WHERE email=?", (email,))
    return int(row["id"]) if row else 0


def _mark_account(acc_id: int, status: str) -> None:
    if not acc_id:
        return
    try:
        _accounts_table()
        x("UPDATE engine_accounts SET status=? WHERE id=?", (status, acc_id))
    except Exception:
        pass


def _stored_accounts() -> list:
    _accounts_table()
    return q(
        "SELECT * FROM engine_accounts WHERE status='ok'"
        " ORDER BY COALESCE(last_ok,'') DESC LIMIT ?",
        (MAX_STORED_ACCOUNTS,),
    )


def _extract_verify_payload(text: str) -> dict:
    """يستخرج رابط تحقق/مباشرة أو OTP من نص/HTML رسالة بريد."""
    raw = (text or "").strip()
    if not raw:
        return {}
    # links
    links = re.findall(r'https?://[^\s"\'<>]+', raw)
    clean = []
    for u in links:
        u = _html_unescape(u).rstrip(").,;]>\"'")
        low = u.lower()
        if any(k in low for k in ("verify", "magic", "signin", "sign-in", "login", "callback", "token", "confirm", "auth")):
            clean.append(u)
    # prefer crevid links
    clean.sort(key=lambda u: (0 if "crevid" in u.lower() else 1, len(u)))
    if clean:
        return {"link": clean[0], "links": clean[:5]}
    # OTP 6 digits
    m = re.search(r'(?<!\d)(\d{6})(?!\d)', re.sub(r'<[^>]+>', ' ', raw))
    if m:
        return {"otp": m.group(1)}
    return {}


class TempMailbox:
    provider = "base"
    address = ""
    def poll(self, timeout: int = 90, interval: float = 4.0) -> dict:
        raise NotImplementedError
    def close(self) -> None:
        return


class OneSecMailBox(TempMailbox):
    provider = "1secmail"
    def __init__(self, s: requests.Session, address: str):
        self.s = s
        self.address = address
        self.login, self.domain = address.split("@", 1)
        self._seen = set()
    def poll(self, timeout: int = 90, interval: float = 4.0) -> dict:
        deadline = time.time() + timeout
        while time.time() < deadline:
            r = self.s.get(
                "https://www.1secmail.com/api/v1/",
                params={"action": "getMessages", "login": self.login, "domain": self.domain},
                timeout=(10, 25),
            )
            if r.status_code == 200:
                msgs = r.json() if isinstance(r.json(), list) else []
                for m in msgs:
                    mid = str(m.get("id"))
                    if not mid or mid in self._seen:
                        continue
                    self._seen.add(mid)
                    rr = self.s.get(
                        "https://www.1secmail.com/api/v1/",
                        params={"action": "readMessage", "login": self.login, "domain": self.domain, "id": mid},
                        timeout=(10, 25),
                    )
                    if rr.status_code != 200:
                        continue
                    data = rr.json() if isinstance(rr.json(), dict) else {}
                    body = "\n".join([
                        str(data.get("subject") or ""),
                        str(data.get("textBody") or ""),
                        str(data.get("htmlBody") or ""),
                        str(data.get("body") or ""),
                    ])
                    payload = _extract_verify_payload(body)
                    if payload:
                        return payload
            time.sleep(interval)
        return {}


class MailTmBox(TempMailbox):
    provider = "mail.tm"
    def __init__(self, s: requests.Session, base: str, address: str, token: str, password: str):
        self.s = s
        self.base = base.rstrip("/")
        self.address = address
        self.token = token
        self.password = password
        self._seen = set()
    def _headers(self):
        return {"Authorization": f"Bearer {self.token}"}
    def poll(self, timeout: int = 90, interval: float = 4.0) -> dict:
        deadline = time.time() + timeout
        while time.time() < deadline:
            r = self.s.get(self.base + "/messages", headers=self._headers(), timeout=(10, 25))
            if r.status_code == 200:
                data = r.json() or {}
                msgs = data.get("hydra:member") or data.get("messages") or []
                for m in msgs:
                    mid = str(m.get("id") or m.get("@id") or "")
                    if not mid or mid in self._seen:
                        continue
                    self._seen.add(mid)
                    rr = self.s.get(self.base + "/messages/" + mid.rsplit("/", 1)[-1], headers=self._headers(), timeout=(10, 25))
                    if rr.status_code != 200:
                        continue
                    msg = rr.json() or {}
                    parts = []
                    for k in ("subject", "intro", "text", "html"):
                        v = msg.get(k)
                        if isinstance(v, list):
                            parts.extend([str(x) for x in v])
                        elif v:
                            parts.append(str(v))
                    payload = _extract_verify_payload("\n".join(parts))
                    if payload:
                        return payload
            time.sleep(interval)
        return {}


class GuerrillaMailBox(TempMailbox):
    provider = "guerrillamail"
    def __init__(self, s: requests.Session, address: str, sid_token: str):
        self.s = s
        self.address = address
        self.sid_token = sid_token
        self._seen = set()
        self._seq = 0
    def poll(self, timeout: int = 90, interval: float = 4.0) -> dict:
        deadline = time.time() + timeout
        while time.time() < deadline:
            params = {"f": "check_email", "seq": self._seq}
            if self.sid_token:
                params["sid_token"] = self.sid_token
            r = self.s.get("https://api.guerrillamail.com/ajax.php", params=params, timeout=(10, 25))
            if r.status_code == 200:
                data = r.json() or {}
                for m in (data.get("list") or []):
                    mid = str(m.get("mail_id") or "")
                    if not mid or mid in self._seen:
                        continue
                    self._seen.add(mid)
                    rr = self.s.get(
                        "https://api.guerrillamail.com/ajax.php",
                        params={"f": "fetch_email", "email_id": mid, "sid_token": self.sid_token},
                        timeout=(10, 25),
                    )
                    if rr.status_code != 200:
                        continue
                    msg = rr.json() or {}
                    body = "\n".join([str(msg.get("mail_subject") or ""), str(msg.get("mail_body") or ""), str(msg.get("mail_excerpt") or "")])
                    payload = _extract_verify_payload(body)
                    if payload:
                        return payload
            time.sleep(interval)
        return {}


class TempMailLolBox(TempMailbox):
    provider = "tempmail.lol"
    def __init__(self, s: requests.Session, address: str, token: str):
        self.s = s
        self.address = address
        self.token = token
        self._seen = set()
    def poll(self, timeout: int = 90, interval: float = 4.0) -> dict:
        deadline = time.time() + timeout
        while time.time() < deadline:
            r = self.s.get(f"https://api.tempmail.lol/auth/{self.token}", timeout=(10, 25))
            if r.status_code == 200:
                data = r.json() or {}
                for m in (data.get("email") or []):
                    mid = str(m.get("id") or m.get("subject") or "") + "|" + str(m.get("from") or "")
                    if mid in self._seen:
                        continue
                    self._seen.add(mid)
                    body = "\n".join([str(m.get("subject") or ""), str(m.get("body") or ""), str(m.get("html") or "")])
                    payload = _extract_verify_payload(body)
                    if payload:
                        return payload
            time.sleep(interval)
        return {}


def _mk_mail_session() -> requests.Session:
    s = requests.Session()
    s.headers.update({"accept": "application/json, text/plain, */*", "User-Agent": UA})
    if ENGINE_PROXY:
        s.proxies.update({"http": ENGINE_PROXY, "https": ENGINE_PROXY})
    return s


def _prov_1secmail() -> TempMailbox:
    s = _mk_mail_session()
    r = s.get("https://www.1secmail.com/api/v1/", params={"action": "genRandomMailbox", "count": 1}, timeout=(10, 25))
    if r.status_code != 200:
        raise TempMailError(f"1secmail status {r.status_code}")
    data = r.json()
    if not isinstance(data, list) or not data or "@" not in str(data[0]):
        raise TempMailError("1secmail empty")
    return OneSecMailBox(s, str(data[0]).strip())


def _prov_mailtm_like(base: str, name: str) -> TempMailbox:
    s = _mk_mail_session()
    s.headers.update({"content-type": "application/json"})
    base = base.rstrip("/")
    dom = s.get(base + "/domains", timeout=(10, 25))
    if dom.status_code != 200:
        raise TempMailError(f"{name} domains {dom.status_code}")
    dj = dom.json() or {}
    members = dj.get("hydra:member") or dj.get("domains") or []
    domain = ""
    for d in members:
        if isinstance(d, dict) and d.get("domain"):
            if d.get("isActive") is False:
                continue
            domain = str(d["domain"])
            break
    if not domain:
        raise TempMailError(f"{name} no domain")
    address = _rand("abcdefghijklmnopqrstuvwxyz0123456789", 12) + "@" + domain
    password = _rand(string.ascii_letters + string.digits, 14) + "A1!"
    reg = s.post(base + "/accounts", json={"address": address, "password": password}, timeout=(10, 25))
    if reg.status_code not in (200, 201):
        # maybe exists / race
        pass
    tok = s.post(base + "/token", json={"address": address, "password": password}, timeout=(10, 25))
    if tok.status_code != 200:
        raise TempMailError(f"{name} token {tok.status_code}")
    tj = tok.json() or {}
    token = str(tj.get("token") or "")
    if not token:
        raise TempMailError(f"{name} token missing")
    return MailTmBox(s, base, address, token, password)


def _prov_mailtm() -> TempMailbox:
    return _prov_mailtm_like("https://api.mail.tm", "mail.tm")


def _prov_mailgw() -> TempMailbox:
    return _prov_mailtm_like("https://api.mail.gw", "mail.gw")


def _prov_guerrilla() -> TempMailbox:
    s = _mk_mail_session()
    r = s.get("https://api.guerrillamail.com/ajax.php", params={"f": "get_email_address"}, timeout=(10, 25))
    if r.status_code != 200:
        raise TempMailError(f"guerrillamail status {r.status_code}")
    data = r.json() or {}
    addr = str(data.get("email_addr") or "")
    sid = str(data.get("sid_token") or "")
    if "@" not in addr:
        raise TempMailError("guerrillamail no address")
    return GuerrillaMailBox(s, addr, sid)


def _prov_tempmail_lol() -> TempMailbox:
    s = _mk_mail_session()
    r = s.get("https://api.tempmail.lol/generate", timeout=(10, 25))
    if r.status_code != 200:
        raise TempMailError(f"tempmail.lol status {r.status_code}")
    data = r.json() or {}
    addr = str(data.get("address") or "")
    token = str(data.get("token") or "")
    if "@" not in addr or not token:
        raise TempMailError("tempmail.lol invalid")
    return TempMailLolBox(s, addr, token)


MAIL_PROVIDERS = [
    ("1secmail", _prov_1secmail),
    ("mail.tm", _prov_mailtm),
    ("mail.gw", _prov_mailgw),
    ("guerrillamail", _prov_guerrilla),
    ("tempmail.lol", _prov_tempmail_lol),
]


def create_temp_mailbox(logf=None) -> TempMailbox:
    errors = []
    providers = MAIL_PROVIDERS[:]
    random.shuffle(providers)
    for name, fn in providers:
        try:
            box = fn()
            if logf:
                logf("auth", f"بريد مؤقت جاهز ({name}): {box.address}")
            else:
                log.info("temp mail ready (%s): %s", name, box.address)
            return box
        except Exception as exc:
            errors.append(f"{name}:{type(exc).__name__}")
            continue
    raise TempMailError("no temp mail provider available: " + ", ".join(errors[:6]))


def _confirm_crevid_link(link: str) -> bool:
    """يفتح رابط التحقق/الماجيك لينك لتفعيل الجلسة إن وُجد."""
    if not link:
        return False
    try:
        s = _session()
        r = s.get(link, timeout=(15, 40), allow_redirects=True)
        return r.status_code < 500
    except Exception:
        return False


def create_engine_account(logf, exclude: tuple = ()) -> tuple:
    """ينشئ حساب محرك بإيميل مؤقت حقيقي من خدمات مجانية متعددة، مع دعم التحقق."""
    last = ""
    for attempt in range(max(AUTH_TRIES, 5)):
        box = None
        email = ""
        try:
            box = create_temp_mailbox(logf)
            email = box.address
        except Exception:
            # fallback: direct random email (may still work on some deployments)
            email = _rand("abcdefghijklmnopqrstuvwxyz0123456789", 10) + "@" + random.choice(("gmail.com", "outlook.com", "hotmail.com", "yahoo.com", "proton.me"))
            if logf:
                logf("auth", "تعذّر البريد المؤقت — استخدام إيميل احتياطي")
        password = _rand(string.ascii_letters + string.digits, 14) + "!Zk9"
        s = _auth_session()
        body = {"email": email, "password": password, "name": email.split("@")[0]}
        try:
            r = _req(s, "POST", CREVID_BASE + "/api/auth/sign-up/email", json_body=body, attempts=2)
        except GenError as exc:
            last = str(exc)
            try:
                if box:
                    box.close()
            except Exception:
                pass
            time.sleep(1.5)
            continue

        # direct success (no verification needed)
        if 200 <= r.status_code < 300 and _has_session_cookie(s):
            acc_id = _save_account(email, password, s)
            logf("auth", f"حساب المحرك جاهز ({getattr(box,'provider','direct')}): {email}")
            try:
                if box:
                    box.close()
            except Exception:
                pass
            return s, acc_id

        # some providers need email verification / magic link
        if 200 <= r.status_code < 300 and box is not None:
            logf("auth", "بانتظار رسالة التحقق من البريد…")
            payload = box.poll(timeout=90, interval=4.0)
            link = str(payload.get("link") or "")
            otp = str(payload.get("otp") or "")
            if link:
                _confirm_crevid_link(link)
                # try session again after callback
                if _session_alive(s):
                    acc_id = _save_account(email, password, s)
                    logf("auth", f"تم تفعيل الحساب عبر الرابط: {email}")
                    try: box.close()
                    except Exception: pass
                    return s, acc_id
                # try sign-in after verify
                try:
                    r2 = _req(s, "POST", CREVID_BASE + "/api/auth/sign-in/email", json_body={"email": email, "password": password}, attempts=2)
                    if 200 <= r2.status_code < 300 and _has_session_cookie(s):
                        acc_id = _save_account(email, password, s)
                        logf("auth", f"تم تفعيل الحساب: {email}")
                        try: box.close()
                        except Exception: pass
                        return s, acc_id
                except Exception:
                    pass
            if otp:
                for path in ("/api/auth/email-otp/verify-email", "/api/auth/verify-email", "/api/auth/sign-in/email-otp"):
                    try:
                        vr = _req(s, "POST", CREVID_BASE + path, json_body={"email": email, "otp": otp}, attempts=1)
                        if 200 <= vr.status_code < 300 and (_has_session_cookie(s) or _session_alive(s)):
                            acc_id = _save_account(email, password, s)
                            logf("auth", f"تم تفعيل الحساب بالرمز: {email}")
                            try: box.close()
                            except Exception: pass
                            return s, acc_id
                    except Exception:
                        continue

        # try sign-in if account exists
        if r.status_code in (400, 409, 422):
            try:
                r2 = _req(
                    s,
                    "POST",
                    CREVID_BASE + "/api/auth/sign-in/email",
                    json_body={"email": email, "password": password},
                    attempts=1,
                )
                if 200 <= r2.status_code < 300 and _has_session_cookie(s):
                    acc_id = _save_account(email, password, s)
                    logf("auth", f"دخول حساب المحرك: {email}")
                    try:
                        if box: box.close()
                    except Exception: pass
                    return s, acc_id
            except GenError as exc:
                last = str(exc)
        last = "signup http " + str(getattr(r, 'status_code', 'err'))
        try:
            if box:
                box.close()
        except Exception:
            pass
        time.sleep(1.0 + attempt)

    # final fallback: old direct method with random disposable-looking domains
    for domain in ("gmail.com", "outlook.com", "hotmail.com", "proton.me", "yahoo.com"):
        email = _rand("abcdefghijklmnopqrstuvwxyz0123456789", 12) + "@" + domain
        password = _rand(string.ascii_letters + string.digits, 14) + "!Zk9"
        s = _auth_session()
        try:
            r = _req(s, "POST", CREVID_BASE + "/api/auth/sign-up/email", json_body={"email": email, "password": password, "name": email.split("@")[0]}, attempts=2)
            if 200 <= r.status_code < 300 and _has_session_cookie(s):
                acc_id = _save_account(email, password, s)
                logf("auth", f"حساب المحرك جاهز (direct): {email}")
                return s, acc_id
            if r.status_code in (400, 409, 422):
                r2 = _req(s, "POST", CREVID_BASE + "/api/auth/sign-in/email", json_body={"email": email, "password": password}, attempts=1)
                if 200 <= r2.status_code < 300 and _has_session_cookie(s):
                    acc_id = _save_account(email, password, s)
                    return s, acc_id
        except Exception as exc:
            last = str(exc)
            continue
    raise GenError("engine account unavailable: " + (last or "unknown"))


def engine_session(logf, exclude: tuple = ()) -> tuple:
    """(session, account_id): يعيد استخدام حساب محفوظ وصالح، وإلا ينشئ واحدًا."""
    for row in _stored_accounts():
        acc_id = int(row["id"])
        if acc_id in exclude:
            continue
        s = _auth_session()
        _load_cookies(s, str(row["cookies"] or ""))
        if not _has_session_cookie(s):
            _mark_account(acc_id, "empty")
            continue
        if _session_alive(s):
            x("UPDATE engine_accounts SET last_ok=? WHERE id=?", (utcnow(), acc_id))
            return s, acc_id
        _mark_account(acc_id, "dead")
    return create_engine_account(logf, exclude)


# ═══════════════════════ صحة المحرك ومخزون الحسابات ═══════════════════════
# الهدف: خدمة توليد لا تتوقف. نخزّن حسابات جاهزة، نراقب المحرك،
# ونفرّق بين «طلب المستخدم فشل» و«المحرك نفسه واقع» حتى يتصرّف البوت صح.

_ENGINE_LOCK = threading.Lock()
_ENGINE_STATE: dict = {
    "last_ok": 0.0,
    "last_error": "",
    "last_error_ts": 0.0,
    "down": False,
    "down_since": 0.0,
    "last_warm": 0.0,
    "last_warm_created": 0,
}


def engine_note_ok() -> None:
    with _ENGINE_LOCK:
        was_down = _ENGINE_STATE["down"]
        _ENGINE_STATE["last_ok"] = time.time()
        _ENGINE_STATE["down"] = False
        _ENGINE_STATE["down_since"] = 0.0
        _ENGINE_STATE["last_error"] = ""
    if was_down:
        log.info("engine recovered")
        try:
            send(ADMIN_ID, "✅ <b>المحرك رجع يعمل</b>\nالتوليد شغّال طبيعي الآن.")
        except Exception:
            pass


def engine_note_error(msg: str, fatal: bool = False) -> None:
    msg = redact(str(msg))[:300]
    with _ENGINE_LOCK:
        first = not _ENGINE_STATE["down"]
        _ENGINE_STATE["last_error"] = msg
        _ENGINE_STATE["last_error_ts"] = time.time()
        if fatal:
            _ENGINE_STATE["down"] = True
            if first or not _ENGINE_STATE["down_since"]:
                _ENGINE_STATE["down_since"] = time.time()
    log.warning("engine error: %s", msg)
    if fatal and first:
        try:
            send(
                ADMIN_ID,
                "⚠️ <b>خدمة التوليد توقفت مؤقتًا</b>\n"
                f"<code>{esc(msg)}</code>\n\n"
                "البوت يحاول يصلّح نفسه تلقائيًا، وأي مستخدم تنخصم نقاطه تُرجع له.",
            )
        except Exception:
            pass


def engine_health(deep: bool = False) -> tuple[bool, str]:
    """(سليم؟, السبب) — فحص شبكي حقيقي للمحرك وليس مجرد ذاكرة."""
    s = _auth_session()
    try:
        r = _req(s, "GET", CREVID_BASE + "/api/auth/get-session", attempts=2)
        if r.status_code >= 500:
            return (False, f"المحرك يردّ {r.status_code}")
        if r.status_code == 200:
            # 200 يعني المحرك حيّ — حتى لو رجّع null (يعني «ما في جلسة» وهذا طبيعي)
            if deep:
                return _deep_engine_probe()
            return (True, "سليم")
        if r.status_code in (401, 403):
            # نقطة الجلسة ترفض بدون كوكي — المحرك نفسه شغّال
            if deep:
                return _deep_engine_probe()
            return (True, "سليم")
        return (False, f"رد غير متوقع {r.status_code}")
    except GenError as exc:
        return (False, f"تعذّر الوصول للمحرك: {str(exc)[:120]}")
    except Exception as exc:
        return (False, f"تعذّر الوصول للمحرك: {type(exc).__name__}")


def _deep_engine_probe() -> tuple[bool, str]:
    """تسجيل حساب تجريبي للتأكد أن مسار الحسابات يعمل من هذا السيرفر."""
    try:
        s = _auth_session()
        email = _rand("abcdefghijklmnopqrstuvwxyz0123456789", 10) + "@" + random.choice(AUTH_DOMAINS)
        password = _rand(string.ascii_letters + string.digits, 14) + "!Zk9"
        r = _req(
            s,
            "POST",
            CREVID_BASE + "/api/auth/sign-up/email",
            json_body={"email": email, "password": password, "name": email.split("@")[0]},
            attempts=2,
        )
        if 200 <= r.status_code < 300 and _has_session_cookie(s):
            _save_account(email, password, s)
            return (True, "سليم")
        return (False, f"تسجيل الحساب مرفوض ({r.status_code})")
    except GenError as exc:
        return (False, f"تسجيل الحساب فشل: {str(exc)[:120]}")
    except Exception as exc:
        return (False, f"تسجيل الحساب فشل: {type(exc).__name__}")


def engine_pool_counts() -> dict:
    _accounts_table()
    rows = q("SELECT status, COUNT(*) AS c FROM engine_accounts GROUP BY status")
    out = {str(r["status"]): int(r["c"]) for r in rows}
    out["total"] = sum(out.values())
    return out


def _noop_logf(step: str, message: str) -> None:
    log.info("warm[%s] %s", step, redact(message))


def warm_account_pool(logf=None, target: Optional[int] = None, force: bool = False) -> tuple[int, int]:
    """يتأكد أن عندنا حسابات صالحة جاهزة قبل ما يطلبها مستخدم.

    يرجّع (عدد الصالح, عدد المُنشأ الآن).
    """
    logf = logf or _noop_logf
    target = max(1, int(target or ENGINE_POOL_TARGET))
    with _ENGINE_LOCK:
        if not force and time.time() - _ENGINE_STATE["last_warm"] < 60:
            return (0, 0)
        _ENGINE_STATE["last_warm"] = time.time()
    alive = 0
    _accounts_table()
    for row in q(
        "SELECT * FROM engine_accounts WHERE status='ok' ORDER BY COALESCE(last_ok,'') DESC LIMIT ?",
        (MAX_STORED_ACCOUNTS,),
    ):
        acc_id = int(row["id"])
        s = _auth_session()
        _load_cookies(s, str(row["cookies"] or ""))
        if not _has_session_cookie(s):
            _mark_account(acc_id, "empty")
            continue
        if _session_alive(s):
            alive += 1
            x("UPDATE engine_accounts SET last_ok=? WHERE id=?", (utcnow(), acc_id))
        else:
            _mark_account(acc_id, "dead")
    created = 0
    while alive < target:
        try:
            create_engine_account(logf)
            created += 1
            alive += 1
        except GenError as exc:
            engine_note_error(f"تجهيز حساب جاهز فشل: {str(exc)[:150]}", fatal=True)
            break
        except Exception as exc:
            engine_note_error(f"تجهيز حساب جاهز فشل: {type(exc).__name__}", fatal=True)
            break
    with _ENGINE_LOCK:
        _ENGINE_STATE["last_warm_created"] = created
    if created:
        log.info("engine pool: %s حساب جاهز أُنشئ (الصالح الآن %s)", created, alive)
    return (alive, created)


_AUDIO_MAGIC = (
    (b"ID3", "mp3", ".mp3"),
    (b"OggS", "ogg", ".ogg"),
    (b"fLaC", "flac", ".flac"),
    (b"RIFF", "wav", ".wav"),
)


def audio_kind(path: str) -> tuple:
    """(kind, ext) من أول بايتات الملف — mp3 / m4a / wav / ogg / flac / html / unknown."""
    try:
        with open(path, "rb") as fh:
            head = fh.read(64)
    except OSError:
        return ("unknown", "")
    if not head:
        return ("unknown", "")
    low = head.lstrip().lower()
    if low[:1] == b"<" or low.startswith(b"{") or low.startswith(b"["):
        return ("html", "")
    for magic, kind, ext in _AUDIO_MAGIC:
        if head.startswith(magic):
            return (kind, ext)
    if head[:2] in (b"\xff\xfb", b"\xff\xf3", b"\xff\xf2", b"\xff\xfa", b"\xff\xe3") or (
        head[:1] == b"\xff" and (head[1:2] and (head[1] & 0xE0) == 0xE0)
    ):
        return ("mp3", ".mp3")
    if len(head) >= 12 and head[4:8] == b"ftyp":
        brand = head[8:12]
        if brand in (b"M4A ", b"M4B ", b"M4P ", b"mp42", b"mp41", b"isom", b"iso5"):
            return ("m4a", ".m4a")
        return ("mp4", ".m4a")
    return ("unknown", "")


def looks_like_error_body(path: str) -> bool:
    """صفحة خطأ / JSON بدل الملف الحقيقي (نصوص فقط — الصور والصوت تمر)."""
    try:
        with open(path, "rb") as fh:
            head = fh.read(256).lstrip().lower()
    except OSError:
        return False
    if not head:
        return True
    return head[:1] in (b"<", b"{", b"[") or b"<html" in head[:256]


def convert_to_mp3(path: str) -> Optional[str]:
    """يحوّل أي صيغة إلى mp3 عبر ffmpeg إن كان متوفرًا على الجهاز (اختياري تمامًا)."""
    ffmpeg = shutil.which("ffmpeg")
    if not ffmpeg:
        return None
    target = str(Path(path).with_suffix(".conv.mp3"))
    try:
        import subprocess

        done = subprocess.run(
            [ffmpeg, "-y", "-loglevel", "error", "-i", path, "-vn", "-acodec", "libmp3lame",
             "-b:a", "192k", target],
            timeout=180,
            stdout=subprocess.DEVNULL,
            stderr=subprocess.DEVNULL,
            check=False,
        )
        if done.returncode == 0 and os.path.getsize(target) > 4096 and audio_kind(target)[0] == "mp3":
            return target
    except Exception:
        pass
    try:
        if os.path.exists(target):
            os.remove(target)
    except OSError:
        pass
    return None


def download_file(
    s: requests.Session,
    url: str,
    path: str,
    headers: Optional[dict] = None,
    accept_error_page: bool = False,
) -> bool:
    if not url:
        return False
    try:
        with s.get(url, headers=headers or None, stream=True, timeout=(15, 180)) as r:
            if r.status_code != 200:
                return False
            ctype = (r.headers.get("Content-Type") or "").lower()
            if not accept_error_page and ctype.startswith("text/html") and not url.lower().endswith((".jpg", ".jpeg", ".png", ".webp")):
                return False
            tmp = path + ".part"
            with open(tmp, "wb") as fh:
                for chunk in r.iter_content(65536):
                    if chunk:
                        fh.write(chunk)
            if os.path.getsize(tmp) < 1024:
                os.remove(tmp)
                return False
            if not accept_error_page and looks_like_error_body(tmp):
                log.warning("download rejected (not a real file): %s", ctype or "-")
                os.remove(tmp)
                return False
            os.replace(tmp, path)
            return True
    except Exception:
        return False


def sanitize_name(name: str) -> str:
    name = re.sub(r'[\\/*?:"<>|]', "", name or "")
    name = re.sub(r"\s+", "-", name.strip())
    name = re.sub(r"-{2,}", "-", name)
    name = name.strip("-.")
    return (name or "track")[:60]


def collect_values(obj: dict, *keys: str) -> list:
    """يجمع كل القيم النصية غير الفارغة من عدة أسماء محتملة (بدون إسقاط أي منها)."""
    out: list = []
    for key in keys:
        value = obj.get(key)
        if isinstance(value, str) and value.strip():
            out.append(value.strip())
        elif isinstance(value, (int, float)) and value:
            out.append(str(value))
    return out


def pick_value(obj: dict, *keys: str) -> str:
    """يقرأ أول قيمة نصية غير فارغة من عدة أسماء محتملة."""
    values = collect_values(obj, *keys)
    return values[0] if values else ""


MEDIA_BASES = (
    "https://crevid.ai/",
    "https://www.crevid.ai/",
    "https://musicfile.kie.ai/",
    "https://tempfile.aiquickdraw.com/",
    "https://cdn.kie.ai/",
)
# المضيف الذي يقدّم ملفات الأغاني فعليًا: <base>/r/<اسم الملف>
AUDIO_FILE_BASE = "https://tempfile.aiquickdraw.com/r/"
IMAGE_FILE_BASE = "https://musicfile.kie.ai/"
STREAM_BASE = "https://audiostream.kie.ai/stream/"


def media_candidates(values: list) -> list:
    """يرتّب الروابط: المطلقة أولًا، ثم يحوّل النسبية إلى روابط كاملة بعدة مضيفات.

    المحرك صار يرجّع أحيانًا مسارًا نسبيًا مثل  <bucket>/<uuid>.mp3
    بينما الملف الحقيقي على  https://tempfile.aiquickdraw.com/r/<uuid>.mp3
    فنبني كل الاحتمالات ونترك المحاولة تختار الصالح.
    """
    absolute: list = []
    relative: list = []
    for value in values:
        if not value or not isinstance(value, str):
            continue
        value = value.strip()
        if not value:
            continue
        if value.startswith("//"):
            absolute.append("https:" + value)
        elif value.startswith("http"):
            absolute.append(value)
        else:
            clean = value.lstrip("/")
            name = clean.rsplit("/", 1)[-1]
            for base in (AUDIO_FILE_BASE + name, IMAGE_FILE_BASE + name,
                         STREAM_BASE + name, IMAGE_FILE_BASE + clean):
                relative.append(base)
            for base in MEDIA_BASES:
                relative.append(base + clean)
    out = absolute + relative
    seen: set = set()
    unique: list = []
    for url in out:
        if "://" not in url or url in seen:
            continue
        seen.add(url)
        unique.append(url)
    return unique


def try_download(s: requests.Session, urls: list, path: str) -> bool:
    """يجرّب كل الروابط المحتملة مع/بدون Referer، وبدورتين لتفادي 4xx العابرة."""
    for attempt in range(3):
        for url in urls:
            if not url.startswith("http") or "://" not in url:
                continue
            for headers in (
                {},
                {"Referer": "https://crevid.ai/", "Origin": "https://crevid.ai"},
                {"Accept": "audio/mpeg,audio/*,*/*;q=0.8", "Referer": "https://kie.ai/"},
                {"Accept": "image/avif,image/webp,image/jpeg,*/*;q=0.8", "Referer": "https://kie.ai/"},
            ):
                if download_file(s, url, path, headers):
                    return True
        time.sleep(1.2 + attempt)
    return False


def _generate_once(prompt: str, tag: str, logf, exclude: tuple = ()) -> tuple:
    """دورة توليد واحدة بحساب صالح — يرجّع (tracks, acc_id). يرفع AuthLost إذا سقطت الجلسة."""
    logf("auth", "تجهيز حساب المحرك…")
    s, acc_id = engine_session(logf, exclude)
    logf("gen", "إرسال الطلب إلى المحرك…")
    r = _req(
        s,
        "POST",
        "https://crevid.ai/api/p1_generate/suno",
        json_body={
            "model": "V4",
            "prompt": prompt,
            "instrumental": False,
            "customMode": False,
            "title": "",
            "style": "",
        },
    )
    if r.status_code == 402 or "insufficient credits" in (r.text or "").lower():
        _mark_account(acc_id, "spent")
        raise AuthLost("account out of credits")
    if r.status_code == 401:
        _mark_account(acc_id, "expired")
        raise AuthLost("generate unauthorized")
    try:
        resp = r.json() or {}
    except ValueError:
        raise GenError("non-json response")
    task_id = str(resp.get("taskId") or "")
    if not task_id:
        raise GenError("taskId missing")
    creation_id = resp.get("id")
    logf("gen", "taskId=" + task_id)

    logf("poll", "المحرك يعمل على الأغنية…")
    deadline = time.time() + POLL_TIMEOUT
    finished = False
    while time.time() < deadline:
        try:
            pr = _req(
                s,
                "GET",
                "https://crevid.ai/api/p1_callbacks/suno?taskId=" + task_id,
                attempts=2,
            )
            if pr.status_code == 401:
                _mark_account(acc_id, "expired")
                raise AuthLost("poll unauthorized")
            state = pr.json() or {}
        except AuthLost:
            raise
        except Exception:
            time.sleep(POLL_STEP)
            continue
        if state.get("success") is True:
            finished = True
            break
        if state.get("success") is False and state.get("processing") is False:
            raise GenError("task failed")
        time.sleep(POLL_STEP)
    if not finished:
        raise GenError("timeout")

    logf("fetch", "جلب النتيجة…")
    if not creation_id:
        raise GenError("creation id missing")
    r = _req(s, "GET", f"https://crevid.ai/api/creation?id={creation_id}")
    if r.status_code == 401:
        _mark_account(_generate_once.last_account, "expired")
        raise AuthLost("creation unauthorized")
    if r.status_code != 200:
        raise GenError("creation fetch failed")
    data = r.json() or {}
    creation = data.get("creation")
    if not isinstance(creation, dict):
        raise GenError("creation missing")
    meta = creation.get("metadata")
    if isinstance(meta, str):
        try:
            meta = json.loads(meta)
        except ValueError:
            meta = None
    if not isinstance(meta, dict):
        raise GenError("metadata missing")
    tracks = meta.get("sunoData") or meta.get("suno_data") or meta.get("data")
    if not isinstance(tracks, list) or not tracks:
        raise GenError("no sunoData")

    out_dir = Path(tempfile.mkdtemp(prefix=f"se_{tag}_"))
    saved: list = []
    fail_notes: list = []
    limit = max(1, min(4, setting_int("tracks_limit", 2)))
    tracks = tracks[:limit]
    total = len(tracks)
    for i, tr in enumerate(tracks):
        if not isinstance(tr, dict):
            continue
        title = pick_value(tr, "title", "name") or f"Track-{i + 1}"
        base = sanitize_name(title)
        audio_urls = media_candidates(
            collect_values(
                tr,
                "audioUrl",
                "audio_url",
                "sourceAudioUrl",
                "source_audio_url",
                "streamAudioUrl",
                "stream_audio_url",
                "audio",
            )
        )
        cover_urls = media_candidates(
            collect_values(
                tr,
                "imageUrl",
                "image_url",
                "sourceImageUrl",
                "source_image_url",
                "coverUrl",
                "cover_url",
                "imageLargeUrl",
                "image_large_url",
            )
        )
        if not audio_urls:
            logf("save", f"[{i + 1}/{total}] لا يوجد رابط صوت")
            fail_notes.append("no url")
            continue
        raw = out_dir / f"{i + 1:02d}_{base}.bin"
        logf("save", f"[{i + 1}/{total}] تحميل {title}")
        if not try_download(s, audio_urls, str(raw)):
            logf("save", f"[{i + 1}/{total}] فشل تنزيل الصوت")
            fail_notes.append("download failed")
            continue
        kind, ext = audio_kind(str(raw))
        if kind not in ("mp3", "m4a"):
            converted = convert_to_mp3(str(raw))
            if converted:
                try:
                    os.replace(converted, str(raw))
                except OSError:
                    pass
                kind, ext = audio_kind(str(raw))
        if not ext:
            kind, ext = ("unknown", ".bin")
            log.warning("audio kind unknown for %s", sanitize_name(title)[:20])
        audio_path = out_dir / f"{i + 1:02d}_{base}{ext}"
        try:
            os.replace(str(raw), str(audio_path))
        except OSError:
            audio_path = raw
        logf("save", f"[{i + 1}/{total}] جاهز ({kind})")
        duration = tr.get("duration") or 0
        try:
            duration = int(float(duration))
        except (TypeError, ValueError):
            duration = 0
        cover = ""
        if cover_urls:
            jpg = out_dir / f"{i + 1:02d}_{base}.jpg"
            if try_download(s, cover_urls, str(jpg)):
                cover = str(jpg)
        saved.append(
            {"title": title, "audio": str(audio_path), "cover": cover, "duration": duration, "kind": kind}
        )
    if not saved:
        raise GenError("no audio saved" + (": " + ", ".join(fail_notes[:2]) if fail_notes else ""))
    engine_note_ok()
    logf("done", f"تم {len(saved)} مقطع")
    return saved, acc_id


def generate_song(prompt: str, tag: str, logf) -> list:
    """توليد بإصلاح ذاتي: حساب جديد عند سقوط الجلسة، ومحاولات متعددة عند تعثّر المحرك."""
    last: Optional[Exception] = None
    skip: list = []
    for attempt in range(1, ENGINE_RETRIES + 1):
        acc = 0
        try:
            tracks, acc = _generate_once(prompt, tag, logf, tuple(skip))
            engine_note_ok()
            return tracks
        except AuthLost as exc:
            last = exc
            if acc and acc not in skip:
                skip.append(acc)
            log.warning("engine session lost (try %s): %s", attempt, exc)
            logf("auth", "تبديل حساب المحرك…")
            time.sleep(1.0 * attempt)
        except GenError as exc:
            last = exc
            msg = str(exc)
            log.warning("engine try %s failed: %s", attempt, msg[:160])
            if "account unavailable" in msg.lower() or "sign-up" in msg.lower():
                engine_note_error(msg, fatal=True)
                logf("auth", "تجهيز حساب بديل…")
                try:
                    warm_account_pool(logf, force=True, target=1)
                except Exception:
                    pass
            elif "request failed" in msg.lower() or "http 5" in msg.lower() or "429" in msg:
                engine_note_error(msg, fatal=False)
            if attempt < ENGINE_RETRIES:
                logf("retry", f"المحرك تعثّر ({attempt}/{ENGINE_RETRIES}) — إعادة محاولة…")
                time.sleep(min(2.0 * attempt, 12.0))
    reason = str(last) if last else "generation failed"
    with _ENGINE_LOCK:
        down = _ENGINE_STATE["down"]
    if down or "account unavailable" in reason.lower() or "request failed" in reason.lower():
        raise EngineDown(reason)
    raise GenError(reason)


# ═════════════════════════════ القنوات والاشتراك ═════════════════════════════

_SUB_CACHE: dict[int, tuple] = {}


def channels() -> list:
    return q("SELECT * FROM channels ORDER BY id")


def missing_channels(uid: int, force: bool = False) -> list:
    chans = channels()
    if is_admin(uid):
        return []
    if not chans:
        mark_joined(uid)
        return []
    now = time.time()
    if not force:
        hit = _SUB_CACHE.get(uid)
        if hit and hit[0] > now:
            return list(hit[1])
    missing = []
    for ch in chans:
        try:
            m = api().call("getChatMember", {"chat_id": ch["chat_id"], "user_id": uid})
            status = (m or {}).get("status", "")
            if status not in ("creator", "administrator", "member") and not (m or {}).get("is_member"):
                missing.append(dict(ch))
        except ApiError:
            missing.append(dict(ch))
    ttl = SUB_CACHE_MISS if missing else SUB_CACHE_OK
    _SUB_CACHE[uid] = (now + ttl, missing)
    if len(_SUB_CACHE) > SUB_CACHE_MAX:
        # تنظيف سريع
        for k in list(_SUB_CACHE.keys())[: max(200, len(_SUB_CACHE) - SUB_CACHE_MAX + 200)]:
            _SUB_CACHE.pop(k, None)
    if not missing:
        mark_joined(uid)
    return missing


def mark_joined(uid: int) -> None:
    row = q1("SELECT joined_ok FROM users WHERE user_id=?", (uid,))
    if row and not row["joined_ok"]:
        x("UPDATE users SET joined_ok=1 WHERE user_id=?", (uid,))
    credit_invite(uid)


def credit_invite(invitee: int) -> None:
    row = q1("SELECT invited_by, invite_credited, banned FROM users WHERE user_id=?", (int(invitee),))
    if not row or not row["invited_by"] or row["invite_credited"] or row["banned"]:
        return
    if not invite_on():
        return
    inviter = int(row["invited_by"])
    if inviter == int(invitee):
        return
    inv_row = q1("SELECT banned FROM users WHERE user_id=?", (inviter,))
    if not inv_row or inv_row["banned"]:
        return
    inviter_pts = max(0, setting_int("invite_reward", 1))
    invitee_pts = max(0, setting_int("invitee_reward", 0))
    with DB_LOCK:
        con = db()
        cur = con.execute(
            "UPDATE users SET invite_credited=1 WHERE user_id=? AND invite_credited=0", (int(invitee),)
        )
        if cur.rowcount == 0:
            con.rollback()
            return
        con.execute("UPDATE users SET invited_count = invited_count + 1 WHERE user_id=?", (inviter,))
        con.commit()
    if inviter_pts:
        add_points(inviter, inviter_pts, "invite")
    if invitee_pts:
        add_points(invitee, invitee_pts, "invited")
    try:
        send(
            inviter,
            "🎉 <b>دعوة مؤكدة</b>\n\n"
            f"انضم شخص جديد عبر رابطك واشترك في القنوات.\n"
            f"💎 حصلت على <b>+{inviter_pts}</b> نقطة.\n"
            f"👥 إجمالي دعواتك: <b>{int(get_user(inviter)['invited_count'])}</b>",
            kb([[btn("🎁 رابط الدعوة", "m:invite"), btn("🔙 القائمة", "m:home")]]),
        )
    except Exception:
        pass


def sub_prompt(missing: list) -> tuple:
    lines = ["🔒 <b>اشتراك مطلوب</b>", "", "للمتابعة اشترك في القنوات التالية:", ""]
    rows = []
    for ch in missing:
        title = ch.get("title") or ch.get("chat_id")
        lines.append(f"• {esc(title)}")
        link = ch.get("invite_link") or ""
        if link:
            rows.append([urlbtn(f"📢 {title}"[:34], link)])
    rows.append([btn("✅ تحققت من الاشتراك", "sub:check")])
    return "\n".join(lines), kb(rows)


# ═════════════════════════════ النصوص والواجهة ═════════════════════════════


def main_menu(uid: int) -> tuple:
    row = get_user(uid)
    u = dict(row) if row else {}
    pts = "♾️" if is_admin(uid) else int(u.get('points') or 0)
    text = (
        "🎵 <b>Singer Essam</b>\n"
        "━━━━━━━━━━━━━━━\n"
        f"👤 {esc(u.get('first_name') or 'صديقي')}  |  🆔 <code>{uid}</code>\n"
        f"💎 نقاطك: <b>{pts}</b>\n"
        f"🎼 أغانيك: <b>{int(u.get('songs') or 0)}</b>  |  🔗 دعواتك: <b>{int(u.get('invited_count') or 0)}</b>\n"
        "━━━━━━━━━━━━━━━\n"
        f"🎧 إنشاء أغنية: <b>{setting_int('song_price', 5)}</b> نقطة  |  ✏️ تعديل: <b>{setting_int('edit_price', 2)}</b>\n"
        "اختر من الأزرار بالأسفل:"
    )
    rows = [
        [btn("🎵 إنشاء أغنية", "m:new"), btn("🎼 مكتبتي", "m:lib:0")],
        [btn("💎 شراء نقاط", "m:buy"), btn("💸 تحويل نقاط", "m:transfer")],
        [btn("🎁 دعوة الأصدقاء", "m:invite"), btn("📊 حسابي", "m:me")],
        [btn("ℹ️ المساعدة", "m:help"), urlbtn("📞 الدعم", SUPPORT_URL)],
    ]
    if is_admin(uid):
        rows[-1] = [urlbtn("📞 الدعم", SUPPORT_URL), btn("🛠 الإدارة", "adm:home")]
    return text, kb(rows)


HELP_TEXT = (
    "ℹ️ <b>كيف تستخدم البوت</b>\n"
    "━━━━━━━━━━━━━━━\n"
    "🎵 <b>إنشاء أغنية</b>\nأرسل وصف الأغنية (النوع/الإحساس/الصوت) وسيتم توليدها.\n\n"
    "🎼 <b>مكتبتي</b>\nكل أغانيك محفوظة هنا، وتقدر تعيد إرسالها.\n\n"
    "✏️ <b>تعديل الوصف</b>\nمن داخل الأغنية تختار تعديل الوصف لتوليد نسخة جديدة.\n\n"
    "💎 <b>شراء النقاط</b>\nبالنجوم ⭐ مباشرة أو بالتواصل مع الدعم.\n\n"
    "🎁 <b>دعوة الأصدقاء</b>\nكل دعوة مؤكدة بعد الاشتراك بالقنوات تمنحك نقاط.\n"
    "━━━━━━━━━━━━━━━\n"
    f"💬 الدعم: @{SUPPORT_USER}"
)


def invite_text(uid: int) -> tuple:
    row = get_user(uid)
    u = dict(row) if row else {}
    if not invite_on():
        return (
            "🎁 <b>روابط الدعوة</b>\n\n"
            "⏸ روابط الدعوة موقوفة حاليًا من الإدارة.\n"
            "تقدر تشحن نقاطك من زر شراء نقاط.",
            kb([[btn("💎 شراء نقاط", "m:buy"), btn("🔙 رجوع", "m:home")]]),
        )
    link = f"https://t.me/{BOT_USERNAME}?start=inv_{uid}" if BOT_USERNAME else "—"
    r1 = setting_int("invite_reward", 1)
    r2 = setting_int("invitee_reward", 0)
    text = (
        "🎁 <b>دعوة الأصدقاء</b>\n"
        "━━━━━━━━━━━━━━━\n"
        f"رابطك:\n<code>{esc(link)}</code>\n"
        "━━━━━━━━━━━━━━━\n"
        f"💎 أنت تحصل: <b>+{r1}</b> نقطة\n"
        f"🎁 صديقك يحصل: <b>+{r2}</b> نقطة\n"
        f"👥 دعواتك المؤكدة: <b>{int(u.get('invited_count') or 0)}</b>\n"
        "━━━━━━━━━━━━━━━\n"
        "✅ تُحتسب الدعوة بعد دخول صديقك واشتراكه بالقنوات."
    )
    return text, kb(
        [
            [urlbtn("📤 مشاركة الرابط", f"https://t.me/share/url?url={link}"), btn("🔙 رجوع", "m:home")],
        ]
    )


def buy_text(uid: int) -> tuple:
    rows = []
    pkgs = q("SELECT * FROM packages WHERE active=1 ORDER BY points ASC")
    lines = [
        "💎 <b>شراء نقاط</b>",
        "━━━━━━━━━━━━━━━",
        "اختر باقة للدفع بنجوم تيليجرام ⭐",
        "",
    ]
    for p in pkgs:
        lines.append(f"• <b>{int(p['points'])}</b> نقطة = <b>{int(p['stars'])}</b> ⭐")
        rows.append([btn(f"{int(p['points'])} نقطة — {int(p['stars'])} ⭐", f"buy:{int(p['id'])}")])
    if not pkgs:
        lines.append("⚠️ لا توجد باقات نجوم متاحة حاليًا.")
        lines.append("تواصل مع الدعم للشحن اليدوي.")
    pts = "♾️" if is_admin(uid) else points_of(uid)
    lines += ["", "━━━━━━━━━━━━━━━", f"💎 نقاطك الحالية: <b>{pts}</b>"]
    rows.append([urlbtn("📞 تواصل مع الأدمن", SUPPORT_URL), btn("🔙 رجوع", "m:home")])
    return "\n".join(lines), kb(rows)


def maintenance_text() -> str:
    return (
        "🛠 <b>وضع الصيانة</b>\n\n"
        "البوت تحت صيانة مؤقتة الآن.\n"
        "رجاءً ارجع بعد قليل — شكرًا لصبرك 🙏"
    )


def progress_text(stage: str, pct: int) -> str:
    filled = max(0, min(10, pct // 10))
    bar = "▰" * filled + "▱" * (10 - filled)
    return f"⏳ <b>جاري إنشاء الأغنية</b>\n\n{stage}\n<code>{bar}</code> {pct}%"


# ═════════════════════════════ التوليد في الخلفية ═════════════════════════════

STAGE_MAP = {
    "auth": ("تجهيز الحساب…", 15),
    "retry": ("إعادة المحاولة…", 45),
    "gen": ("إرسال الطلب للمحرك…", 40),
    "poll": ("المحرك يعمل على الأغنية…", 60),
    "fetch": ("جلب النتيجة…", 85),
    "save": ("تحميل المقاطع…", 92),
}


def job_progress_sender(uid: int, message_id: int):
    state = {"last": 0.0, "text": ""}

    def logf(step: str, message: str) -> None:
        log.info("gen[%s] %s: %s", uid, step, redact(message))
        stage, pct = STAGE_MAP.get(step, ("", 50))
        if not stage:
            return
        now = time.time()
        if now - state["last"] < 3.5 and pct < 92:
            return
        state["last"] = now
        text = progress_text(stage, pct)
        if text != state["text"]:
            state["text"] = text
            edit(uid, message_id, text)

    return logf


MAX_UPLOAD = 49 * 1024 * 1024


def _upload_name(idx: int, title: str, ext: str) -> str:
    """اسم ASCII قصير للملف داخل الطلب — بعض السيرفرات تتخبط مع الأسماء العربية."""
    safe = re.sub(r"[^A-Za-z0-9._-]+", "-", title or "").strip("-")
    safe = (safe or "track")[:40]
    return f"{idx:02d}-{safe}{ext or '.mp3'}"


def _result_file_id(result: Any, field: str) -> str:
    """يستخرج file_id من رد تيليجرام (sendAudio / sendDocument / sendPhoto)."""
    try:
        if not isinstance(result, dict):
            return ""
        if field == "photo":
            photos = result.get("photo") or []
            if photos and isinstance(photos[-1], dict):
                return str(photos[-1].get("file_id") or "")
            return ""
        node = result.get(field)
        if isinstance(node, dict):
            return str(node.get("file_id") or "")
        return str(result.get("file_id") or "")
    except Exception:
        return ""


def deliver_audio_ex(uid: int, path: str, title: str, caption: str, duration: int, idx: int = 1) -> tuple:
    """(ok, err, info) — info فيه file_id من تيليجرام حتى نستغني عن الملف على السيرفر."""
    info: dict = {"file_id": "", "method": ""}
    if not os.path.exists(path):
        return (False, "file missing", info)
    size = 0
    try:
        size = os.path.getsize(path)
    except OSError:
        return (False, "stat failed", info)
    if size <= 2048:
        return (False, f"file too small ({size}b)", info)
    if size > MAX_UPLOAD:
        return (False, "file larger than 50MB", info)
    info["size"] = size

    kind, ext = audio_kind(path)
    ext = ext or os.path.splitext(path)[1] or ".mp3"
    upload = _upload_name(idx, title, ext)
    last = ""

    as_audio = kind in ("mp3", "m4a")

    def _call(client: Api, method: str, params: dict, field: str) -> tuple:
        try:
            res = client.call(method, params, files={field: (path, upload)}, timeout=300, retries=4)
            return (True, "", res)
        except ApiError as err:
            return (False, err.desc or f"code {err.code}", None)

    if as_audio:
        params = {
            "chat_id": uid,
            "caption": caption[:1000],
            "parse_mode": "HTML",
            "performer": APP_NAME[:64],
            "title": (title or "track")[:64],
        }
        if duration > 0:
            params["duration"] = duration
        ok, err, res = _call(api(), "sendAudio", params, "audio")
        if ok:
            info.update({"file_id": _result_file_id(res, "audio"), "method": "sendAudio"})
            return (True, "", info)
        last = err
        log.warning("sendAudio failed (%s): %s", kind, err)
        if err and ("retry" in err.lower() or "connect" in err.lower() or "timeout" in err.lower()):
            ok, err, res = _call(Api(BOT_TOKEN), "sendAudio", params, "audio")
            if ok:
                info.update({"file_id": _result_file_id(res, "audio"), "method": "sendAudio"})
                return (True, "", info)
            last = err or last

    # مستند عادي دائمًا يشتغل — الحجم والصيغة ما يفرقون
    doc_params = {"chat_id": uid, "caption": caption[:1000], "parse_mode": "HTML"}
    ok, err, res = _call(api(), "sendDocument", doc_params, "document")
    if ok:
        info.update({"file_id": _result_file_id(res, "document"), "method": "sendDocument"})
        return (True, "", info)
    last = err or last
    log.warning("sendDocument failed: %s", err)
    ok, err, res = _call(Api(BOT_TOKEN), "sendDocument", doc_params, "document")
    if ok:
        info.update({"file_id": _result_file_id(res, "document"), "method": "sendDocument"})
        return (True, "", info)
    return (False, err or last or "unknown", info)


def move_file(src: str, dest: Path) -> str:
    """نقل آمن بين أقراص مختلفة (os.replace يفشل إذا /tmp على قرص ثاني)."""
    try:
        os.replace(src, dest)
        return str(dest)
    except OSError:
        pass
    try:
        shutil.move(src, str(dest))
        return str(dest)
    except (OSError, shutil.Error) as exc:
        log.warning("move failed %s → %s: %s", os.path.basename(src), dest.name, exc)
        return src


def deliver_audio(uid: int, path: str, title: str, caption: str, duration: int, idx: int = 1) -> tuple:
    """(ok, err) — يجرّب sendAudio ثم sendDocument مع إعادة محاولة وجلسة جديدة."""
    ok, err, _info = deliver_audio_ex(uid, path, title, caption, duration, idx)
    return (ok, err)


def purge_file(path: str) -> bool:
    """حذف فوري من القرص — يرجع True إذا الملف ما بقى موجود."""
    if not path:
        return True
    try:
        if not os.path.exists(path):
            return True
        size = os.path.getsize(path)
        os.remove(path)
        log.info("purged from disk: %s (%.2f MB)", os.path.basename(path), size / 1048576.0)
        return not os.path.exists(path)
    except OSError as exc:
        log.warning("purge failed: %s (%s)", os.path.basename(path), exc)
        return False


def keep_files() -> bool:
    """هل نخلي الملفات على السيرفر؟ الافتراضي: لا — حذف فوري بعد الإرسال."""
    return setting_get("keep_files", "0").strip() in ("1", "true", "yes", "on")



def _delayed_retry(uid: int, prompt: str, message_id: int) -> None:
    """يعيد الطلب تلقائيًا بعد فترة — النقاط محفوظة والطلب ما يضيع."""
    for _ in range(int(JOB_RETRY_DELAY)):
        if not RUN:
            break
        time.sleep(1)
    if not RUN:
        with STATE_LOCK:
            ACTIVE_JOBS.discard(uid)
        _JOB_ATTEMPTS.pop(uid, None)
        return
    with STATE_LOCK:
        if uid in ACTIVE_JOBS:
            _JOB_ATTEMPTS.pop(uid, None)
            return
        ACTIVE_JOBS.add(uid)
    try:
        run_generation_job(uid, prompt, 0, message_id)
    except Exception:
        log.exception("delayed retry failed for %s", uid)
        with STATE_LOCK:
            ACTIVE_JOBS.discard(uid)


def run_generation_job(uid: int, prompt: str, price: int, message_id: int) -> None:
    tag = f"{uid}_{int(time.time())}"
    logf = job_progress_sender(uid, message_id)
    saved_files: list = []
    retry_scheduled = False
    try:
        with JOB_SEM:
            tracks = generate_song(prompt, tag, logf)
            saved_files = [t["audio"] for t in tracks] + [t["cover"] for t in tracks if t["cover"]]
            edit(uid, message_id, "📤 <b>جاري إرسال الأغنية…</b>")
            SONGS_DIR.mkdir(parents=True, exist_ok=True)
            delivered = 0
            errors: list = []
            for idx, tr in enumerate(tracks, 1):
                title = tr["title"]
                audio_path = str(tr["audio"])
                cover_path = str(tr.get("cover") or "")
                ext = os.path.splitext(audio_path)[1] or ".mp3"
                keep = keep_files()

                # ── الغلاف: يُرسل ثم يُحذف من القرص فورًا ──
                final_cover = ""
                cover_fid = ""
                if setting_int("keep_cover", 1) and cover_path and os.path.exists(cover_path):
                    send_cover = cover_path
                    if keep:
                        SONGS_DIR.mkdir(parents=True, exist_ok=True)
                        dest = SONGS_DIR / f"{tag}_{idx}_{sanitize_name(title)}.jpg"
                        send_cover = move_file(cover_path, dest)
                        final_cover = send_cover
                    try:
                        res = api().call(
                            "sendPhoto",
                            {
                                "chat_id": uid,
                                "photo": None,
                                "caption": f"🎨 <b>{esc(title)}</b>",
                                "parse_mode": "HTML",
                            },
                            files={"photo": (send_cover, _upload_name(idx, title, ".jpg"))},
                            timeout=180,
                            retries=2,
                        )
                        cover_fid = _result_file_id(res, "photo")
                    except ApiError as exc:
                        log.warning("cover send failed: %s", exc.desc)
                    if not keep:
                        purge_file(send_cover)

                # ── الصوت: يُرسل ثم يُحذف من القرص فورًا ──
                send_audio_path = audio_path
                if keep:
                    SONGS_DIR.mkdir(parents=True, exist_ok=True)
                    dest = SONGS_DIR / f"{tag}_{idx}_{sanitize_name(title)}{ext}"
                    send_audio_path = move_file(audio_path, dest)
                caption = f"🎵 <b>{esc(title)}</b>\n🎼 من {esc(APP_NAME)}"
                duration = int(tr.get("duration") or 0)
                ok, err, info = deliver_audio_ex(uid, send_audio_path, title, caption, duration, idx)
                if ok:
                    delivered += 1
                    fid = str(info.get("file_id") or "")
                    kept_path = send_audio_path if keep else ""
                    if not keep:
                        purge_file(send_audio_path)
                    x(
                        "INSERT INTO songs(user_id, title, prompt, audio_path, cover_path,"
                        " file_id, cover_file_id, status, created_at)"
                        " VALUES(?,?,?,?,?,?,?,'done',?)",
                        (uid, _trim_text(title, 80), _trim_text(prompt, PROMPT_STORE_MAX), kept_path, final_cover if keep else "", fid, cover_fid, utcnow()),
                    )
                else:
                    errors.append(err[:120])
                    log.warning("delivery failed for track %s: %s", idx, err)
                    purge_file(send_audio_path)
            if delivered:
                _JOB_ATTEMPTS.pop(uid, None)
                x("UPDATE users SET songs = songs + ? WHERE user_id=?", (delivered, uid))
                try:
                    rows = q("SELECT id FROM songs WHERE user_id=? ORDER BY id DESC LIMIT 1 OFFSET ?", (uid, SONGS_PER_USER))
                    if rows:
                        cutoff = int(rows[0]["id"])
                        x("DELETE FROM songs WHERE user_id=? AND id < ?", (uid, cutoff))
                except Exception:
                    pass
                extra = ""
                if delivered < len(tracks):
                    extra = f"\n⚠️ تعذّر إرسال <b>{len(tracks) - delivered}</b> مقطع من أصل {len(tracks)}."
                edit(
                    uid,
                    message_id,
                    f"✅ <b>جاهزة!</b>\n\nتم توليد <b>{delivered}</b> مقطع وإرسالها فوق.{extra}\n"
                    f"{'' if keep_files() else '🗑️ حُذفت الملفات من السيرفر فور الإرسال.'}\n"
                    f"💎 المتبقي: <b>{points_of(uid)}</b> نقطة",
                    kb([[btn("🎵 أغنية جديدة", "m:new"), btn("🎼 أغانيّ", "m:lib:0")]]),
                )
            else:
                add_points(uid, price, "refund")
                edit(
                    uid,
                    message_id,
                    "⚠️ تعذّر إرسال الملف. رجعت لك النقاط.\nجرّب مرة ثانية.",
                    kb([[btn("🔁 حاول مجددًا", "m:new")]]),
                )
                try:
                    send(
                        ADMIN_ID,
                        "⚠️ فشل إرسال الصوت للمستخدم "
                        f"<code>{uid}</code>\n<code>{esc(' | '.join(errors)[:300])}</code>",
                    )
                except Exception:
                    pass
    except EngineDown as exc:
        log.warning("engine down: %s", redact(str(exc)))
        tries = _JOB_ATTEMPTS.get(uid, 0)
        if tries < JOB_MAX_AUTO_RETRIES:
            _JOB_ATTEMPTS[uid] = tries + 1
            retry_scheduled = True
            edit(
                uid,
                message_id,
                "⏳ <b>المحرك مشغول شويّ</b>\n\n"
                f"حفظت طلبك وأعيد المحاولة تلقائيًا خلال {JOB_RETRY_DELAY} ثانية.\n"
                "ما راح تخسر نقاطك — لا تبدأ طلبًا جديدًا.",
                kb([[btn("🔙 القائمة", "m:home")]]),
            )
            threading.Thread(
                target=_delayed_retry, args=(uid, prompt, message_id), daemon=True
            ).start()
        else:
            _JOB_ATTEMPTS.pop(uid, None)
            add_points(uid, price, "refund")
            edit(
                uid,
                message_id,
                "⚠️ <b>خدمة التوليد تحت صيانة مؤقتة</b>\n\n"
                "رجعت لك النقاط كاملة.\nجرّب بعد ربع ساعة — الخدمة ترجع تلقائيًا.",
                kb([[btn("🔁 حاول مجددًا", "m:new")], [btn("🔙 القائمة", "m:home")]]),
            )
            try:
                send(
                    ADMIN_ID,
                    "⚠️ <b>المحرك ما رضي يشتغل بعد كل المحاولات</b>\n"
                    f"<code>{esc(str(exc)[:300])}</code>",
                )
            except Exception:
                pass
    except GenError as exc:
        log.warning("generation stopped: %s", redact(str(exc)))
        add_points(uid, price, "refund")
        edit(
            uid,
            message_id,
            "⚠️ <b>تعذّر إتمام التوليد</b>\n\nرجعت لك النقاط كاملة.\nجرّب وصفًا آخر بعد قليل.",
            kb([[btn("🔁 حاول مجددًا", "m:new")], [btn("🔙 القائمة", "m:home")]]),
        )
    except Exception as exc:
        log.exception("generation failed: %s", redact(str(exc)))
        add_points(uid, price, "refund")
        edit(
            uid,
            message_id,
            "⚠️ <b>تعذّر إتمام التوليد</b>\n\nرجعت لك النقاط كاملة.\nجرّب وصفًا آخر بعد قليل.",
            kb([[btn("🔁 حاول مجددًا", "m:new")], [btn("🔙 القائمة", "m:home")]]),
        )
        try:
            send(
                ADMIN_ID,
                f"⚠️ فشل توليد للمستخدم <code>{uid}</code>\n<code>{esc(str(exc)[:300])}</code>",
            )
        except Exception:
            pass
    finally:
        try:
            import glob as _glob

            for tmp_dir in _glob.glob(os.path.join(tempfile.gettempdir(), f"se_{tag}*")):
                if not os.path.isdir(tmp_dir):
                    continue
                for name in os.listdir(tmp_dir):
                    try:
                        os.remove(os.path.join(tmp_dir, name))
                    except OSError:
                        pass
                try:
                    os.rmdir(tmp_dir)
                except OSError:
                    pass
        except Exception:
            pass
        if not retry_scheduled:
            with STATE_LOCK:
                ACTIVE_JOBS.discard(uid)


def disk_free_mb(path: Optional[Path] = None) -> float:
    """المساحة الحرة بالميجابايت — لحماية سيرفرات صغيرة من الامتلاء."""
    try:
        return shutil.disk_usage(str(path or BASE_DIR)).free / 1048576.0
    except OSError:
        return 99999.0


def db_size_kb() -> int:
    total = 0
    for p in (DB_PATH, Path(str(DB_PATH) + "-wal"), Path(str(DB_PATH) + "-shm")):
        try:
            if p.exists():
                total += p.stat().st_size
        except OSError:
            pass
    return int(total / 1024)


def cleanup_temp_dirs(max_age: float = 1800.0) -> None:
    """يحذف مجلدات التوليد المؤقتة الباقية من انهيار سابق."""
    now = time.time()
    try:
        for entry in Path(tempfile.gettempdir()).glob("se_*"):
            if not entry.is_dir():
                continue
            try:
                if now - entry.stat().st_mtime < max_age:
                    continue
                for item in entry.iterdir():
                    try:
                        item.unlink()
                    except OSError:
                        pass
                entry.rmdir()
            except OSError:
                continue
    except OSError:
        return


def cleanup_songs_dir(max_age: float = 0.0) -> None:
    """يحذف أي صوت/غلاف باقٍ من انهيار أو من نسخة قديمة (الحذف الفوري هو الأصل)."""
    if keep_files():
        return
    now = time.time()
    try:
        if not SONGS_DIR.exists():
            return
        for entry in SONGS_DIR.iterdir():
            try:
                if entry.is_dir() or not entry.is_file():
                    continue
                if max_age > 0 and now - entry.stat().st_mtime < max_age:
                    continue
                entry.unlink()
                log.info("swept leftover: %s", entry.name)
            except OSError:
                continue
    except OSError:
        return


# ═══════════════════════ صيانة ذاتية تعمل 24/7 ═══════════════════════
# الهدف: الخدمة ما تتوقف. خيط مستقل يجهّز حسابات المحرك قبل ما يطلبها أحد،
# يفحص المحرك دوريًا، ينضّف الملفات، ويراقب المساحة — بدون أي تدخّل يدوي.

MAINT_INTERVAL = max(90, int(os.environ.get("MAINT_INTERVAL", "420")))
MAINT_DEEP_EVERY = max(1, int(os.environ.get("MAINT_DEEP_EVERY", "8")))
MIN_FREE_MB = max(50, int(os.environ.get("MIN_FREE_MB", "150")))

_MAINT = {"ticks": 0, "fails": 0, "last_run": 0.0, "last_space_note": 0.0, "started": False}


def engine_status_line() -> str:
    """سطر واحد يبيّن حالة خدمة التوليد — للإدارة."""
    with _ENGINE_LOCK:
        down = bool(_ENGINE_STATE["down"])
        err = str(_ENGINE_STATE["last_error"] or "")
        down_since = float(_ENGINE_STATE["down_since"] or 0)
    counts = engine_pool_counts()
    ready = int(counts.get("ok", 0))
    if down:
        mins = int(max(0, time.time() - down_since) // 60) if down_since else 0
        return f"🔴 متوقفة منذ {mins} د — حسابات جاهزة {ready}" + (f"\n<code>{esc(err[:120])}</code>" if err else "")
    return f"🟢 شغّالة — حسابات جاهزة {ready}"


def maintenance_pass() -> dict:
    """دورة صيانة واحدة: تجهيز حسابات + فحص محرك + تنظيف + مساحة."""
    _MAINT["ticks"] += 1
    _MAINT["last_run"] = time.time()
    tick = int(_MAINT["ticks"])
    out: dict = {"pool": None, "engine": None, "swept": False, "space": None}

    # 1) مخزون الحسابات — قبل ما يحتاجه مستخدم
    try:
        alive, created = warm_account_pool(target=ENGINE_POOL_TARGET)
        out["pool"] = (alive, created)
        if created:
            log.info("maintenance: أنشأ %s حساب جاهز (صالح %s)", created, alive)
    except Exception as exc:
        log.warning("maintenance pool: %s", redact(str(exc))[:160])

    # 2) فحص المحرك — عميق كل N دورات (تسجيل حساب فعلي)
    deep = (tick % MAINT_DEEP_EVERY == 0)
    try:
        ok, why = engine_health(deep=deep)
        out["engine"] = (ok, why)
        if ok:
            engine_note_ok()
        else:
            engine_note_error(f"فحص دوري: {why}", fatal=True)
            # نحاول نصلّح فورًا: حساب جديد لو المشكلة في الحسابات
            if "تسجيل" in why or "account" in why.lower():
                try:
                    warm_account_pool(force=True, target=1)
                except Exception:
                    pass
    except Exception as exc:
        log.warning("maintenance health: %s", redact(str(exc))[:160])

    # 3) تنظيف — ملفات ما انحذفت من انهيار سابق
    try:
        cleanup_temp_dirs(1800.0)
        cleanup_songs_dir(0.0)
        out["swept"] = True
    except Exception:
        pass

    # 4) قاعدة الحسابات المستنفدة
    try:
        _prune_engine_accounts()
    except Exception:
        pass

    # 4b) تنظيف كاش الذاكرة
    try:
        now = time.time()
        with _RATE_LOCK:
            stale = [k for k, v in _RATE.items() if not v or (now - max(v)) > RATE_LIMIT_WINDOW * 2]
            for k in stale[:500]:
                _RATE.pop(k, None)
            if len(_RATE) > RATE_CACHE_MAX:
                for k in list(_RATE.keys())[:len(_RATE)-RATE_CACHE_MAX]:
                    _RATE.pop(k, None)
        stale = [k for k, v in _SUB_CACHE.items() if not v or v[0] < now]
        for k in stale[:1000]:
            _SUB_CACHE.pop(k, None)
        with STATE_LOCK:
            stale = [k for k, v in STATE.items() if now - float((v or {}).get('ts', 0)) > 3600]
            for k in stale[:1000]:
                STATE.pop(k, None)
    except Exception:
        pass

    # 5) تنظيف قاعدة البيانات (يبقيها صغيرة جدًا)
    try:
        out["db"] = cleanup_db(light=(tick % DB_VACUUM_EVERY != 0))
    except Exception as exc:
        log.warning("maintenance db cleanup: %s", exc)

    # 6) المساحة — تحذير للأدمن مرة كل ساعة
    free = disk_free_mb()
    out["space"] = free
    if free < MIN_FREE_MB and time.time() - float(_MAINT["last_space_note"]) > 3600:
        _MAINT["last_space_note"] = time.time()
        try:
            send(
                ADMIN_ID,
                f"⚠️ <b>مساحة السيرفر قربت تمتلئ</b>\nمتبقي <b>{int(free)}</b> ميجا فقط.\n"
                "البوت ينظّف تلقائيًا، بس راجع السيرفر.",
            )
        except Exception:
            pass

    return out


def maintenance_loop() -> None:
    """خيط دائم: يشتغل من الإقلاع لين يتوقّف البوت، ولا يموت من أي خطأ."""
    log.info("maintenance loop started (كل %ss)", MAINT_INTERVAL)
    time.sleep(4)
    while RUN:
        try:
            maintenance_pass()
            _MAINT["fails"] = 0
        except Exception:
            _MAINT["fails"] += 1
            log.exception("maintenance pass failed (%s)", _MAINT["fails"])
        deadline = time.time() + MAINT_INTERVAL
        while RUN and time.time() < deadline:
            time.sleep(1.0)
    log.info("maintenance loop stopped")


def start_maintenance() -> None:
    """يبدأ خيط الصيانة مرة واحدة فقط."""
    if _MAINT["started"]:
        return
    _MAINT["started"] = True
    threading.Thread(target=maintenance_loop, name="maint", daemon=True).start()


def start_generation(uid: int, prompt: str, price: int) -> None:
    if disk_free_mb() < MIN_DISK_MB:
        send(
            uid,
            "⚠️ مساحة السيرفر ممتلئة مؤقتًا، ما أقدر أبدأ التوليد الآن.\nجرّب بعد قليل أو راسل الإدارة.",
            kb([[btn("📞 تواصل مع الأدمن", SUPPORT_URL)]]),
        )
        return
    with STATE_LOCK:
        if uid in ACTIVE_JOBS:
            send(uid, "⏳ عندك أغنية قيد الإنشاء. انتظرها تخلص أول.")
            return
        ACTIVE_JOBS.add(uid)
    if not spend_points(uid, price, "song"):
        with STATE_LOCK:
            ACTIVE_JOBS.discard(uid)
        send(
            uid,
            f"💎 نقاطك ما تكفي.\nتحتاج <b>{price}</b> نقطة وعندك <b>{points_of(uid)}</b>.",
            kb([[btn("💎 شراء نقاط", "m:buy")], [btn("🎁 رابط الدعوة", "m:invite")]]),
        )
        return
    msg = send(
        uid,
        progress_text("تجهيز الطلب…", 5),
        kb([[btn("✖️ إلغاء", "m:home")]]),
    )
    if not msg:
        add_points(uid, price, "refund")
        with STATE_LOCK:
            ACTIVE_JOBS.discard(uid)
        return
    threading.Thread(
        target=run_generation_job,
        args=(uid, prompt, price, msg["message_id"]),
        daemon=True,
    ).start()


# ═════════════════════════════ معالجة الرسائل ═════════════════════════════


def handle_message(msg: dict) -> None:
    chat = msg.get("chat") or {}
    user = msg.get("from") or {}
    if chat.get("type") != "private" or not user or user.get("is_bot"):
        return
    uid = int(user["id"])
    ensure_user(user)

    if msg.get("successful_payment"):
        handle_successful_payment(uid, msg["successful_payment"])
        return
    if is_banned(uid):
        return

    if maintenance_on() and not is_admin(uid):
        send(uid, maintenance_text())
        return

    if not rate_ok(uid):
        return

    text = (msg.get("text") or "").strip()
    if not text:
        send(uid, "أرسل نصًا أو استخدم الأزرار.", kb([[btn("🔙 القائمة", "m:home")]]))
        return

    st = get_state(uid)
    is_reply = bool(st and st.get("kind") == "user_reply_once")
    if not is_reply and not is_admin(uid) and force_sub_on():
        missing = missing_channels(uid)
        if missing:
            clear_state(uid)
            t, k = sub_prompt(missing)
            send(uid, t, k)
            return

    low = text.lower()
    if low.startswith("/"):
        if st:
            clear_state(uid)
    else:
        if st and route_state(uid, st, text):
            return
    if low.startswith("/start"):
        cmd_start(uid, text)
        return
    if low.startswith("/help"):
        send(uid, HELP_TEXT, kb([[btn("🔙 القائمة", "m:home")]]))
        return
    if low.startswith("/id"):
        send(uid, f"🆔 <code>{uid}</code>")
        return
    if low.startswith("/admin"):
        if is_admin(uid):
            show_admin_home(uid)
        return
    if low.startswith("/buy"):
        t, k = buy_text(uid)
        send(uid, t, k)
        return
    if low.startswith("/invite"):
        t, k = invite_text(uid)
        send(uid, t, k)
        return
    if low.startswith("/new"):
        ask_prompt(uid)
        return
    if low.startswith("/cancel"):
        clear_state(uid)
        t, k = main_menu(uid)
        send(uid, "✅ تم الإلغاء.\n\n" + t, k)
        return
    if low.startswith("/points"):
        send(uid, f"💎 نقاطك: <b>{points_of(uid)}</b>")
        return

    t, k = main_menu(uid)
    send(uid, "القائمة الرئيسية:\n\n" + t, k)


def cmd_start(uid: int, text: str) -> None:
    parts = text.split(maxsplit=1)
    payload = parts[1].strip() if len(parts) > 1 else ""
    if payload.startswith("inv_"):
        try:
            inviter = int(payload[4:])
        except ValueError:
            inviter = 0
        if inviter and inviter != uid and invite_on():
            row = get_user(uid)
            if row and not row["invited_by"]:
                inv = get_user(inviter)
                if inv and not inv["banned"]:
                    x("UPDATE users SET invited_by=? WHERE user_id=?", (inviter, uid))
    clear_state(uid)
    if not is_admin(uid) and force_sub_on():
        missing = missing_channels(uid, force=True)
        if missing:
            t, k = sub_prompt(missing)
            send(uid, t, k)
            return
    t, k = main_menu(uid)
    send(uid, "أهلًا بك 👋\n\n" + t, k)


def ask_prompt(uid: int) -> None:
    price = setting_int("song_price", 5)
    if points_of(uid) < price:
        send(
            uid,
            f"💎 تحتاج <b>{price}</b> نقطة لإنشاء أغنية، وعندك <b>{points_of(uid)}</b>.",
            kb([[btn("💎 شراء نقاط", "m:buy")], [btn("🎁 رابط الدعوة", "m:invite")]]),
        )
        return
    set_state(uid, "prompt")
    send(
        uid,
        "🎼 <b>إنشاء أغنية جديدة</b>\n"
        "━━━━━━━━━━━━━━━\n"
        "اكتب وصف الأغنية الآن (العربي/الإنجليزي):\n"
        "• النوع/المزاج\n"
        "• الصوت/الآلات\n"
        "• الموضوع\n\n"
        "مثال:\n"
        "<i>أغنية حماسية عربية، إيقاع قوي، طبول وسنث، صوت رجالي</i>\n"
        "━━━━━━━━━━━━━━━\n"
        f"💎 التكلفة: <b>{price}</b> نقطة",
        kb([[btn("✖️ إلغاء", "m:home")]]),
    )


def route_state(uid: int, st: dict, text: str) -> bool:
    """يعالج إدخال المستخدم حسب الحالة. يرجع False إذا لم تُستهلك الرسالة."""
    kind = st["kind"]
    data = st.get("data") or {}
    raw = text.strip()

    if kind in ("prompt", "edit_prompt"):
        if not (PROMPT_MIN <= len(raw) <= PROMPT_MAX):
            send(uid, f"الوصف لازم من {PROMPT_MIN} إلى {PROMPT_MAX} حرف. جرّب مرة ثانية.")
            return True
        if kind == "prompt":
            clear_state(uid)
            start_generation(uid, raw, setting_int("song_price", 5))
            return True
        song_id = int(data.get("song", 0))
        price = setting_int("edit_price", 2)
        if not q1("SELECT 1 FROM songs WHERE id=? AND user_id=?", (song_id, uid)):
            clear_state(uid)
            send(uid, "الأغنية غير موجودة.")
            return True
        if points_of(uid) < price:
            send(uid, f"💎 تعديل الوصف يحتاج <b>{price}</b> نقطة.", kb([[btn("💎 شراء نقاط", "m:buy")]]))
            return True
        clear_state(uid)
        start_generation(uid, raw, price)
        return True

    if not is_admin(uid) and kind.startswith("adm_"):
        clear_state(uid)
        return True

    if kind == "adm_find":
        clear_state(uid)
        show_user_lookup(uid, raw)
        return True

    if kind == "adm_points":
        target = int(data.get("uid", 0))
        mode = data.get("mode", "plus")
        amount = parse_int(raw, -1)
        if amount < 0 or amount > 1_000_000:
            send(uid, "أرسل رقمًا بين 0 و 1,000,000.")
            return True
        if mode != "set" and amount < 1:
            send(uid, "الرقم لازم أكبر من صفر.")
            return True
        clear_state(uid)
        if mode == "plus":
            add_points(target, amount, "admin_add", notify=True, note="شحن من الإدارة")
        elif mode == "minus":
            spend_points(target, amount, "admin_deduct", notify=True, note="خصم من الإدارة")
        else:
            set_points(target, amount, notify=True, note="تعديل رصيد من الإدارة")
        show_user_card(uid, target, notice="✅ تم التحديث")
        return True

    if kind == "adm_pkg_points":
        pts = parse_int(raw, -1)
        if pts < 1 or pts > 1_000_000:
            send(uid, "عدد النقاط لازم بين 1 و 1,000,000.")
            return True
        set_state(uid, "adm_pkg_stars", points=pts)
        send(
            uid,
            f"⭐ كم نجمة مقابل <b>{pts}</b> نقطة؟ (1 .. 1,000,000)",
            kb([[btn("✖️ إلغاء", "adm:pkg")]]),
        )
        return True

    if kind == "adm_pkg_stars":
        stars = parse_int(raw, -1)
        if stars < 1 or stars > 1_000_000:
            send(uid, "عدد النجوم لازم بين 1 و 1,000,000.")
            return True
        clear_state(uid)
        pts = int(data.get("points", 0))
        x(
            "INSERT INTO packages(points, stars, active, created_at) VALUES(?,?,1,?)",
            (pts, stars, utcnow()),
        )
        show_packages(uid, notice="✅ أُضيفت الباقة")
        return True

    if kind == "adm_channel":
        clear_state(uid)
        add_channel(uid, raw)
        return True

    if kind == "adm_broadcast":
        clear_state(uid)
        if len(raw) < 2:
            send(uid, "النص قصير.", kb([[btn("🔙 رجوع", "adm:home")]]))
            return True
        send(uid, "⏳ بدأ البث…")
        threading.Thread(target=do_broadcast, args=(uid, raw), daemon=True).start()
        return True

    if kind == "adm_msg_user":
        target = int(data.get("uid", 0))
        clear_state(uid)
        token = f"r{target:x}{int(time.time()):x}{_rand('abcdefghijklmnopqrstuvwxyz0123456789', 6)}"
        try:
            x(
                "INSERT OR REPLACE INTO reply_tokens(token,user_id,admin_id,used,created_at) VALUES(?,?,?,?,?)",
                (token, target, uid, 0, utcnow()),
            )
        except Exception:
            token = ""
        text_out = "📩 <b>رسالة من الإدارة</b>\n\n" + esc(raw[:3500])
        reply_markup = kb([[btn("✉️ رد مرة واحدة", f"ureply:{token}")]]) if token else None
        if token:
            text_out += "\n\n<i>يمكنك الرد مرة واحدة فقط عبر الزر أدناه.</i>"
        ok = send(target, text_out, reply_markup)
        if ok:
            send(uid, "✅ أُرسلت (ويمكن للمستخدم الرد مرة واحدة).", kb([[btn("🔙 رجوع", f"adm:u:{target}")]]))
        else:
            if token:
                x("DELETE FROM reply_tokens WHERE token=?", (token,))
            send(uid, "⚠️ تعذّر إرسال الرسالة للمستخدم.", kb([[btn("🔙 رجوع", f"adm:u:{target}")]]))
        return True

    if kind == "tr_target":
        target = parse_int(raw, 0)
        if target <= 0 or target == uid:
            send(uid, "أرسل <b>آيدي رقمي صحيح</b> لمستخدم آخر (وليس نفسك).", kb([[btn("✖️ إلغاء", "m:home")]]))
            return True
        u = get_user(target)
        ud = dict(u) if u else {}
        if not u:
            send(uid, "المستخدم غير موجود. اطلب منه الضغط على /start أولًا، ثم أرسل الآيدي.", kb([[btn("✖️ إلغاء", "m:home")]]))
            return True
        if is_admin(target):
            send(uid, "لا يمكن التحويل لحساب الإدارة.", kb([[btn("✖️ إلغاء", "m:home")]]))
            return True
        minimum = max(1, setting_int("transfer_min", 5))
        fee_pct = max(0, min(50, setting_int("transfer_fee_pct", 0)))
        set_state(uid, "tr_amount", target=target)
        send(
            uid,
            f"👤 المستلم: <b>{esc(ud.get('first_name') or 'مستخدم')}</b>  <code>{target}</code>\n"
            "━━━━━━━━━━━━━━━\n"
            f"أرسل <b>عدد النقاط</b> التي تريد تحويلها (الأدنى <b>{minimum}</b>)\n"
            + (f"رسوم <b>{fee_pct}%</b> تُقتطع من المبلغ المحوّل.\n" if fee_pct else "بدون رسوم.\n")
            + f"💎 رصيدك: <b>{points_of(uid)}</b>",
            kb([[btn("✖️ إلغاء", "m:home")]]),
        )
        return True

    if kind == "tr_amount":
        target = int(data.get("target", 0))
        amount = parse_int(raw, -1)
        minimum = max(1, setting_int("transfer_min", 5))
        if amount < minimum:
            send(uid, f"الأدنى <b>{minimum}</b> نقطة. أرسل رقمًا صحيحًا:", kb([[btn("✖️ إلغاء", "m:home")]]))
            return True
        if is_admin(uid):
            send(uid, "حساب الإدارة رصيده غير محدود.", kb([[btn("🔙 القائمة", "m:home")]]))
            clear_state(uid)
            return True
        if points_of(uid) < amount:
            send(uid, f"💎 رصيدك (<b>{points_of(uid)}</b>) غير كافٍ. اختر مبلغًا أقل أو اشترِ نقاطًا.", kb([[btn("💎 شراء نقاط", "m:buy"), btn("✖️ إلغاء", "m:home")]]))
            return True
        fee_pct = max(0, min(50, setting_int("transfer_fee_pct", 0)))
        fee = (amount * fee_pct + 99) // 100 if fee_pct else 0
        net = amount - fee
        u = get_user(target)
        name = esc((dict(u) if u else {}).get("first_name") or str(target))
        clear_state(uid)
        set_state(uid, "tr_confirm", target=target, amount=amount)
        send(
            uid,
            "💸 <b>تأكيد التحويل</b>\n"
            "━━━━━━━━━━━━━━━\n"
            f"إلى: <b>{name}</b>  <code>{target}</code>\n"
            f"المبلغ: <b>{amount}</b> نقطة\n"
            + (f"الرسوم: <b>{fee}</b> نقطة\n" if fee else "")
            + f"يصل للمستلم: <b>{net}</b> نقطة\n"
            "━━━━━━━━━━━━━━━\n"
            "هل تؤكد؟",
            kb([
                [btn("✅ تأكيد", "tr:go"), btn("✖️ إلغاء", "m:home")],
            ]),
        )
        return True

    if kind == "user_reply_once":
        token = str(data.get("token") or "")
        admin_id = int(data.get("admin") or ADMIN_ID)
        row = q1("SELECT * FROM reply_tokens WHERE token=? AND user_id=?", (token, uid)) if token else None
        if not token or not row or int(row["used"]) != 0:
            clear_state(uid)
            send(uid, "⚠️ صلاحية الرد انتهت أو تم استخدامه مسبقًا.", kb([[btn("🔙 القائمة", "m:home")]]))
            return True
        changed = x("UPDATE reply_tokens SET used=1 WHERE token=? AND user_id=? AND used=0", (token, uid))
        clear_state(uid)
        if changed <= 0:
            send(uid, "⚠️ تم استخدام هذا الرد مسبقًا.", kb([[btn("🔙 القائمة", "m:home")]]))
            return True
        u = get_user(uid)
        name = esc((u["first_name"] if u else "") or "—")
        uname = esc((u["username"] if u else "") or "—")
        msg = (
            "📬 <b>رد من مستخدم</b>\n"
            f"👤 {name}\n"
            f"🆔 <code>{uid}</code>\n"
            f"🔗 @{uname}\n"
            "━━━━━━━━━━━━━━━\n"
            + esc(raw[:3500])
        )
        send(admin_id, msg, kb([[btn("👤 فتح المستخدم", f"adm:u:{uid}"), btn("✉️ رد مرة أخرى", f"adm:msg:{uid}")], [btn("🔙 لوحة الإدارة", "adm:home")]]))
        send(uid, "✅ تم إرسال ردك للإدارة.", kb([[btn("🔙 القائمة", "m:home")]]))
        return True

    if kind in ("adm_trmin", "adm_trfee", "adm_tracks", "adm_maxsongs", "adm_logdays"):
        value = parse_int(raw, -1)
        bounds = {
            "adm_trmin": (1, 100000, "transfer_min"),
            "adm_trfee": (0, 50, "transfer_fee_pct"),
            "adm_tracks": (1, 4, "tracks_limit"),
            "adm_maxsongs": (10, 1000, "max_songs_per_user"),
            "adm_logdays": (3, 90, "points_log_days_cfg"),
        }
        lo, hi, key = bounds[kind]
        if value < lo or value > hi:
            send(uid, f"أرسل رقمًا بين <b>{lo}</b> و <b>{hi}</b>.", kb([[btn("✖️ إلغاء", "adm:adv")]]))
            return True
        clear_state(uid)
        setting_set(key, value)
        show_advanced_settings(uid, notice="✅ تم الحفظ")
        return True

    if kind in ("adm_inviter", "adm_invitee", "adm_price", "adm_editprice", "adm_welcome", "adm_adminadd"):
        if kind == "adm_adminadd":
            target = parse_int(raw, 0)
            if target <= 0 or target == ADMIN_ID:
                send(uid, "رقم غير صالح. أرسل آيدي المستخدم.")
                return True
            clear_state(uid)
            x(
                "INSERT OR IGNORE INTO admins(user_id, added_by, added_at) VALUES(?,?,?)",
                (target, uid, utcnow()),
            )
            show_admins(uid, notice="✅ أُضيف مشرفًا")
            return True
        if not re.fullmatch(r"\d{1,7}", raw):
            send(uid, "أرسل رقمًا صحيحًا (0 .. 1,000,000).")
            return True
        value = int(raw)
        clear_state(uid)
        if kind == "adm_inviter":
            setting_set("invite_reward", value)
            show_invite_settings(uid, notice="✅ تم الحفظ")
        elif kind == "adm_invitee":
            setting_set("invitee_reward", value)
            show_invite_settings(uid, notice="✅ تم الحفظ")
        elif kind == "adm_price":
            setting_set("song_price", max(1, value))
            show_settings(uid, notice="✅ تم الحفظ")
        elif kind == "adm_editprice":
            setting_set("edit_price", value)
            show_settings(uid, notice="✅ تم الحفظ")
        else:
            setting_set("welcome_bonus", value)
            show_settings(uid, notice="✅ تم الحفظ")
        return True

    clear_state(uid)
    return False



def transfer_points(sender: int, target: int, amount: int) -> tuple:
    """تحويل نقاط بين مستخدمين داخل البوت، بعملية ذرّية واحدة."""
    if not setting_int("transfer_enabled", 1):
        return False, "⏸ التحويل موقوف حاليًا من الإدارة."
    if is_admin(sender):
        return False, "💎 حساب الإدارة له رصيد غير محدود ولا يحتاج تحويل."
    if is_admin(target):
        return False, "لا يمكن تحويل نقاط لحساب الإدارة."
    if target == sender:
        return False, "ما تقدر تحوّل لنفسك."
    if not get_user(target):
        return False, "المستخدم غير موجود. تأكد من الآيدي واطلب منه الضغط على /start أولًا."
    minimum = max(1, setting_int("transfer_min", 5))
    if amount < minimum:
        return False, f"أقل مبلغ للتحويل هو <b>{minimum}</b> نقطة."
    fee_pct = max(0, min(50, setting_int("transfer_fee_pct", 0)))
    fee = (amount * fee_pct + 99) // 100 if fee_pct else 0
    net = amount - fee
    now = utcnow()
    with DB_LOCK:
        con = db()
        cur = con.execute(
            "UPDATE users SET points = points - ? WHERE user_id=? AND points >= ?",
            (int(amount), int(sender), int(amount)),
        )
        if cur.rowcount <= 0:
            con.commit()
            return False, "💎 رصيدك غير كافٍ لهذا التحويل."
        con.execute("UPDATE users SET points = points + ? WHERE user_id=?", (int(net), int(target)))
        con.execute(
            "INSERT INTO points_log(user_id, delta, reason, ts) VALUES(?,?,?,?)",
            (int(sender), -int(amount), f"transfer->{target}", now),
        )
        con.execute(
            "INSERT INTO points_log(user_id, delta, reason, ts) VALUES(?,?,?,?)",
            (int(target), int(net), f"transfer<-{sender}", now),
        )
        con.commit()
    # إشعار الطرفين
    if setting_int("balance_notify", 1):
        try:
            sname = esc((dict(get_user(sender) or {})).get("first_name") or str(sender))
            send(
                target,
                "💰 <b>تم شحن حسابك</b>\n"
                "━━━━━━━━━━━━━━━\n"
                f"المبلغ: <b>+{int(net)}</b> نقطة\n"
                f"السبب: <b>تحويل من {sname}</b>\n"
                f"الرصيد الحالي: <b>{points_of(target)}</b>\n"
                "━━━━━━━━━━━━━━━",
                kb([[btn("📊 حسابي", "m:me"), btn("💸 تحويل نقاط", "m:transfer")]]),
            )
        except Exception:
            pass
        try:
            tname = esc((dict(get_user(target) or {})).get("first_name") or str(target))
            send(
                sender,
                "💸 <b>تم خصم من حسابك</b>\n"
                "━━━━━━━━━━━━━━━\n"
                f"المبلغ: <b>-{int(amount)}</b> نقطة\n"
                f"السبب: <b>تحويل إلى {tname}</b>\n"
                f"الرصيد الحالي: <b>{points_of(sender)}</b>\n"
                "━━━━━━━━━━━━━━━",
                kb([[btn("📊 حسابي", "m:me"), btn("🔙 القائمة", "m:home")]]),
            )
        except Exception:
            pass
    return True, (
        f"✅ <b>تم تحويل {int(amount)} نقطة</b>"
        + (f" (خصم {fee} نقطة رسوم)" if fee else "")
        + f" إلى <code>{target}</code>.\n"
        + f"وصل للمستلم: <b>{int(net)}</b> نقطة\n"
        + f"رصيدك الآن: <b>{points_of(sender)}</b> نقطة"
    )


def show_transfer(uid: int, message_id: Optional[int] = None, notice: str = "") -> None:
    if not setting_int("transfer_enabled", 1):
        text = "⏸ <b>تحويل النقاط</b>\n\nموقوف حاليًا من الإدارة."
        keyboard = kb([[btn("🔙 القائمة", "m:home")]])
    else:
        minimum = max(1, setting_int("transfer_min", 5))
        fee_pct = max(0, min(50, setting_int("transfer_fee_pct", 0)))
        text = (
            "💸 <b>تحويل نقاط لمستخدم آخر</b>\n"
            "━━━━━━━━━━━━━━━\n"
            f"💎 رصيدك: <b>{points_of(uid)}</b> نقطة\n"
            f"🔻 أقل تحويل: <b>{minimum}</b> نقطة\n"
            + (f"🧾 رسوم التحويل: <b>{fee_pct}%</b>\n" if fee_pct else "🧾 بدون رسوم\n")
            + "━━━━━━━━━━━━━━━\n"
            "أرسل <b>الآيدي الرقمي</b> للمستخدم الذي تريد التحويل إليه:"
        )
        if notice:
            text = notice + "\n\n" + text
        keyboard = kb([[btn("✖️ إلغاء", "m:home")]])
    render(uid, message_id, text, keyboard)

def parse_int(text: str, default: int) -> int:
    try:
        return int(str(text).strip().replace(",", ""))
    except (TypeError, ValueError):
        return default


# ═════════════════════════════ الأزرار ═════════════════════════════


def render(uid: int, message_id: Optional[int], text: str, keyboard: Optional[dict]) -> None:
    if message_id and edit(uid, message_id, text, keyboard):
        return
    send(uid, text, keyboard)


def handle_callback(cb: dict) -> None:
    data = cb.get("data") or ""
    user = cb.get("from") or {}
    msg = cb.get("message") or {}
    try:
        uid = int(user["id"])
    except Exception:
        answer_cb(cb.get("id", ""), "", False)
        return
    try:
        message_id = int((msg or {}).get("message_id", 0) or 0)
    except Exception:
        message_id = 0

    ensure_user(user)
    if is_banned(uid):
        answer_cb(cb.get("id", ""), "أنت محظور من استخدام البوت.", True)
        return

    if data.startswith("sub:"):
        answer_cb(cb.get("id", ""))
        missing = missing_channels(uid, force=True)
        if missing:
            t, k = sub_prompt(missing)
            render(uid, message_id, t, k)
        else:
            t, k = main_menu(uid)
            render(uid, message_id, "✅ تم التحقق.\n\n" + t, k)
        return

    if data.startswith("ureply:"):
        answer_cb(cb.get("id", ""))
        token = data.split(":", 1)[1].strip() if ":" in data else ""
        row = q1("SELECT * FROM reply_tokens WHERE token=? AND user_id=?", (token, uid)) if token else None
        if not row:
            send(uid, "⚠️ زر الرد غير صالح.", kb([[btn("🔙 القائمة", "m:home")]]))
            return
        if int(row["used"]) != 0:
            send(uid, "⚠️ تم استخدام الرد مرة واحدة بالفعل.", kb([[btn("🔙 القائمة", "m:home")]]))
            return
        set_state(uid, "user_reply_once", token=token, admin=int(row["admin_id"]))
        send(
            uid,
            "✉️ <b>اكتب ردك الآن</b>\n\nسيتم إرسال رسالتك للإدارة مرة واحدة فقط.",
            kb([[btn("✖️ إلغاء", "m:home")]]),
        )
        return

    if maintenance_on() and not is_admin(uid):
        answer_cb(cb.get("id", ""))
        render(uid, message_id, maintenance_text(), None)
        return

    if data.startswith("adm:") and not is_admin(uid):
        answer_cb(cb.get("id", ""), "غير مصرّح.", True)
        log.warning("unauthorized admin callback from %s: %s", uid, data[:40])
        return

    if not is_admin(uid) and force_sub_on() and not data.startswith("m:help"):
        missing = missing_channels(uid)
        if missing:
            answer_cb(cb.get("id", ""))
            t, k = sub_prompt(missing)
            render(uid, message_id, t, k)
            return

    answer_cb(cb.get("id", ""))
    pending_state = get_state(uid)
    clear_state(uid)
    parts = data.split(":")
    head = parts[0]

    if head == "tr" and parts[1:] and parts[1] == "go":
        st = pending_state
        if st and st.get("kind") == "tr_confirm":
            d = st.get("data") or {}
            target, amount = int(d.get("target", 0)), int(d.get("amount", 0))
            clear_state(uid)
            ok, msg = transfer_points(uid, target, amount)
            if ok:
                t, k = main_menu(uid)
                send(uid, msg + "\n\n" + t, k)
            else:
                show_transfer(uid, notice="⚠️ " + msg)
        else:
            show_transfer(uid, notice="⚠️ انتهت صلاحية التأكيد. ابدأ من جديد.")
        return

    if head == "m":
        action = parts[1] if len(parts) > 1 else "home"
        if action == "home":
            t, k = main_menu(uid)
            render(uid, message_id, t, k)
        elif action == "new":
            clear_state(uid)
            ask_prompt(uid)
        elif action == "buy":
            t, k = buy_text(uid)
            render(uid, message_id, t, k)
        elif action == "invite":
            t, k = invite_text(uid)
            render(uid, message_id, t, k)
        elif action == "help":
            render(uid, message_id, HELP_TEXT, kb([[btn("🔙 القائمة", "m:home")]]))
        elif action == "me":
            show_account(uid, message_id)
        elif action == "transfer":
            clear_state(uid)
            show_transfer(uid, message_id)
        elif action == "lib":
            page = parse_int(parts[2] if len(parts) > 2 else "0", 0)
            show_library(uid, message_id, page)
        elif action == "song":
            show_song(uid, message_id, parse_int(parts[2] if len(parts) > 2 else "0", 0))
        elif action == "send":
            resend_song(uid, parse_int(parts[2] if len(parts) > 2 else "0", 0))
        elif action == "edit":
            begin_edit(uid, message_id, parse_int(parts[2] if len(parts) > 2 else "0", 0))
        return

    if head == "buy":
        pkg_id = parse_int(parts[1] if len(parts) > 1 else "0", 0)
        send_invoice(uid, pkg_id)
        return

    if head == "adm":
        handle_admin_action(uid, message_id, parts[1:], cb)
        return


def show_account(uid: int, message_id: int) -> None:
    row = get_user(uid)
    u = dict(row) if row else {}
    pts = "♾️" if is_admin(uid) else int(u.get("points") or 0)
    total_songs = q1("SELECT COUNT(*) c FROM songs WHERE user_id=?", (uid,))["c"]
    paid = q1("SELECT COUNT(*) c, COALESCE(SUM(stars),0) s FROM payments WHERE user_id=? AND status='paid'", (uid,))
    text = (
        "📊 <b>حسابك</b>\n"
        "━━━━━━━━━━━━━━━\n"
        f"👤 الاسم: <b>{esc(u.get('first_name') or '—')}</b>\n"
        f"🆔 الآيدي: <code>{uid}</code>\n"
        f"💎 النقاط: <b>{pts}</b>\n"
        f"🎼 الأغاني: <b>{int(total_songs)}</b>\n"
        f"🔗 الدعوات المؤكدة: <b>{int(u.get('invited_count') or 0)}</b>\n"
        f"⭐ مشتريات النجوم: <b>{int(paid['c'])}</b> (مجموع {int(paid['s'])}⭐)\n"
        "━━━━━━━━━━━━━━━"
    )
    rows = [
        [btn("🎵 إنشاء أغنية", "m:new"), btn("🎼 مكتبتي", "m:lib:0")],
        [btn("💎 شراء نقاط", "m:buy"), btn("💸 تحويل نقاط", "m:transfer")],
        [btn("🎁 دعوة الأصدقاء", "m:invite"), btn("🔙 القائمة", "m:home")],
    ]
    render(uid, message_id, text, kb(rows))


def show_library(uid: int, message_id: int, page: int) -> None:
    per = 6
    total = q1("SELECT COUNT(*) AS c FROM songs WHERE user_id=?", (uid,))["c"]
    if not total:
        render(
            uid,
            message_id,
            "🎼 <b>أغانيّ</b>\n\nما عندك أغاني بعد.",
            kb([[btn("🎵 إنشاء أغنية", "m:new"), btn("🔙 القائمة", "m:home")]]),
        )
        return
    pages = max(1, (int(total) + per - 1) // per)
    page = max(0, min(page, pages - 1))
    rows = q(
        "SELECT * FROM songs WHERE user_id=? ORDER BY id DESC LIMIT ? OFFSET ?",
        (uid, per, page * per),
    )
    btns = []
    for s in rows:
        title = (s["title"] or "بدون عنوان")[:28]
        btns.append([btn(f"🎵 {title}", f"m:song:{int(s['id'])}")])
    nav = []
    if page > 0:
        nav.append(btn("◀️", f"m:lib:{page - 1}"))
    nav.append(btn(f"{page + 1}/{pages}", "noop"))
    if page + 1 < pages:
        nav.append(btn("▶️", f"m:lib:{page + 1}"))
    btns.append(nav)
    btns.append([btn("🔙 القائمة", "m:home")])
    render(uid, message_id, f"🎼 <b>أغانيّ</b>\n\nإجمالي: <b>{int(total)}</b>", kb(btns))


def show_song(uid: int, message_id: int, song_id: int) -> None:
    s = q1("SELECT * FROM songs WHERE id=? AND user_id=?", (song_id, uid))
    if not s:
        render(uid, message_id, "⚠️ الأغنية غير موجودة.", kb([[btn("🔙 رجوع", "m:lib:0")]]))
        return
    text = (
        f"🎵 <b>{esc(s['title'])}</b>\n"
        "━━━━━━━━━━━━━━━\n"
        f"📝 {esc((s['prompt'] or '')[:300])}\n"
        f"🕒 {esc(s['created_at'])}"
    )
    render(
        uid,
        message_id,
        text,
        kb(
            [
                [btn("📤 إرسال الملف", f"m:send:{song_id}"), btn(f"✏️ تعديل الوصف ({setting_int('edit_price', 2)} نقطة)", f"m:edit:{song_id}")],
                [btn("🔙 رجوع", "m:lib:0")],
            ]
        ),
    )


def resend_song(uid: int, song_id: int) -> None:
    s = q1("SELECT * FROM songs WHERE id=? AND user_id=?", (song_id, uid))
    if not s:
        send(uid, "الأغنية غير موجودة.")
        return
    title = s["title"] or "track"
    caption = f"🎵 <b>{esc(title)}</b>"
    fid = str(s["file_id"] or "") if "file_id" in s.keys() else ""
    cover_fid = str(s["cover_file_id"] or "") if "cover_file_id" in s.keys() else ""

    # ١) الملف محفوظ في تيليجرام — نبعته بالـfile_id بدون أي ملف عندنا
    if fid:
        for method, field in (("sendAudio", "audio"), ("sendDocument", "document")):
            params = {"chat_id": uid, "caption": caption, "parse_mode": "HTML", field: fid}
            if method == "sendAudio":
                params.update({"performer": APP_NAME[:64], "title": title[:64]})
            try:
                api().call(method, params, timeout=120, retries=2)
                if cover_fid and setting_int("keep_cover", 1):
                    try:
                        api().call(
                            "sendPhoto",
                            {"chat_id": uid, "photo": cover_fid, "caption": f"🎨 <b>{esc(title)}</b>", "parse_mode": "HTML"},
                            timeout=60,
                            retries=1,
                        )
                    except ApiError:
                        pass
                return
            except ApiError as exc:
                log.warning("resend by file_id (%s) failed: %s", method, exc.desc)
        send(uid, "تعذّر الإرسال، جرّب لاحقًا.")
        return

    # ٢) نسخة قديمة على القرص (قبل تفعيل الحذف الفوري)
    if s["audio_path"] and os.path.exists(s["audio_path"]):
        ok, err = deliver_audio(uid, s["audio_path"], title, caption, 0, 1)
        if ok:
            return
        log.warning("resend failed: %s", err)
        send(uid, "تعذّر الإرسال، جرّب لاحقًا.")
        return

    send(uid, "⚠️ الملف غير متاح على السيرفر الآن (تم تنظيفه لتوفير المساحة).\nأنشئ نسخة جديدة بنفس الوصف من زر إنشاء أغنية.", kb([[btn("🎵 إنشاء أغنية", "m:new"), btn("🔙 القائمة", "m:home")]]))


def begin_edit(uid: int, message_id: int, song_id: int) -> None:
    price = setting_int("edit_price", 2)
    s = q1("SELECT * FROM songs WHERE id=? AND user_id=?", (song_id, uid))
    if not s:
        render(uid, message_id, "⚠️ الأغنية غير موجودة.", kb([[btn("🔙 رجوع", "m:lib:0")]]))
        return
    if points_of(uid) < price:
        render(
            uid,
            message_id,
            f"💎 تعديل الوصف يحتاج <b>{price}</b> نقطة.\nعندك: <b>{points_of(uid)}</b>",
            kb([[btn("💎 شراء نقاط", "m:buy")], [btn("🔙 رجوع", f"m:song:{song_id}")]]),
        )
        return
    set_state(uid, "edit_prompt", song=song_id)
    render(
        uid,
        message_id,
        f"✏️ <b>وصف جديد</b>\n\nالوصف الحالي:\n<i>{esc((s['prompt'] or '')[:300])}</i>\n\n"
        f"أرسل الوصف الجديد.\n💎 التكلفة: <b>{price}</b> نقطة",
        kb([[btn("✖️ إلغاء", f"m:song:{song_id}")]]),
    )


# ═════════════════════════════ الدفع بالنجوم ═════════════════════════════


def send_invoice(uid: int, pkg_id: int) -> None:
    pkg = q1("SELECT * FROM packages WHERE id=? AND active=1", (pkg_id,))
    if not pkg:
        send(uid, "الباقة غير متوفرة.")
        return
    points = int(pkg["points"])
    stars = int(pkg["stars"])
    if not (1 <= points <= 1_000_000 and 1 <= stars <= 1_000_000):
        send(uid, "الباقة غير صالحة.")
        return
    payload = f"pts:{uid}:{pkg_id}:{int(time.time())}"
    x(
        "INSERT INTO payments(payload, user_id, points, stars, status, created_at)"
        " VALUES(?,?,?,?,'pending',?)",
        (payload, uid, points, stars, utcnow()),
    )
    try:
        api().call(
            "sendInvoice",
            {
                "chat_id": uid,
                "title": f"{points} نقطة — {APP_NAME}",
                "description": f"شراء {points} نقطة لتوليد الأغاني. تصل النقاط فورًا بعد الدفع.",
                "payload": payload,
                "provider_token": "",
                "currency": "XTR",
                "prices": [{"label": f"{points} نقطة", "amount": stars}],
                "start_parameter": "buy",
                "protect_content": True,
            },
        )
    except ApiError as err:
        log.warning("invoice failed: %s", err.desc)
        send(uid, f"تعذّر إنشاء الفاتورة. تواصل مع الأدمن: @{SUPPORT_USER}")


def handle_pre_checkout(pcq: dict) -> None:
    ok = False
    try:
        payload = pcq.get("invoice_payload") or ""
        uid = int((pcq.get("from") or {}).get("id") or 0)
        row = q1("SELECT * FROM payments WHERE payload=? AND status='pending'", (payload,))
        if (
            row
            and int(row["user_id"]) == uid
            and (pcq.get("currency") or "") == "XTR"
            and int(pcq.get("total_amount") or 0) == int(row["stars"])
        ):
            ok = True
    except Exception:
        ok = False
    try:
        api().call("answerPreCheckoutQuery", {"pre_checkout_query_id": pcq["id"], "ok": ok})
    except ApiError as err:
        log.warning("pre_checkout answer failed: %s", err.desc)


def handle_successful_payment(uid: int, sp: dict) -> None:
    payload = sp.get("invoice_payload") or ""
    row = q1("SELECT * FROM payments WHERE payload=?", (payload,))
    if not row:
        log.warning("payment without record: %s", payload[:40])
        return
    if row["status"] == "paid":
        return
    if int(row["user_id"]) != uid:
        log.warning("payment user mismatch")
        return
    with DB_LOCK:
        con = db()
        cur = con.execute(
            "UPDATE payments SET status='paid', charge_id=?, paid_at=? WHERE payload=? AND status='pending'",
            (str(sp.get("telegram_payment_charge_id") or "")[:128], utcnow(), payload),
        )
        paid = cur.rowcount > 0
        con.commit()
    if not paid:
        return
    points = int(row["points"])
    add_points(uid, points, "stars", notify=True, note="شحن بالنجوم ⭐")
    x("UPDATE users SET stars_paid = stars_paid + ? WHERE user_id=?", (int(row["stars"]), uid))
    send(
        uid,
        f"✅ <b>تم الدفع</b>\n\nأُضيفت <b>{points}</b> نقطة.\n💎 رصيدك الآن: <b>{points_of(uid)}</b>",
        kb([[btn("🎵 إنشاء أغنية", "m:new")], [btn("🔙 القائمة", "m:home")]]),
    )
    try:
        send(
            ADMIN_ID,
            "💫 <b>دفعة نجوم</b>\n"
            f"👤 <code>{uid}</code>\n💎 {points} نقطة\n⭐ {int(row['stars'])} نجمة",
        )
    except Exception:
        pass


# ═════════════════════════════ لوحة الإدارة ═════════════════════════════


def admin_home_text() -> str:
    users = q1("SELECT COUNT(*) AS c FROM users")["c"]
    banned = q1("SELECT COUNT(*) AS c FROM users WHERE banned=1")["c"]
    songs = q1("SELECT COUNT(*) AS c FROM songs")["c"]
    pts = q1("SELECT COALESCE(SUM(points),0) AS s FROM users")["s"]
    paid = q1("SELECT COUNT(*) AS c, COALESCE(SUM(stars),0) AS s FROM payments WHERE status='paid'")
    invites = q1("SELECT COUNT(*) AS c FROM users WHERE invite_credited=1")["c"]
    return (
        "🛠 <b>لوحة الإدارة</b>\n"
        "━━━━━━━━━━━━━━━\n"
        f"👥 المستخدمون: <b>{int(users)}</b>  |  🚫 محظور: <b>{int(banned)}</b>\n"
        f"🎵 الأغاني: <b>{int(songs)}</b>  |  🔗 دعوات مؤكدة: <b>{int(invites)}</b>\n"
        f"💎 النقاط المتداولة: <b>{int(pts)}</b>\n"
        f"⭐ المدفوعات: <b>{int(paid['c'])}</b>  ({int(paid['s'])} نجمة)\n"
        "━━━━━━━━━━━━━━━\n"
        f"⚙️ التوليد: {engine_status_line()}\n"
        f"🛠 الصيانة: {'🟠 مفعّلة' if maintenance_on() else '🟢 طبيعية'}\n"
        f"🔒 الاشتراك الإجباري: {'🟢 مفعل' if force_sub_on() else '🔴 معطل'}\n"
        f"🎁 الدعوات: {'🟢 مفعلة' if invite_on() else '🔴 معطلة'} (الداعي {setting_int('invite_reward',1)} / المدعو {setting_int('invitee_reward',0)})\n"
        f"💰 سعر الأغنية: {setting_int('song_price',5)} | سعر التعديل: {setting_int('edit_price',2)}\n"
        "━━━━━━━━━━━━━━━"
    )


def show_admin_home(uid: int, message_id: Optional[int] = None, notice: str = "") -> None:
    rows = [
        [btn("👥 المستخدمون", "adm:users"), btn("📊 إحصائيات", "adm:stats")],
        [btn("💎 باقات النجوم", "adm:pkg"), btn("📢 القنوات", "adm:ch")],
        [btn("🎁 إعدادات الدعوة", "adm:inv"), btn("⚙️ الإعدادات", "adm:set")],
        [btn("📣 بث", "adm:bc"), btn("🧾 المدفوعات", "adm:pay")],
        [btn("👑 المشرفون", "adm:admins"), btn("💾 نسخة احتياطية", "adm:backup")],
        [btn("📟 حالة خدمة التوليد", "adm:svc"), btn("🔙 القائمة الرئيسية", "m:home")],
    ]
    text = (notice + "\n\n" if notice else "") + admin_home_text()
    if message_id:
        if not edit(uid, message_id, text, kb(rows)):
            send(uid, text, kb(rows))
    else:
        send(uid, text, kb(rows))


def show_users(uid: int, message_id: int) -> None:
    rows_data = q("SELECT * FROM users ORDER BY last_seen DESC LIMIT 10")
    total = q1("SELECT COUNT(*) AS c FROM users")["c"]
    lines = [f"👥 <b>المستخدمون</b>  ({int(total)})", ""]
    btns = []
    for u in rows_data:
        name = u["first_name"] or "—"
        flag_s = "🚫 " if u["banned"] else ""
        lines.append(f"{flag_s}<code>{u['user_id']}</code> · {esc(name[:18])} · 💎 {int(u['points'])}")
        btns.append([btn(f"{flag_s}{name[:20]} — {int(u['points'])}💎", f"adm:u:{u['user_id']}")])
    btns.append([btn("🔍 بحث بالآيدي أو المعرف", "adm:find"), btn("🔙 رجوع", "adm:home")])
    render(uid, message_id, "\n".join(lines), kb(btns))


def show_user_lookup(uid: int, query: str) -> None:
    target = None
    qn = query.strip()
    if qn.startswith("@"):
        target = q1("SELECT * FROM users WHERE lower(username)=?", (qn[1:].lower(),))
    elif qn.isdigit():
        target = q1("SELECT * FROM users WHERE user_id=?", (int(qn),))
    if not target:
        target = q1("SELECT * FROM users WHERE lower(username)=?", (qn.lower(),))
    if not target:
        send(uid, "ما لقيت المستخدم. جرّب الآيدي أو @username.", kb([[btn("🔙 رجوع", "adm:users")]]))
        return
    show_user_card(uid, int(target["user_id"]))


def show_user_card(uid: int, target: int, notice: str = "") -> None:
    u = get_user(target)
    if not u:
        send(uid, "المستخدم غير موجود.")
        return
    text = (
        (notice + "\n\n" if notice else "")
        + f"👤 <b>{esc(u['first_name'] or '—')}</b>\n"
        "━━━━━━━━━━━━━━━\n"
        f"🆔 <code>{target}</code>\n"
        f"🔗 @{esc(u['username'] or '—')}\n"
        f"💎 النقاط: <b>{'♾️' if is_admin(target) else int(u['points'])}</b>\n"
        f"🎵 الأغاني: <b>{int(u['songs'])}</b>\n"
        f"👥 الدعوات: <b>{int(u['invited_count'])}</b>\n"
        f"⭐ نجوم مدفوعة: <b>{int(u['stars_paid'])}</b>\n"
        f"🚫 محظور: {'نعم' if u['banned'] else 'لا'}\n"
        f"📅 انضم: {esc(u['created_at'])}\n"
        f"🕒 آخر ظهور: {esc(u['last_seen'])}"
    )
    rows = [
        [btn("➕ إضافة نقاط", f"adm:uplus:{target}"), btn("➖ خصم نقاط", f"adm:uminus:{target}")],
        [btn("🎯 تعيين النقاط", f"adm:uset:{target}"), btn("📜 سجل النقاط", f"adm:ulog:{target}")],
        [btn("✅ فك الحظر" if u["banned"] else "🚫 حظر", f"adm:unban:{target}" if u["banned"] else f"adm:ban:{target}"), btn("✉️ رسالة", f"adm:msg:{target}")],
        [btn("🔙 رجوع", "adm:users")],
    ]
    send(uid, text, kb(rows))


def show_stats(uid: int, message_id: int) -> None:
    today = time.strftime("%Y-%m-%d", time.gmtime())
    users = q1("SELECT COUNT(*) AS c FROM users")["c"]
    new_today = q1("SELECT COUNT(*) AS c FROM users WHERE created_at LIKE ?", (today + "%",))["c"]
    songs = q1("SELECT COUNT(*) AS c FROM songs")["c"]
    songs_today = q1("SELECT COUNT(*) AS c FROM songs WHERE created_at LIKE ?", (today + "%",))["c"]
    paid = q1("SELECT COUNT(*) AS c, COALESCE(SUM(stars),0) AS s, COALESCE(SUM(points),0) AS p FROM payments WHERE status='paid'")
    inv = q1("SELECT COUNT(*) AS c FROM users WHERE invite_credited=1")["c"]
    logged = q1("SELECT COUNT(*) AS c FROM points_log")["c"]
    text = (
        "📊 <b>إحصائيات</b>\n"
        "━━━━━━━━━━━━━━━\n"
        f"👥 المستخدمون: <b>{int(users)}</b>  (اليوم +{int(new_today)})\n"
        f"🎵 الأغاني: <b>{int(songs)}</b>  (اليوم +{int(songs_today)})\n"
        f"🔗 دعوات مؤكدة: <b>{int(inv)}</b>\n"
        f"💫 دفعات: <b>{int(paid['c'])}</b> — <b>{int(paid['s'])}</b> ⭐\n"
        f"💎 نقاط بيعت: <b>{int(paid['p'])}</b>\n"
        f"🧾 حركات نقاط: <b>{int(logged)}</b>\n"
        "━━━━━━━━━━━━━━━"
    )
    render(uid, message_id, text, kb([[btn("🔙 رجوع", "adm:home")]]))


def show_packages(uid: int, message_id: Optional[int] = None, notice: str = "") -> None:
    rows_data = q("SELECT * FROM packages ORDER BY points ASC")
    lines = ["💎 <b>باقات النجوم</b>", "━━━━━━━━━━━━━━━"]
    btns = []
    for p in rows_data:
        state = "🟢" if p["active"] else "🔴"
        lines.append(f"{state} <b>{int(p['points'])}</b> نقطة = <b>{int(p['stars'])}</b> ⭐")
        btns.append(
            [
                btn(f"{'⏸' if p['active'] else '▶️'} {int(p['points'])}💎", f"adm:pkgtog:{p['id']}"),
                btn(f"🗑 {int(p['points'])}💎", f"adm:pkgdel:{p['id']}"),
            ]
        )
    lines += ["", f"الإجمالي: <b>{len(rows_data)}</b>"]
    btns.append([btn("➕ إضافة باقة", "adm:pkgadd"), btn("🔙 رجوع", "adm:home")])
    text = (notice + "\n\n" if notice else "") + "\n".join(lines)
    if message_id:
        if not edit(uid, message_id, text, kb(btns)):
            send(uid, text, kb(btns))
    else:
        send(uid, text, kb(btns))


def show_channels(uid: int, message_id: int, notice: str = "") -> None:
    rows_data = channels()
    lines = ["📢 <b>القنوات الإجبارية</b>", "━━━━━━━━━━━━━━━"]
    btns = []
    for ch in rows_data:
        lines.append(f"• {esc(ch['title'] or ch['chat_id'])}  <code>{esc(ch['chat_id'])}</code>")
        btns.append([btn(f"🗑 {((ch['title'] or ch['chat_id'])[:26])}", f"adm:chdel:{ch['id']}")])
    if not rows_data:
        lines.append("لا توجد قنوات مضافة.")
    lines += ["", "⚠️ لازم البوت يكون مشرفًا في القناة."]
    btns.append([btn("➕ إضافة قناة", "adm:chadd"), btn("🔙 رجوع", "adm:home")])
    text = (notice + "\n\n" if notice else "") + "\n".join(lines)
    render(uid, message_id, text, kb(btns))


def show_invite_settings(uid: int, message_id: Optional[int] = None, notice: str = "") -> None:
    total = q1("SELECT COUNT(*) AS c FROM users WHERE invite_credited=1")["c"]
    text = (
        (notice + "\n\n" if notice else "")
        + "🎁 <b>إعدادات الدعوة</b>\n"
        "━━━━━━━━━━━━━━━\n"
        f"الحالة: {'🟢 مفعّلة' if invite_on() else '🔴 موقوفة'}\n"
        f"نقاط الداعي: <b>{setting_int('invite_reward', 1)}</b>\n"
        f"نقاط المدعو: <b>{setting_int('invitee_reward', 0)}</b>\n"
        f"دعوات مؤكدة: <b>{int(total)}</b>\n"
        "━━━━━━━━━━━━━━━\n"
        "تُصرف النقاط بعد اشتراك المدعو في القنوات."
    )
    rows = [
        [btn("🔢 نقاط الداعي", "adm:invr"), btn("🔢 نقاط المدعو", "adm:inve")],
        [btn("⏸ إيقاف الروابط" if invite_on() else "▶️ تشغيل الروابط", "adm:invtog"), btn("🔙 رجوع", "adm:home")],
    ]
    if message_id:
        if not edit(uid, message_id, text, kb(rows)):
            send(uid, text, kb(rows))
    else:
        send(uid, text, kb(rows))


def show_settings(uid: int, message_id: Optional[int] = None, notice: str = "") -> None:
    text = (
        (notice + "\n\n" if notice else "")
        + "⚙️ <b>الإعدادات الأساسية</b>\n"
        "━━━━━━━━━━━━━━━\n"
        f"💰 سعر الأغنية: <b>{setting_int('song_price', 5)}</b> نقطة\n"
        f"✏️ سعر تعديل الوصف: <b>{setting_int('edit_price', 2)}</b> نقطة\n"
        f"🎁 هدية المستخدم الجديد: <b>{setting_int('welcome_bonus', 0)}</b> نقطة\n"
        f"🔒 الاشتراك الإجباري: {'🟢 مفعل' if force_sub_on() else '🔴 معطل'}\n"
        f"🛠 الصيانة: {'🟠 مفعّلة' if maintenance_on() else '🟢 مغلقة'}\n"
        f"🗑 الملفات بعد الإرسال: {'💾 محفوظة' if keep_files() else '🗑 تُحذف فورًا'}\n"
        "━━━━━━━━━━━━━━━"
    )
    rows = [
        [btn("💰 سعر الأغنية", "adm:price"), btn("✏️ سعر التعديل", "adm:eprice")],
        [btn("🎁 هدية الترحيب", "adm:welcome"), btn("🔒 الاشتراك", "adm:sub")],
        [btn("🗑 حذف فوري بعد الإرسال", "adm:keep"), btn("🟢 إيقاف الصيانة" if maintenance_on() else "🟠 تشغيل الصيانة", "adm:main")],
        [btn("🔧 الإعدادات المتقدمة", "adm:adv"), btn("🔙 رجوع", "adm:home")],
    ]
    if message_id:
        if not edit(uid, message_id, text, kb(rows)):
            send(uid, text, kb(rows))
    else:
        send(uid, text, kb(rows))


def show_advanced_settings(uid: int, message_id: Optional[int] = None, notice: str = "") -> None:
    tr_on = setting_int("transfer_enabled", 1)
    fee = max(0, min(50, setting_int("transfer_fee_pct", 0)))
    text = (
        (notice + "\n\n" if notice else "")
        + "🔧 <b>الإعدادات المتقدمة</b>\n"
        "━━━━━━━━━━━━━━━\n"
        "💸 <b>تحويل النقاط</b>\n"
        f"  الحالة: {'🟢 مفعل' if tr_on else '🔴 معطل'}\n"
        f"  أقل تحويل: <b>{max(1, setting_int('transfer_min', 5))}</b> نقطة\n"
        f"  الرسوم: <b>{fee}%</b>\n"
        f"📨 إشعار الشحن/الخصم: {'🟢 مفعل' if setting_int('balance_notify', 1) else '🔴 معطل'}\n"
        "━━━━━━━━━━━━━━━\n"
        "🎵 <b>التوليد والتخزين</b>\n"
        f"  عدد المقاطع لكل طلب: <b>{max(1, min(4, setting_int('tracks_limit', 2)))}</b>\n"
        f"  حفظ الغلاف: {'🟢 نعم' if setting_int('keep_cover', 1) else '🔴 لا'}\n"
        f"  حد أغاني المستخدم: <b>{setting_int('max_songs_per_user', SONGS_PER_USER)}</b>\n"
        f"  أيام سجل النقاط: <b>{setting_int('points_log_days_cfg', POINTS_LOG_DAYS)}</b>\n"
        f"  حجم القاعدة: <b>{db_size_kb()}</b> KB\n"
        "━━━━━━━━━━━━━━━"
    )
    rows = [
        [btn("💸 التحويل " + ("🟢" if tr_on else "🔴"), "adm:trtog"), btn("🔻 أقل تحويل", "adm:trmin")],
        [btn("🧾 رسوم التحويل", "adm:trfee"), btn("📨 إشعار الرصيد " + ("🟢" if setting_int("balance_notify", 1) else "🔴"), "adm:balnotify")],
        [btn("🎵 عدد المقاطع", "adm:tracks"), btn("🎨 حفظ الغلاف " + ("🟢" if setting_int("keep_cover", 1) else "🔴"), "adm:cover")],
        [btn("🎼 حد أغاني المستخدم", "adm:maxsongs"), btn("📅 أيام سجل النقاط", "adm:logdays")],
        [btn("🧹 تنظيف الآن", "adm:cleanup"), btn("🔙 رجوع", "adm:set")],
    ]
    if message_id:
        if not edit(uid, message_id, text, kb(rows)):
            send(uid, text, kb(rows))
    else:
        send(uid, text, kb(rows))


def show_payments(uid: int, message_id: int) -> None:
    rows_data = q("SELECT * FROM payments ORDER BY id DESC LIMIT 15")
    lines = ["🧾 <b>آخر المدفوعات</b>", "━━━━━━━━━━━━━━━"]
    for p in rows_data:
        mark = "✅" if p["status"] == "paid" else "⏳"
        lines.append(
            f"{mark} <code>{p['user_id']}</code> — {int(p['points'])}💎 / {int(p['stars'])}⭐ · {esc(p['created_at'])[5:16]}"
        )
    if not rows_data:
        lines.append("لا توجد مدفوعات.")
    render(uid, message_id, "\n".join(lines), kb([[btn("🔙 رجوع", "adm:home")]]))


def show_admins(uid: int, message_id: Optional[int] = None, notice: str = "") -> None:
    rows_data = q("SELECT * FROM admins ORDER BY added_at")
    lines = [
        (notice + "\n\n" if notice else "")
        + "👑 <b>المشرفون</b>\n━━━━━━━━━━━━━━━",
        f"• <code>{ADMIN_ID}</code> — المالك",
    ]
    btns = []
    for a in rows_data:
        u = get_user(int(a["user_id"]))
        name = (u["first_name"] if u else "") or "—"
        lines.append(f"• <code>{a['user_id']}</code> — {esc(name[:20])}")
        if not is_owner(uid):
            continue
        btns.append([btn(f"🗑 {a['user_id']}", f"adm:admindel:{a['user_id']}")])
    if is_owner(uid):
        btns.append([btn("➕ إضافة مشرف", "adm:adminadd"), btn("🔙 رجوع", "adm:home")])
    else:
        btns.append([btn("🔙 رجوع", "adm:home")])
    text = "\n".join(lines)
    if message_id:
        if not edit(uid, message_id, text, kb(btns)):
            send(uid, text, kb(btns))
    else:
        send(uid, text, kb(btns))


def add_channel(uid: int, raw: str) -> None:
    value = raw.strip()
    m = re.match(r"^(?:https?://)?t\.me/(?:joinchat/)?(.+)$", value)
    if m:
        value = m.group(1)
    if value.startswith("@"):
        chat_ref: Any = value
    elif re.fullmatch(r"-?\d{6,}", value):
        chat_ref = int(value)
    else:
        send(uid, "أرسل @username أو آيدي القناة أو رابطها.", kb([[btn("🔙 رجوع", "adm:ch")]]))
        return
    try:
        chat = api().call("getChat", {"chat_id": chat_ref})
    except ApiError as err:
        send(uid, f"ما قدرت أقرأ القناة: {esc(err.desc[:120])}", kb([[btn("🔙 رجوع", "adm:ch")]]))
        return
    chat_id = str(chat.get("id"))
    title = chat.get("title") or chat_id
    try:
        me = api().call("getMe")
        member = api().call("getChatMember", {"chat_id": chat_id, "user_id": me["id"]})
        if (member or {}).get("status") not in ("administrator", "creator"):
            send(
                uid,
                "⚠️ البوت مو مشرف في القناة.\nأضفه مشرفًا (وخلّ صلاحية «دعوة مستخدمين» مفعّلة) ثم أعد المحاولة.",
                kb([[btn("🔁 إعادة المحاولة", "adm:chadd")], [btn("🔙 رجوع", "adm:ch")]]),
            )
            return
    except ApiError:
        send(uid, "ما قدرت أتحقق من صلاحية البوت في القناة.", kb([[btn("🔙 رجوع", "adm:ch")]]))
        return
    link = ""
    try:
        link = api().call("exportChatInviteLink", {"chat_id": chat_id}) or ""
    except ApiError:
        uname = chat.get("username")
        link = f"https://t.me/{uname}" if uname else ""
    if not link:
        send(uid, "ما قدرت أجيب رابط دعوة للقناة. تأكد من صلاحية الدعوة.", kb([[btn("🔙 رجوع", "adm:ch")]]))
        return
    x(
        "INSERT OR REPLACE INTO channels(chat_id, title, invite_link, created_at) VALUES(?,?,?,?)",
        (chat_id, title, link, utcnow()),
    )
    _SUB_CACHE.clear()
    send(uid, f"✅ أُضيفت القناة:\n<b>{esc(title)}</b>", kb([[btn("📢 القنوات", "adm:ch")]]))


def do_broadcast(uid: int, body: str) -> None:
    rows_data = q("SELECT user_id FROM users WHERE blocked=0 AND banned=0")
    ok = 0
    fail = 0
    for i, row in enumerate(rows_data):
        target = int(row["user_id"])
        try:
            if send(target, body):
                ok += 1
            else:
                fail += 1
        except ApiError:
            fail += 1
        if i % 20 == 19:
            time.sleep(1.0)
        if not RUN:
            break
    send(uid, f"📣 <b>انتهى البث</b>\n\n✅ نجح: <b>{ok}</b>\n⚠️ فشل: <b>{fail}</b>")


def send_backup(uid: int) -> None:
    try:
        tmp = Path(tempfile.gettempdir()) / f"backup_{int(time.time())}.db"
        with DB_LOCK:
            dst = sqlite3.connect(str(tmp))
            db().backup(dst)
            dst.close()
        api().call(
            "sendDocument",
            {"chat_id": uid, "caption": f"💾 نسخة احتياطية — {utcnow()}"},
            files={"document": str(tmp)},
            timeout=180,
        )
        try:
            tmp.unlink()
        except OSError:
            pass
    except Exception as exc:
        log.exception("backup failed: %s", redact(str(exc)))
        send(uid, "تعذّر إنشاء النسخة الاحتياطية.")


def show_service(uid: int, message_id: Optional[int] = None, notice: str = "") -> None:
    """حالة خدمة التوليد — عشان تعرف بعينك إنها شغالة بدون انتظار."""
    counts = engine_pool_counts()
    with _ENGINE_LOCK:
        err = str(_ENGINE_STATE["last_error"] or "")
        err_ts = float(_ENGINE_STATE["last_error_ts"] or 0)
        down_since = float(_ENGINE_STATE["down_since"] or 0)
        down = bool(_ENGINE_STATE["down"])
        last_ok = float(_ENGINE_STATE["last_ok"] or 0)
    now = time.time()

    def ago(ts: float) -> str:
        if not ts:
            return "—"
        d = int(now - ts)
        if d < 60:
            return f"قبل {d} ثانية"
        if d < 3600:
            return f"قبل {d // 60} دقيقة"
        return f"قبل {d // 3600} ساعة"

    lines = [
        (notice + "\n\n" if notice else "") + "📟 <b>حالة خدمة التوليد</b>",
        "━━━━━━━━━━━━━━━",
        engine_status_line(),
        "",
        f"✅ حسابات جاهزة: <b>{int(counts.get('ok', 0))}</b>",
        f"⚪ منتهية: <b>{int(counts.get('spent', 0))}</b> | 💀 ميتة: <b>{int(counts.get('dead', 0))}</b>",
        f"📦 الهدف: <b>{ENGINE_POOL_TARGET}</b> حساب جاهز دائمًا",
        "━━━━━━━━━━━━━━━",
        f"🕒 آخر نجاح: {ago(last_ok)}",
        f"🔁 إعادة محاولة الطلبات: <b>{JOB_MAX_AUTO_RETRIES}</b> مرة كل <b>{JOB_RETRY_DELAY}</b>ث",
    ]
    if down and down_since:
        lines.append(f"⚠️ متوقفة منذ: {ago(down_since)}")
    if err:
        lines.append(f"🧾 آخر خطأ: <code>{esc(err[:160])}</code>")
    lines += [
        "━━━━━━━━━━━━━━━",
        f"🧹 الصيانة: {'🟢 شغّالة' if _MAINT['started'] else '🔴 متوقفة'} — "
        f"{int(_MAINT['ticks'])} دورة، آخرها {ago(float(_MAINT['last_run']))}",
        f"🗄 DB: <b>{db_size_kb()}</b> KB | 💽 حر: <b>{int(disk_free_mb())}</b> MB",
        f"🧩 الإصدار: <b>{esc(APP_VER)}</b>",
    ]
    rows = [
        [btn("🔄 تحديث", "adm:svc"), btn("⚡ جهّز حسابات الآن", "adm:svcwarm")],
        [btn("🔙 رجوع", "adm:home"), btn("🏠 القائمة", "m:home")],
    ]
    text = "\n".join(lines)
    if message_id:
        if not edit(uid, message_id, text, kb(rows)):
            send(uid, text, kb(rows))
    else:
        send(uid, text, kb(rows))


def handle_admin_action(uid: int, message_id: int, parts: list, cb: dict) -> None:
    sub = parts[0] if parts else "home"
    arg = parts[1] if len(parts) > 1 else ""

    if sub == "svc":
        show_service(uid, message_id)
    elif sub == "svcwarm":
        answer_cb(cb["id"], "جاري التجهيز…")
        try:
            alive, created = warm_account_pool(target=ENGINE_POOL_TARGET, force=True)
            show_service(uid, message_id, notice=f"⚡ تم — أُنشئ <b>{created}</b>، الصالح الآن <b>{alive}</b>")
        except Exception as exc:
            show_service(uid, message_id, notice=f"⚠️ تعذّر التجهيز: <code>{esc(str(exc)[:120])}</code>")
    elif sub == "home":
        show_admin_home(uid, message_id)
    elif sub == "users":
        show_users(uid, message_id)
    elif sub == "stats":
        show_stats(uid, message_id)
    elif sub == "find":
        set_state(uid, "adm_find")
        render(uid, message_id, "🔍 <b>بحث عن مستخدم</b>\n\nأرسل الآيدي الرقمي أو @username.", kb([[btn("✖️ إلغاء", "adm:users")]]))
    elif sub == "u" and arg:
        show_user_card(uid, parse_int(arg, 0))
    elif sub in ("uplus", "uminus", "uset") and arg:
        target = parse_int(arg, 0)
        mode = {"uplus": "plus", "uminus": "minus", "uset": "set"}[sub]
        set_state(uid, "adm_points", uid=target, mode=mode)
        label = {"plus": "➕ إضافة", "minus": "➖ خصم", "set": "🎯 تعيين"}[mode]
        render(
            uid,
            message_id,
            f"{label} نقاط للمستخدم <code>{target}</code>\n\nأرسل الرقم:",
            kb([[btn("✖️ إلغاء", f"adm:u:{target}")]]),
        )
    elif sub == "ulog" and arg:
        target = parse_int(arg, 0)
        rows_data = q("SELECT * FROM points_log WHERE user_id=? ORDER BY id DESC LIMIT 12", (target,))
        lines = [f"📜 <b>سجل النقاط</b> — <code>{target}</code>", "━━━━━━━━━━━━━━━"]
        for r in rows_data:
            sign = "+" if int(r["delta"]) >= 0 else ""
            lines.append(f"{sign}{int(r['delta'])} · {esc(r['reason'])} · {esc(r['ts'])[5:16]}")
        if not rows_data:
            lines.append("لا يوجد سجل.")
        render(uid, message_id, "\n".join(lines), kb([[btn("🔙 رجوع", f"adm:u:{target}")]]))
    elif sub == "ban" and arg:
        target = parse_int(arg, 0)
        if target == ADMIN_ID:
            answer_cb(cb["id"], "لا يمكن حظر المالك.", True)
            return
        x("UPDATE users SET banned=1 WHERE user_id=?", (target,))
        show_user_card(uid, target, notice="🚫 تم الحظر")
    elif sub == "unban" and arg:
        target = parse_int(arg, 0)
        x("UPDATE users SET banned=0 WHERE user_id=?", (target,))
        show_user_card(uid, target, notice="✅ فُك الحظر")
    elif sub == "msg" and arg:
        target = parse_int(arg, 0)
        set_state(uid, "adm_msg_user", uid=target)
        render(
            uid,
            message_id,
            f"✉️ <b>رسالة لمستخدم واحد</b>\n\n"
            f"المستلم: <code>{target}</code>\n"
            "اكتب الرسالة الآن.\n"
            "سيصل للمستخدم زر <b>رد مرة واحدة</b>.",
            kb([[btn("✖️ إلغاء", f"adm:u:{target}")]]),
        )
    elif sub == "pkg":
        show_packages(uid, message_id)
    elif sub == "pkgadd":
        set_state(uid, "adm_pkg_points")
        render(
            uid,
            message_id,
            "💎 <b>باقة جديدة</b>\n\nكم عدد النقاط؟ (1 .. 1,000,000)",
            kb([[btn("✖️ إلغاء", "adm:pkg")]]),
        )
    elif sub == "pkgdel" and arg:
        x("DELETE FROM packages WHERE id=?", (parse_int(arg, 0),))
        show_packages(uid, message_id, notice="🗑 حُذفت الباقة")
    elif sub == "pkgtog" and arg:
        x("UPDATE packages SET active = 1 - active WHERE id=?", (parse_int(arg, 0),))
        show_packages(uid, message_id, notice="✅ تم التحديث")
    elif sub == "ch":
        show_channels(uid, message_id)
    elif sub == "chadd":
        set_state(uid, "adm_channel")
        render(
            uid,
            message_id,
            "📢 أرسل @username القناة أو آيديها أو رابطها.\n\n⚠️ أضف البوت مشرفًا أولًا.",
            kb([[btn("✖️ إلغاء", "adm:ch")]]),
        )
    elif sub == "chdel" and arg:
        x("DELETE FROM channels WHERE id=?", (parse_int(arg, 0),))
        _SUB_CACHE.clear()
        show_channels(uid, message_id, notice="🗑 حُذفت القناة")
    elif sub == "inv":
        show_invite_settings(uid, message_id)
    elif sub == "invr":
        set_state(uid, "adm_inviter")
        render(uid, message_id, "🔢 كم نقطة يأخذ <b>الداعي</b>؟", kb([[btn("✖️ إلغاء", "adm:inv")]]))
    elif sub == "inve":
        set_state(uid, "adm_invitee")
        render(uid, message_id, "🔢 كم نقطة يأخذ <b>المدعو</b>؟", kb([[btn("✖️ إلغاء", "adm:inv")]]))
    elif sub == "invtog":
        setting_set("invite_enabled", "0" if invite_on() else "1")
        show_invite_settings(uid, message_id, notice="✅ تم التبديل")
    elif sub == "set":
        show_settings(uid, message_id)
    elif sub == "adv":
        show_advanced_settings(uid, message_id)
    elif sub == "trtog":
        setting_set("transfer_enabled", "0" if setting_int("transfer_enabled", 1) else "1")
        show_advanced_settings(uid, message_id, notice="✅ تم التبديل")
    elif sub == "trmin":
        set_state(uid, "adm_trmin")
        render(uid, message_id, "🔻 أقل مبلغ للتحويل بين المستخدمين (نقاط)؟", kb([[btn("✖️ إلغاء", "adm:adv")]]))
    elif sub == "trfee":
        set_state(uid, "adm_trfee")
        render(uid, message_id, "🧾 نسبة رسوم التحويل (0 .. 50)؟ مثال 5 تعني 5%", kb([[btn("✖️ إلغاء", "adm:adv")]]))
    elif sub == "balnotify":
        setting_set("balance_notify", "0" if setting_int("balance_notify", 1) else "1")
        show_advanced_settings(uid, message_id, notice="✅ تم التبديل")
    elif sub == "tracks":
        set_state(uid, "adm_tracks")
        render(uid, message_id, "🎵 عدد المقاطع المولّدة لكل طلب (1 .. 4)؟", kb([[btn("✖️ إلغاء", "adm:adv")]]))
    elif sub == "cover":
        setting_set("keep_cover", "0" if setting_int("keep_cover", 1) else "1")
        show_advanced_settings(uid, message_id, notice="✅ تم التبديل")
    elif sub == "maxsongs":
        set_state(uid, "adm_maxsongs")
        render(uid, message_id, "🎼 أقصى عدد أغاني محفوظة لكل مستخدم؟", kb([[btn("✖️ إلغاء", "adm:adv")]]))
    elif sub == "logdays":
        set_state(uid, "adm_logdays")
        render(uid, message_id, "📅 كم يوم تُحتفظ فيها حركات النقاط (3 .. 90)؟", kb([[btn("✖️ إلغاء", "adm:adv")]]))
    elif sub == "cleanup":
        st = cleanup_db(light=False)
        show_advanced_settings(
            uid,
            message_id,
            notice=f"🧹 تم التنظيف — نقاط {st['points_log']} · أغاني {st['songs']} · مدفوعات {st['payments']}",
        )
    elif sub == "price":
        set_state(uid, "adm_price")
        render(uid, message_id, "💰 سعر الأغنية بالنقاط؟", kb([[btn("✖️ إلغاء", "adm:set")]]))
    elif sub == "eprice":
        set_state(uid, "adm_editprice")
        render(uid, message_id, "✏️ سعر تعديل الوصف بالنقاط؟", kb([[btn("✖️ إلغاء", "adm:set")]]))
    elif sub == "welcome":
        set_state(uid, "adm_welcome")
        render(uid, message_id, "🎁 هدية المستخدم الجديد (نقاط)؟", kb([[btn("✖️ إلغاء", "adm:set")]]))
    elif sub == "sub":
        setting_set("force_sub", "0" if force_sub_on() else "1")
        show_settings(uid, message_id, notice="✅ تم التبديل")
    elif sub == "keep":
        setting_set("keep_files", "0" if keep_files() else "1")
        show_settings(
            uid,
            message_id,
            notice="🗑 الوضع: حذف فوري بعد الإرسال" if not keep_files() else "💾 الوضع: حفظ الملفات على السيرفر",
        )
    elif sub == "main":
        setting_set("maintenance", "0" if maintenance_on() else "1")
        show_settings(
            uid,
            message_id,
            notice="🟠 وضع الصيانة مفعّل — الأدمن فقط يستخدم البوت"
            if maintenance_on()
            else "🟢 وضع الصيانة مغلق",
        )
    elif sub == "bc":
        set_state(uid, "adm_broadcast")
        render(
            uid,
            message_id,
            "📣 <b>بث جماعي</b>\n\nأرسل نص الرسالة الآن ليتم إرسالها لكل المستخدمين النشطين.\n(ليس ردًا فرديًا)",
            kb([[btn("✖️ إلغاء", "adm:home")]]),
        )
    elif sub == "pay":
        show_payments(uid, message_id)
    elif sub == "admins":
        show_admins(uid, message_id)
    elif sub == "adminadd":
        if not is_owner(uid):
            answer_cb(cb["id"], "للمالك فقط.", True)
            return
        set_state(uid, "adm_adminadd")
        render(uid, message_id, "👑 أرسل آيدي المستخدم لإضافته مشرفًا:", kb([[btn("✖️ إلغاء", "adm:admins")]]))
    elif sub == "admindel" and arg:
        if not is_owner(uid):
            answer_cb(cb["id"], "للمالك فقط.", True)
            return
        x("DELETE FROM admins WHERE user_id=?", (parse_int(arg, 0),))
        show_admins(uid, message_id, notice="🗑 أُزيل المشرف")
    elif sub == "backup":
        send(uid, "⏳ جاري تجهيز النسخة…")
        threading.Thread(target=send_backup, args=(uid,), daemon=True).start()
    else:
        show_admin_home(uid, message_id)


# ═════════════════════════════ الموجّه ═════════════════════════════


def handle_update(upd: dict) -> None:
    try:
        if "message" in upd:
            handle_message(upd["message"])
        elif "callback_query" in upd:
            handle_callback(upd["callback_query"])
        elif "pre_checkout_query" in upd:
            handle_pre_checkout(upd["pre_checkout_query"])
    except ApiError as err:
        log.warning("api error in update: %s", err.desc)
    except Exception:
        log.exception("update failed")


RUN = True


def poll_forever() -> None:
    global RUN, API
    offset = setting_int("offset", 0)
    log.info("polling started (offset=%s)", offset)
    fails = 0
    last_conflict_note = 0.0
    while RUN:
        params: dict = {
            "timeout": 25,
            "allowed_updates": ["message", "callback_query", "pre_checkout_query"],
        }
        if offset:
            params["offset"] = offset
        try:
            updates = api().call("getUpdates", params, timeout=35, retries=2)
            fails = 0
        except ApiError as err:
            if err.code == 409:
                log.error("409 conflict — webhook or another instance is running")
                try:
                    api().call("deleteWebhook", {"drop_pending_updates": False}, timeout=15, retries=1)
                except Exception:
                    pass
                if time.time() - last_conflict_note > 1800:
                    last_conflict_note = time.time()
                    try:
                        send(
                            ADMIN_ID,
                            "⚠️ <b>تعارض 409</b>\n"
                            "في نسخة ثانية شغالة أو ويب هوك مفعّل. حاولت أحذف الويب هوك تلقائيًا — أوقف أي نسخة ثانية.",
                        )
                    except Exception:
                        pass
                time.sleep(5)
                continue
            fails += 1
            wait = min(2 * fails, 20)
            log.warning("getUpdates failed: %s (محاولة %s)", err.desc, fails)
            if fails in (6, 18):
                try:
                    API = Api(BOT_TOKEN)  # جلسة جديدة بعد انقطاع طويل
                    log.info("telegram session renewed")
                except Exception:
                    pass
            time.sleep(wait)
            continue
        except Exception:
            fails += 1
            log.exception("poll loop error (محاولة %s)", fails)
            if fails in (6, 18):
                try:
                    API = Api(BOT_TOKEN)
                except Exception:
                    pass
            time.sleep(min(2 * fails, 20))
            continue
        for upd in updates or []:
            try:
                offset = max(offset, int(upd["update_id"]) + 1)
            except (KeyError, ValueError):
                continue
            handle_update(upd)
        if updates:
            setting_set("offset", offset)


def setup_commands() -> None:
    cmds = [
        {"command": "start", "description": "بدء البوت"},
        {"command": "new", "description": "إنشاء أغنية"},
        {"command": "buy", "description": "شراء نقاط"},
        {"command": "invite", "description": "رابط الدعوة"},
        {"command": "points", "description": "رصيد النقاط"},
        {"command": "help", "description": "المساعدة"},
        {"command": "cancel", "description": "إلغاء"},
    ]
    try:
        api().call("setMyCommands", {"commands": cmds})
    except ApiError as err:
        log.info("setMyCommands: %s", err.desc)


def self_check() -> int:
    """فحص محلي سريع بدون شبكة."""
    init_db()
    print("db ok")
    print("users:", q1("SELECT COUNT(*) AS c FROM users")["c"])
    print("packages:", len(q("SELECT * FROM packages")))
    print("channels:", len(channels()))
    print("song price:", setting_int("song_price", 5), "| edit:", setting_int("edit_price", 2))
    print("maintenance:", maintenance_on(), "| invite:", invite_on())
    print("admin:", ADMIN_ID, "| token len:", len(BOT_TOKEN))
    return 0


def _boot_warm() -> None:
    """يجهّز حسابات المحرك عند الإقلاع حتى أول مستخدم ما ينتظر."""
    try:
        alive, created = warm_account_pool(target=ENGINE_POOL_TARGET, force=True)
        log.info("boot warm: صالح %s | أُنشئ %s", alive, created)
    except Exception as exc:
        log.warning("boot warm failed: %s", redact(str(exc))[:160])


def main() -> None:
    global API, BOT_USERNAME
    setup_logging()
    SONGS_DIR.mkdir(parents=True, exist_ok=True)
    init_db()
    _prune_engine_accounts()

    if not BOT_TOKEN or ":" not in BOT_TOKEN:
        sys.exit("التوكن غير صالح. حدّد BOT_TOKEN.")

    API = Api(BOT_TOKEN)
    try:
        try:
            API.call("deleteWebhook", {"drop_pending_updates": False}, timeout=20, retries=1)
            log.info("webhook cleared")
        except Exception:
            pass
        me = API.call("getMe")
        BOT_USERNAME = me.get("username") or ""
        setting_set("bot_username", BOT_USERNAME)
        log.info("bot @%s ready (id=%s, v%s)", BOT_USERNAME, me.get("id"), APP_VER)
    except ApiError as err:
        sys.exit(f"تعذّر الاتصال بتيليجرام: {err.desc}")

    setup_commands()
    cleanup_temp_dirs(0)
    cleanup_songs_dir(0)

    def stop(_sig, _frm) -> None:
        global RUN
        log.info("stopping…")
        RUN = False

    signal.signal(signal.SIGINT, stop)
    signal.signal(signal.SIGTERM, stop)

    # خدمة دائمة: صيانة + تجهيز حسابات تبدأ من أول ثانية
    start_maintenance()
    threading.Thread(target=_boot_warm, name="boot-warm", daemon=True).start()

    while RUN:
        try:
            poll_forever()
        except Exception:
            log.exception("poll loop crashed — restarting")
        if not RUN:
            break
        time.sleep(3)
    log.info("bye")


if __name__ == "__main__":
    if "--selfcheck" in sys.argv:
        sys.exit(self_check())
    main()
