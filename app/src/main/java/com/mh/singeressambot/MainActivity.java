package com.mh.singeressambot;

import android.annotation.SuppressLint;
import android.app.Activity;
import android.content.BroadcastReceiver;
import android.content.ContentValues;
import android.content.Context;
import android.content.Intent;
import android.content.IntentFilter;
import android.graphics.Color;
import android.net.Uri;
import android.os.Build;
import android.os.Bundle;
import android.os.Environment;
import android.provider.MediaStore;
import android.webkit.JavascriptInterface;
import android.webkit.WebResourceRequest;
import android.webkit.WebResourceResponse;
import android.webkit.WebSettings;
import android.webkit.WebView;
import android.webkit.WebViewClient;

import org.json.JSONArray;
import org.json.JSONObject;

import java.io.ByteArrayInputStream;
import java.io.File;
import java.io.FileInputStream;
import java.io.InputStream;
import java.util.HashMap;
import java.util.Map;

public class MainActivity extends Activity {
    private WebView web;
    private Store store;
    private File mediaDir;

    @SuppressLint("SetJavaScriptEnabled")
    @Override
    protected void onCreate(Bundle savedInstanceState) {
        super.onCreate(savedInstanceState);
        getWindow().setStatusBarColor(Color.parseColor("#0b0a14"));
        getWindow().setNavigationBarColor(Color.parseColor("#0b0a14"));

        store = new Store(this);
        mediaDir = store.songsDir();

        web = new WebView(this);
        setContentView(web);
        WebSettings ws = web.getSettings();
        ws.setJavaScriptEnabled(true);
        ws.setDomStorageEnabled(true);
        ws.setAllowFileAccess(true);
        ws.setMediaPlaybackRequiresUserGesture(false);
        ws.setCacheMode(WebSettings.LOAD_NO_CACHE);

        web.setWebViewClient(new WebViewClient() {
            @Override
            public WebResourceResponse shouldInterceptRequest(WebView v, WebResourceRequest req) {
                if (req == null || req.getUrl() == null) return super.shouldInterceptRequest(v, req);
                return serve(req.getUrl().toString(), req.getRequestHeaders());
            }

            @Override
            public WebResourceResponse shouldInterceptRequest(WebView v, String url) {
                return serve(url, null);
            }

            @Override
            public boolean shouldOverrideUrlLoading(WebView v, WebResourceRequest req) {
                Uri u = req.getUrl();
                if (u == null) return true;
                String s = u.toString();
                return !s.startsWith("file://") && !s.startsWith("https://singer.local/");
            }
        });

        web.addJavascriptInterface(new Bridge(), "App");
        web.loadUrl("file:///android_asset/index.html");

        if (Build.VERSION.SDK_INT >= 33) {
            try {
                if (checkSelfPermission("android.permission.POST_NOTIFICATIONS")
                        != android.content.pm.PackageManager.PERMISSION_GRANTED) {
                    requestPermissions(new String[]{"android.permission.POST_NOTIFICATIONS"}, 101);
                }
            } catch (Exception ignored) {
            }
        }
    }

    private final BroadcastReceiver genReceiver = new BroadcastReceiver() {
        @Override
        public void onReceive(Context ctx, Intent intent) {
            String action = intent.getAction();
            String text = intent.getStringExtra("text");
            int pct = intent.getIntExtra("pct", 0);
            if (GenerationService.ACT_PROGRESS.equals(action)) {
                js("window.onProgress && window.onProgress(" + q(intent.getStringExtra("stage"))
                        + "," + q(text) + "," + pct + ")");
            } else if (GenerationService.ACT_DONE.equals(action)) {
                js("window.onDone && window.onDone(" + intent.getStringExtra("songs") + ")");
            } else if (GenerationService.ACT_ERROR.equals(action)) {
                js("window.onError && window.onError(" + q(text) + ")");
            }
        }
    };

    @Override
    protected void onResume() {
        super.onResume();
        IntentFilter f = new IntentFilter();
        f.addAction(GenerationService.ACT_PROGRESS);
        f.addAction(GenerationService.ACT_DONE);
        f.addAction(GenerationService.ACT_ERROR);
        try {
            if (Build.VERSION.SDK_INT >= 33) registerReceiver(genReceiver, f, Context.RECEIVER_NOT_EXPORTED);
            else registerReceiver(genReceiver, f);
        } catch (Exception ignored) {
        }
        js("window.onState && window.onState(" + stateJson() + ")");
    }

    @Override
    protected void onPause() {
        try {
            unregisterReceiver(genReceiver);
        } catch (Exception ignored) {
        }
        super.onPause();
    }

    private String stateJson() {
        try {
            JSONObject o = new JSONObject();
            o.put("running", GenerationService.running);
            o.put("stage", GenerationService.lastStage);
            o.put("text", GenerationService.lastText);
            o.put("pct", GenerationService.lastPct);
            o.put("songs", GenerationService.lastSongs);
            o.put("error", GenerationService.lastError);
            return o.toString();
        } catch (Exception e) {
            return "{}";
        }
    }

