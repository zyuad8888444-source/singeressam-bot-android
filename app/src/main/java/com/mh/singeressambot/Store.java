package com.mh.singeressambot;

import android.content.ContentValues;
import android.content.Context;
import android.database.Cursor;
import android.database.sqlite.SQLiteDatabase;
import android.database.sqlite.SQLiteOpenHelper;
import android.os.Environment;

import org.json.JSONArray;
import org.json.JSONObject;

import java.io.File;
import java.util.ArrayList;
import java.util.List;

class Store extends SQLiteOpenHelper {
    private static final String DB = "singer.db";
    private static final int VER = 1;

    private final Context appCtx;

    Store(Context ctx) {
        super(ctx, DB, null, VER);
        this.appCtx = ctx.getApplicationContext();
    }

    @Override
    public void onCreate(SQLiteDatabase db) {
        db.execSQL("CREATE TABLE songs (id INTEGER PRIMARY KEY AUTOINCREMENT, title TEXT, prompt TEXT, "
                + "audio TEXT, cover TEXT, duration INTEGER DEFAULT 0, created TEXT)");
        db.execSQL("CREATE TABLE engine_accounts (id INTEGER PRIMARY KEY AUTOINCREMENT, email TEXT UNIQUE, "
                + "password TEXT, cookies TEXT, status TEXT DEFAULT 'ok', last_ok TEXT)");
        db.execSQL("CREATE TABLE settings (key TEXT PRIMARY KEY, value TEXT)");
    }

    @Override
    public void onUpgrade(SQLiteDatabase db, int oldV, int newV) {
    }

    File songsDir() {
        File f = appCtx.getExternalFilesDir(Environment.DIRECTORY_MUSIC);
        if (f == null) f = new File(appCtx.getFilesDir(), "songs");
        if (!f.exists()) f.mkdirs();
        return f;
    }

    String getSetting(String key, String def) {
        SQLiteDatabase db = getReadableDatabase();
        try (Cursor c = db.rawQuery("SELECT value FROM settings WHERE key=?", new String[]{key})) {
            if (c.moveToFirst()) return c.getString(0);
        }
        return def;
    }

    void setSetting(String key, String value) {
        SQLiteDatabase db = getWritableDatabase();
        ContentValues cv = new ContentValues();
        cv.put("key", key);
        cv.put("value", value);
        db.insertWithOnConflict("settings", null, cv, SQLiteDatabase.CONFLICT_REPLACE);
    }

    int tracksLimit() {
        try {
            int v = Integer.parseInt(getSetting("tracks_limit", "2"));
            return Math.max(1, Math.min(4, v));
        } catch (Exception e) {
            return 2;
        }
    }

    boolean keepCover() {
        return !"0".equals(getSetting("keep_cover", "1"));
    }

    Object[] nextAccount() {
        SQLiteDatabase db = getReadableDatabase();
        try (Cursor c = db.rawQuery("SELECT id,email,password,cookies FROM engine_accounts WHERE status='ok' ORDER BY last_ok DESC", null)) {
            if (c.moveToFirst()) {
                return new Object[]{c.getLong(0), c.getString(1), c.getString(2), c.getString(3)};
            }
        }
        return null;
    }

    JSONArray accounts() {
        JSONArray arr = new JSONArray();
        SQLiteDatabase db = getReadableDatabase();
        try (Cursor c = db.rawQuery("SELECT email,password,cookies FROM engine_accounts WHERE status='ok' ORDER BY last_ok DESC LIMIT 8", null)) {
            while (c.moveToNext()) {
                JSONObject o = new JSONObject();
                try {
                    o.put("email", c.getString(0));
                    o.put("password", c.getString(1));
                    o.put("cookies", c.getString(2));
                    arr.put(o);
                } catch (Exception ignored) {
                }
            }
        }
        return arr;
    }

    void saveAccount(String email, String password, String cookies) {
        SQLiteDatabase db = getWritableDatabase();
        String now = String.valueOf(System.currentTimeMillis());
        ContentValues cv = new ContentValues();
        cv.put("email", email);
        cv.put("password", password);
        cv.put("cookies", cookies);
        cv.put("status", "ok");
        cv.put("last_ok", now);
        db.insertWithOnConflict("engine_accounts", null, cv, SQLiteDatabase.CONFLICT_REPLACE);
        db.execSQL("DELETE FROM engine_accounts WHERE id NOT IN (SELECT id FROM engine_accounts ORDER BY last_ok DESC LIMIT 8)");
    }

    void clearAccounts() {
        getWritableDatabase().execSQL("DELETE FROM engine_accounts");
    }

    void markAccount(String email, String status) {
        SQLiteDatabase db = getWritableDatabase();
        ContentValues cv = new ContentValues();
        cv.put("status", status);
        db.update("engine_accounts", cv, "email=?", new String[]{email});
    }

