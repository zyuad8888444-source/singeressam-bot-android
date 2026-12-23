package com.mh.singeressambot;

import android.annotation.SuppressLint;
import android.graphics.Color;
import android.os.Bundle;
import android.webkit.JavascriptInterface;
import android.webkit.WebResourceResponse;
import android.webkit.WebSettings;
import android.webkit.WebView;
import android.webkit.WebViewClient;

import androidx.appcompat.app.AppCompatActivity;

import org.json.JSONArray;
import org.json.JSONObject;

import java.io.ByteArrayInputStream;
import java.io.File;
import java.io.FileInputStream;
import java.util.HashMap;
import java.util.Map;

public class MainActivity extends AppCompatActivity {
    private WebView web;
    private Store store;
    private Engine engine;
    private File mediaDir;

    @SuppressLint("SetJavaScriptEnabled")
    @Override
    protected void onCreate(Bundle savedInstanceState) {
        super.onCreate(savedInstanceState);
        getWindow().setStatusBarColor(Color.parseColor("#0f1115"));
        getWindow().setNavigationBarColor(Color.parseColor("#0f1115"));

        store = new Store(this);
        mediaDir = store.songsDir();
        engine = new Engine(store, mediaDir);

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
            public WebResourceResponse shouldInterceptRequest(WebView v, String url) {
                if (url == null || !url.startsWith("https://singer.local/")) return super.shouldInterceptRequest(v, url);
                String name = url.substring("https://singer.local/".length());
                int q = name.indexOf('?');
                if (q > 0) name = name.substring(0, q);
                if (name.contains("/") || name.contains("..")) return errorResponse();
                File f = new File(mediaDir, name);
                if (!f.exists() || !f.isFile()) return errorResponse();
                try {
                    String mime = name.endsWith(".mp3") || name.endsWith(".m4a") ? "audio/mpeg"
                            : name.endsWith(".jpg") || name.endsWith(".jpeg") ? "image/jpeg"
                            : name.endsWith(".png") ? "image/png"
                            : name.endsWith(".webp") ? "image/webp" : "application/octet-stream";
                    Map<String, String> headers = new HashMap<>();
                    headers.put("Accept-Ranges", "bytes");
                    headers.put("Cache-Control", "public, max-age=86400");
                    headers.put("Access-Control-Allow-Origin", "*");
                    return new WebResourceResponse(mime, null, 200, "OK", headers, new FileInputStream(f));
                } catch (Exception e) {
                    return errorResponse();
                }
            }

            @Override
            public boolean shouldOverrideUrlLoading(WebView v, String url) {
                return !url.startsWith("file://") && !url.startsWith("https://singer.local/");
            }
        });

        web.addJavascriptInterface(new Bridge(), "App");
        web.loadUrl("file:///android_asset/index.html");
    }

    private WebResourceResponse errorResponse() {
        return new WebResourceResponse("text/plain", "UTF-8", 404, "Not Found",
                new HashMap<>(), new ByteArrayInputStream(new byte[0]));
    }

    @Override
    public void onBackPressed() {
        finish();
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

    class Bridge {
        @JavascriptInterface
        public void generate(String prompt) {
            final String p = prompt == null ? "" : prompt.trim();
            if (p.length() < 3) {
                js("window.onError && window.onError('اكتب وصف أطول للأغنية')");
                return;
            }
            new Thread(() -> {
                try {
                    JSONArray songs = engine.generate(p, (stage, text, pct) ->
                            js("window.onProgress && window.onProgress(" + q(stage) + "," + q(text) + "," + pct + ")"));
                    js("window.onDone && window.onDone(" + songs.toString() + ")");
                } catch (Exception e) {
                    js("window.onError && window.onError(" + q(e.getMessage() == null ? "فشل التوليد" : e.getMessage()) + ")");
                }
            }, "gen").start();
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
        public int tracksLimit() {
            return store.tracksLimit();
        }

        @JavascriptInterface
        public void setTracksLimit(int v) {
            store.setSetting("tracks_limit", String.valueOf(Math.max(1, Math.min(4, v))));
        }

        @JavascriptInterface
        public boolean keepCover() {
            return store.keepCover();
        }

        @JavascriptInterface
        public void setKeepCover(boolean v) {
            store.setSetting("keep_cover", v ? "1" : "0");
        }
    }
}