    private WebResourceResponse serve(String url, Map<String, String> reqHeaders) {
        if (url == null || !url.startsWith("https://singer.local/")) return null;
        String name = url.substring("https://singer.local/".length());
        int q = name.indexOf('?');
        if (q > 0) name = name.substring(0, q);
        if (name.contains("/") || name.contains("..")) return errorResponse();
        File f = new File(mediaDir, name);
        if (!f.exists() || !f.isFile()) return errorResponse();
        try {
            String mime = name.endsWith(".mp3") || name.endsWith(".m4a") ? "audio/mpeg"
                    : name.endsWith(".wav") ? "audio/wav"
                    : name.endsWith(".flac") ? "audio/flac"
                    : name.endsWith(".jpg") || name.endsWith(".jpeg") ? "image/jpeg"
                    : name.endsWith(".png") ? "image/png"
                    : name.endsWith(".webp") ? "image/webp" : "application/octet-stream";
            Map<String, String> headers = new HashMap<>();
            headers.put("Accept-Ranges", "bytes");
            headers.put("Cache-Control", "public, max-age=86400");
            headers.put("Access-Control-Allow-Origin", "*");

            long size = f.length();
            String range = reqHeaders == null ? null : reqHeaders.get("Range");
            if (range != null && range.startsWith("bytes=")) {
                String spec = range.substring(6);
                int dash = spec.indexOf('-');
                if (dash > 0) {
                    long start;
                    long end;
                    try {
                        start = Long.parseLong(spec.substring(0, dash).trim());
                        String endPart = spec.substring(dash + 1).trim();
                        end = endPart.isEmpty() ? size - 1 : Long.parseLong(endPart);
                    } catch (Exception e) {
                        start = 0;
                        end = size - 1;
                    }
                    if (start < 0) start = 0;
                    if (end >= size) end = size - 1;
                    if (start > end || start >= size) {
                        headers.put("Content-Range", "bytes */" + size);
                        return new WebResourceResponse(mime, null, 416, "Range Not Satisfiable",
                                headers, new ByteArrayInputStream(new byte[0]));
                    }
                    int len = (int) (end - start + 1);
                    headers.put("Content-Range", "bytes " + start + "-" + end + "/" + size);
                    headers.put("Content-Length", String.valueOf(len));
                    InputStream in = new FileInputStream(f);
                    long skip = in.skip(start);
                    while (skip < start) {
                        long s2 = in.skip(start - skip);
                        if (s2 <= 0) break;
                        skip += s2;
                    }
                    ByteArrayOutputStreamLimited bo = new ByteArrayOutputStreamLimited(len);
                    byte[] buf = new byte[16384];
                    int n;
                    while (len > 0 && (n = in.read(buf, 0, Math.min(buf.length, len))) != -1) {
                        bo.write(buf, 0, n);
                        len -= n;
                    }
                    in.close();
                    return new WebResourceResponse(mime, null, 206, "Partial Content",
                            headers, new ByteArrayInputStream(bo.toByteArray()));
                }
            }
            headers.put("Content-Length", String.valueOf(size));
            return new WebResourceResponse(mime, null, 200, "OK", headers, new FileInputStream(f));
        } catch (Exception e) {
            return errorResponse();
        }
    }

    private static class ByteArrayOutputStreamLimited extends java.io.ByteArrayOutputStream {
        ByteArrayOutputStreamLimited(int size) {
            super(size);
        }
    }

    private WebResourceResponse errorResponse() {
        return new WebResourceResponse("text/plain", "UTF-8", 404, "Not Found",
                new HashMap<>(), new ByteArrayInputStream(new byte[0]));
    }

    @Override
    public void onBackPressed() {
        js("window.onBack && window.onBack()");
    }

    @Override
    public void finish() {
        super.finish();
    }

    private void js(String code) {
        runOnUiThread(() -> web.evaluateJavascript(code, null));
    }

    private String q(String s) {
        try {
            return JSONObject.quote(s == null ? "" : s);
        } catch (Exception e) {
            return "\"\"";
        }
    }

    private Uri fileUri(String name) {
        return Uri.parse("content://com.mh.singeressambot.files/" + Uri.encode(name));
    }

    class Bridge {
        @JavascriptInterface
        public void generate(String prompt) {
            final String p = prompt == null ? "" : prompt.trim();
            if (p.length() < 3) {
                js("window.onError && window.onError('اكتب وصف أطول للأغنية')");
                return;
            }
            Intent svc = new Intent(MainActivity.this, GenerationService.class);
            svc.putExtra("prompt", p);
            try {
                if (Build.VERSION.SDK_INT >= 26) startForegroundService(svc);
                else startService(svc);
            } catch (Exception e) {
                js("window.onError && window.onError(" + q("تعذر تشغيل التوليد: " + e.getMessage()) + ")");
                return;
            }
            js("window.onStarted && window.onStarted()");
        }