    void touchAccount(String email) {
        SQLiteDatabase db = getWritableDatabase();
        ContentValues cv = new ContentValues();
        cv.put("last_ok", String.valueOf(System.currentTimeMillis()));
        db.update("engine_accounts", cv, "email=?", new String[]{email});
    }


    int pollMs() {
        String v = getSetting("poll_ms", "1200");
        try {
            int n = Integer.parseInt(v);
            return Math.max(500, Math.min(5000, n));
        } catch (Exception e) {
            return 1200;
        }
    }

    int timeoutSec() {
        String v = getSetting("timeout_sec", "300");
        try {
            int n = Integer.parseInt(v);
            return Math.max(60, Math.min(900, n));
        } catch (Exception e) {
            return 300;
        }
    }

    int maxAttempts() {
        String v = getSetting("max_attempts", "3");
        try {
            int n = Integer.parseInt(v);
            return Math.max(1, Math.min(6, n));
        } catch (Exception e) {
            return 3;
        }
    }

    String model() {
        String v = getSetting("model", "V4");
        return v.isEmpty() ? "V4" : v;
    }

    boolean instrumental() {
        return "1".equals(getSetting("instrumental", "0"));
    }

    boolean customMode() {
        return "1".equals(getSetting("custom_mode", "0"));
    }

    boolean autoPlay() {
        return !"0".equals(getSetting("auto_play", "1"));
    }

    boolean highQualityCover() {
        return "1".equals(getSetting("hq_cover", "0"));
    }

    String extraStyle() {
        return getSetting("extra_style", "");
    }

    int songCount() {
        SQLiteDatabase db = getReadableDatabase();
        try (Cursor c = db.rawQuery("SELECT COUNT(*) FROM songs", null)) {
            if (c.moveToFirst()) return c.getInt(0);
        }
        return 0;
    }

    long totalBytes() {
        long total = 0;
        File[] files = songsDir().listFiles();
        if (files != null) for (File f : files) if (f.isFile()) total += f.length();
        return total;
    }

    String songAudioFile(long id) {
        SQLiteDatabase db = getReadableDatabase();
        try (Cursor c = db.rawQuery("SELECT audio FROM songs WHERE id=?", new String[]{String.valueOf(id)})) {
            if (c.moveToFirst()) return c.getString(0);
        }
        return "";
    }

    String songTitle(long id) {
        SQLiteDatabase db = getReadableDatabase();
        try (Cursor c = db.rawQuery("SELECT title FROM songs WHERE id=?", new String[]{String.valueOf(id)})) {
            if (c.moveToFirst()) return c.getString(0);
        }
        return "song";
    }

    long addSong(String title, String prompt, String audio, String cover, int duration) {
        SQLiteDatabase db = getWritableDatabase();
        ContentValues cv = new ContentValues();
        cv.put("title", title);
        cv.put("prompt", prompt);
        cv.put("audio", audio);
        cv.put("cover", cover);
        cv.put("duration", duration);
        cv.put("created", String.valueOf(System.currentTimeMillis()));
        return db.insert("songs", null, cv);
    }

    JSONArray songs() {
        JSONArray arr = new JSONArray();
        SQLiteDatabase db = getReadableDatabase();
        try (Cursor c = db.rawQuery("SELECT id,title,prompt,audio,cover,duration FROM songs ORDER BY id DESC", null)) {
            while (c.moveToNext()) {
                JSONObject o = new JSONObject();
                try {
                    o.put("id", c.getLong(0));
                    o.put("title", c.getString(1));
                    o.put("prompt", c.getString(2));
                    o.put("audio", "https://singer.local/" + c.getString(3));
                    String cover = c.getString(4);
                    o.put("cover", cover != null && !cover.isEmpty() ? "https://singer.local/" + cover : "");
                    o.put("duration", c.getInt(5));
                    arr.put(o);
                } catch (Exception ignored) {
                }
            }
        }
        return arr;
    }

    boolean deleteSong(long id) {
        SQLiteDatabase db = getWritableDatabase();
        String a = null, c = null;
        try (Cursor cur = db.rawQuery("SELECT audio,cover FROM songs WHERE id=?", new String[]{String.valueOf(id)})) {
            if (cur.moveToFirst()) {
                a = cur.getString(0);
                c = cur.getString(1);
            }
        }
        if (a != null) new File(songsDir(), a).delete();
        if (c != null && !c.isEmpty()) new File(songsDir(), c).delete();
        return db.delete("songs", "id=?", new String[]{String.valueOf(id)}) > 0;
    }

    void clearSongs() {
        SQLiteDatabase db = getWritableDatabase();
        try (Cursor cur = db.rawQuery("SELECT audio,cover FROM songs", null)) {
            while (cur.moveToNext()) {
                String a = cur.getString(0);
                String c = cur.getString(1);
                if (a != null) new File(songsDir(), a).delete();
                if (c != null && !c.isEmpty()) new File(songsDir(), c).delete();
            }
        }
        db.execSQL("DELETE FROM songs");
    }
}
