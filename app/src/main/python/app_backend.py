import os, json, time, uuid, threading, traceback, sqlite3, hashlib, secrets, mimetypes
from pathlib import Path
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from urllib.parse import urlparse, parse_qs

# Reuse generation/storage logic by importing bot module after env is set by android_runner/MainActivity.
import SingerEssamBot as bot

# Disable Telegram side effects inside the Android app.
bot.send = lambda *a, **k: None
bot.answer_cb = lambda *a, **k: None
bot.edit = lambda *a, **k: False
try:
    bot.API = None
except Exception:
    pass

HOST = "127.0.0.1"
PORT = 8765
JOBS = {}
JOBS_LOCK = threading.Lock()
ADMIN_PIN = os.environ.get("APP_ADMIN_PIN", "1234")

def j(data, status=200):
    body = json.dumps(data, ensure_ascii=False).encode("utf-8")
    return status, {"Content-Type": "application/json; charset=utf-8", "Content-Length": str(len(body))}, body

def read_json(handler):
    n = int(handler.headers.get("Content-Length") or 0)
    raw = handler.rfile.read(n) if n else b"{}"
    try:
        return json.loads(raw.decode("utf-8") or "{}")
    except Exception:
        return {}

def uid_from(headers):
    # single-device app but support multiple local profiles by X-User-Id
    v = (headers.get("X-User-Id") or "1").strip()
    return int(v) if v.isdigit() and int(v) > 0 else 1

def ensure_local_user(uid, name="مستخدم"):
    bot.ensure_user({"id": uid, "first_name": name, "username": f"user{uid}"})
    row = bot.get_user(uid)
    return dict(row) if row else {"user_id": uid}

def job_set(job_id, **kw):
    with JOBS_LOCK:
        JOBS.setdefault(job_id, {}).update(kw)
        JOBS[job_id]["updated_at"] = time.time()

def job_get(job_id):
    with JOBS_LOCK:
        return dict(JOBS.get(job_id) or {})

def run_generation(job_id, uid, prompt):
    job_set(job_id, status="running", progress="بدء التوليد...", error="", tracks=[])
    tag = uuid.uuid4().hex[:10]
    def logf(stage, msg):
        job_set(job_id, progress=f"{stage}: {msg}")
    try:
        price = bot.setting_int("song_price", 5)
        if not bot.spend_points(uid, price, "app_song", notify=False):
            job_set(job_id, status="error", error=f"رصيدك غير كافٍ. السعر {price} نقطة.")
            return
        job_set(job_id, progress="جاري إنشاء الأغنية...", price=price)
        tracks = bot.generate_song(prompt, tag, logf)
        saved = []
        for idx, tr in enumerate(tracks, 1):
            title = str(tr.get("title") or f"Track {idx}")
            audio_src = str(tr.get("audio") or "")
            cover_src = str(tr.get("cover") or "")
            if not audio_src or not os.path.exists(audio_src):
                continue
            bot.SONGS_DIR.mkdir(parents=True, exist_ok=True)
            ext = Path(audio_src).suffix or ".mp3"
            dest = bot.SONGS_DIR / f"app_{uid}_{tag}_{idx}{ext}"
            try:
                os.replace(audio_src, str(dest))
            except Exception:
                import shutil
                shutil.copy2(audio_src, dest)
            cover_dest = ""
            if cover_src and os.path.exists(cover_src):
                cd = bot.SONGS_DIR / f"app_{uid}_{tag}_{idx}.jpg"
                try:
                    os.replace(cover_src, str(cd))
                except Exception:
                    import shutil
                    shutil.copy2(cover_src, cd)
                cover_dest = str(cd)
            bot.x("INSERT INTO songs(user_id,title,prompt,audio_path,cover_path,file_id,cover_file_id,status,created_at) VALUES(?,?,?,?,?,?,?,'done',?)",
                  (uid, title[:80], prompt[:1000], str(dest), cover_dest, "", "", bot.utcnow()))
            row = bot.q1("SELECT last_insert_rowid() AS id")
            sid = int(row["id"]) if row else 0
            saved.append({"id": sid, "title": title, "audio_url": f"/api/song/{sid}/audio", "cover_url": f"/api/song/{sid}/cover" if cover_dest else ""})
        if not saved:
            bot.add_points(uid, price, "refund", notify=False)
            job_set(job_id, status="error", error="تعذّر حفظ الأغنية. تم إرجاع النقاط.")
            return
        bot.x("UPDATE users SET songs = songs + ? WHERE user_id=?", (len(saved), uid))
        job_set(job_id, status="done", progress="تم", tracks=saved)
    except Exception as e:
        try:
            bot.add_points(uid, bot.setting_int("song_price", 5), "refund", notify=False)
        except Exception:
            pass
        job_set(job_id, status="error", error=str(e)[:300], trace=traceback.format_exc()[-1000:])