        @JavascriptInterface
        public String state() {
            return stateJson();
        }

        @JavascriptInterface
        public void resetAccounts() {
            store.clearAccounts();
            Engine.clearWarm();
        }

        @JavascriptInterface
        public String songs() {
            return store.songs().toString();
        }

        @JavascriptInterface
        public boolean deleteSong(long id) {
            return store.deleteSong(id);
        }

        @JavascriptInterface
        public void clearSongs() {
            store.clearSongs();
        }

        @JavascriptInterface
        public void finish() {
            runOnUiThread(MainActivity.this::finish);
        }

        @JavascriptInterface
        public String settings() {
            try {
                JSONObject o = new JSONObject();
                o.put("tracks_limit", store.tracksLimit());
                o.put("keep_cover", store.keepCover());
                o.put("poll_ms", store.pollMs());
                o.put("timeout_sec", store.timeoutSec());
                o.put("max_attempts", store.maxAttempts());
                o.put("model", store.model());
                o.put("instrumental", store.instrumental());
                o.put("custom_mode", store.customMode());
                o.put("auto_play", store.autoPlay());
                o.put("hq_cover", store.highQualityCover());
                o.put("extra_style", store.extraStyle());
                o.put("song_count", store.songCount());
                o.put("total_bytes", store.totalBytes());
                return o.toString();
            } catch (Exception e) {
                return "{}";
            }
        }

        @JavascriptInterface
        public void setSetting(String key, String value) {
            if (key == null) return;
            store.setSetting(key, value == null ? "" : value);
        }

        @JavascriptInterface
        public void shareSong(long id) {
            String name = store.songAudioFile(id);
            if (name == null || name.isEmpty() || !new File(mediaDir, name).exists()) {
                js("window.onToast && window.onToast('الملف غير موجود')");
                return;
            }
            try {
                Intent it = new Intent(Intent.ACTION_SEND);
                it.setType("audio/mpeg");
                it.putExtra(Intent.EXTRA_STREAM, fileUri(name));
                it.putExtra(Intent.EXTRA_SUBJECT, store.songTitle(id));
                it.addFlags(Intent.FLAG_GRANT_READ_URI_PERMISSION);
                startActivity(Intent.createChooser(it, "مشاركة الأغنية"));
            } catch (Exception e) {
                js("window.onToast && window.onToast(" + q("تعذرت المشاركة: " + e.getMessage()) + ")");
            }
        }

        @JavascriptInterface
        public void downloadSong(long id) {
            String name = store.songAudioFile(id);
            if (name == null || name.isEmpty() || !new File(mediaDir, name).exists()) {
                js("window.onToast && window.onToast('الملف غير موجود')");
                return;
            }
            File src = new File(mediaDir, name);
            String outName = Http.sanitize(store.songTitle(id)) + ".mp3";
            try {
                if (Build.VERSION.SDK_INT >= 29) {
                    ContentValues cv = new ContentValues();
                    cv.put(MediaStore.Downloads.DISPLAY_NAME, outName);
                    cv.put(MediaStore.Downloads.MIME_TYPE, "audio/mpeg");
                    cv.put(MediaStore.Downloads.RELATIVE_PATH, Environment.DIRECTORY_DOWNLOADS + "/SingerEssam");
                    cv.put(MediaStore.Downloads.IS_PENDING, 1);
                    Uri uri = getContentResolver().insert(MediaStore.Downloads.EXTERNAL_CONTENT_URI, cv);
                    if (uri != null) {
                        try (InputStream in = new FileInputStream(src);
                             android.os.ParcelFileDescriptor pfd = getContentResolver().openFileDescriptor(uri, "w");
                             java.io.FileOutputStream out = new java.io.FileOutputStream(pfd.getFileDescriptor())) {
                            byte[] buf = new byte[32768];
                            int n;
                            while ((n = in.read(buf)) != -1) out.write(buf, 0, n);
                        }
                        cv.clear();
                        cv.put(MediaStore.Downloads.IS_PENDING, 0);
                        getContentResolver().update(uri, cv, null, null);
                    }
                } else {
                    File dir = new File(Environment.getExternalStoragePublicDirectory(Environment.DIRECTORY_DOWNLOADS), "SingerEssam");
                    dir.mkdirs();
                    try (InputStream in = new FileInputStream(src);
                         java.io.FileOutputStream out = new java.io.FileOutputStream(new File(dir, outName))) {
                        byte[] buf = new byte[32768];
                        int n;
                        while ((n = in.read(buf)) != -1) out.write(buf, 0, n);
                    }
                }
                js("window.onToast && window.onToast('تم الحفظ في التنزيلات')");
            } catch (Exception e) {
                js("window.onToast && window.onToast(" + q("تعذر الحفظ: " + e.getMessage()) + ")");
            }
        }
    }
}