class Handler(BaseHTTPRequestHandler):
    server_version = "SingerEssamApp/1.0"

    def log_message(self, fmt, *args):
        return

    def _send(self, status, headers, body):
        self.send_response(status)
        for k,v in headers.items():
            self.send_header(k,v)
        self.end_headers()
        self.wfile.write(body)

    def _json(self, data, status=200):
        self._send(*j(data,status))

    def _read_json(self):
        return read_json(self)

    def do_OPTIONS(self):
        self._send(204, {"Access-Control-Allow-Origin":"*","Access-Control-Allow-Headers":"Content-Type,X-User-Id,X-Admin-Pin","Access-Control-Allow-Methods":"GET,POST,OPTIONS"}, b"")

    def do_GET(self):
        p = urlparse(self.path)
        path = p.path
        qs = parse_qs(p.query)
        if path == "/" or path == "/index.html":
            return self.serve_index()
        if path == "/api/status":
            return self._json({"ok":True, "app":"SingerEssam Android", "version": bot.APP_VER})
        uid = uid_from(self.headers)
        ensure_local_user(uid)
        if path == "/api/me":
            u = dict(bot.get_user(uid) or {})
            pts = "unlimited" if bot.is_admin(uid) else int(u.get("points") or 0)
            return self._json({"ok":True, "user":{"id":uid,"name":u.get("first_name") or "مستخدم","points":pts,"songs":int(u.get("songs") or 0),"invited":int(u.get("invited_count") or 0)}, "settings":{"song_price":bot.setting_int("song_price",5),"edit_price":bot.setting_int("edit_price",2),"transfer_enabled":bool(bot.setting_int("transfer_enabled",1)),"transfer_min":bot.setting_int("transfer_min",5),"transfer_fee_pct":bot.setting_int("transfer_fee_pct",0)}})
        if path == "/api/library":
            rows = bot.q("SELECT id,title,prompt,created_at,cover_path FROM songs WHERE user_id=? ORDER BY id DESC LIMIT 200", (uid,))
            items = []
            for r in rows:
                rr=dict(r)
                items.append({"id":rr["id"],"title":rr["title"],"prompt":(rr["prompt"] or "")[:300],"created_at":rr["created_at"],"audio_url":f"/api/song/{rr['id']}/audio","cover_url":f"/api/song/{rr['id']}/cover" if rr.get('cover_path') else ""})
            return self._json({"ok":True,"items":items})
        if path.startswith("/api/song/") and path.endswith("/audio"):
            sid = int(path.split("/")[3]) if len(path.split("/"))>3 else 0
            row = bot.q1("SELECT * FROM songs WHERE id=? AND user_id=?", (sid, uid))
            if not row: return self._json({"ok":False,"error":"not found"},404)
            ap = row["audio_path"]
            if not ap or not os.path.exists(ap): return self._json({"ok":False,"error":"file missing"},404)
            data = Path(ap).read_bytes()
            ctype = mimetypes.guess_type(ap)[0] or "audio/mpeg"
            return self._send(200, {"Content-Type":ctype,"Content-Length":str(len(data)),"Accept-Ranges":"bytes"}, data)
        if path.startswith("/api/song/") and path.endswith("/cover"):
            sid = int(path.split("/")[3]) if len(path.split("/"))>3 else 0
            row = bot.q1("SELECT * FROM songs WHERE id=? AND user_id=?", (sid, uid))
            if not row or not row["cover_path"] or not os.path.exists(row["cover_path"]): return self._json({"ok":False,"error":"no cover"},404)
            data = Path(row["cover_path"]).read_bytes()
            return self._send(200, {"Content-Type":"image/jpeg","Content-Length":str(len(data))}, data)
        if path.startswith("/api/job/"):
            jid = path.split("/")[-1]
            return self._json({"ok":True,"job":job_get(jid)})
        return self._json({"ok":False,"error":"not found"},404)

    def do_POST(self):
        p = urlparse(self.path)
        path = p.path
        uid = uid_from(self.headers)
        ensure_local_user(uid)
        body = self._read_json()
        if path == "/api/create_song":
            prompt = (body.get("prompt") or "").strip()
            if len(prompt) < 5:
                return self._json({"ok":False,"error":"اكتب وصف أطول للأغنية."},400)
            price = bot.setting_int("song_price",5)
            bal = bot.points_of(uid)
            if not bot.is_admin(uid) and bal < price:
                return self._json({"ok":False,"error":f"رصيدك غير كافٍ ({bal}/{price})."},400)
            jid = uuid.uuid4().hex[:12]
            job_set(jid, status="queued", progress="في الانتظار...", prompt=prompt, uid=uid)
            threading.Thread(target=run_generation, args=(jid, uid, prompt), daemon=True).start()
            return self._json({"ok":True,"job_id":jid})
        if path == "/api/transfer":
            target = int(body.get("target") or 0)
            amount = int(body.get("amount") or 0)
            ensure_local_user(target, f"مستخدم {target}")
            ok,msg = bot.transfer_points(uid, target, amount)
            return self._json({"ok":ok,"message":msg, "balance":bot.points_of(uid)})
        if path == "/api/admin/login":
            pin = str(body.get("pin") or "")
            return self._json({"ok": pin == ADMIN_PIN})
        if path == "/api/admin/add_points":
            if str(self.headers.get("X-Admin-Pin") or "") != ADMIN_PIN:
                return self._json({"ok":False,"error":"unauthorized"},401)
            target = int(body.get("target") or 0); amount = int(body.get("amount") or 0)
            ensure_local_user(target, f"مستخدم {target}")
            bot.add_points(target, amount, "admin_add", notify=False)
            return self._json({"ok":True,"balance":bot.points_of(target)})
        if path == "/api/admin/settings":
            if str(self.headers.get("X-Admin-Pin") or "") != ADMIN_PIN:
                return self._json({"ok":False,"error":"unauthorized"},401)
            for k in ["song_price","edit_price","transfer_enabled","transfer_min","transfer_fee_pct","tracks_limit","keep_cover","welcome_bonus"]:
                if k in body: bot.setting_set(k, int(body[k]))
            return self._json({"ok":True})
        if path == "/api/profile":
            name = str(body.get("name") or "مستخدم")[:40]
            bot.ensure_user({"id":uid,"first_name":name,"username":f"user{uid}"})
            bot.x("UPDATE users SET first_name=? WHERE user_id=?", (name, uid))
            return self._json({"ok":True})
        return self._json({"ok":False,"error":"not found"},404)

    def serve_index(self):
        p = Path(__file__).resolve().parent / "webapp" / "index.html"
        if not p.exists():
            # fallback to assets path when packaged
            p = Path(__file__).resolve().parent / "index.html"
        data = p.read_bytes() if p.exists() else b"<h1>Missing index.html</h1>"
        self._send(200, {"Content-Type":"text/html; charset=utf-8","Content-Length":str(len(data))}, data)

def run_server():
    bot.init_db()
    bot.ensure_user({"id":1,"first_name":"المستخدم","username":"user1"})
    # give welcome points if zero and configured
    u = bot.get_user(1)
    if u and int(u["points"]) == 0:
        wb = bot.setting_int("welcome_bonus", 10)
        bot.x("UPDATE users SET points=? WHERE user_id=1 AND points=0", (max(10, wb),))
    server = ThreadingHTTPServer((HOST, PORT), Handler)
    print(f"Serving on http://{HOST}:{PORT}")
    server.serve_forever()

if __name__ == "__main__":
    run_server()
