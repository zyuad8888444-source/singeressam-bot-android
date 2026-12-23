package com.mh.singeressambot;

import java.io.ByteArrayOutputStream;
import java.io.File;
import java.io.FileOutputStream;
import java.io.InputStream;
import java.io.OutputStream;
import java.net.HttpURLConnection;
import java.net.URL;
import java.net.URLEncoder;
import java.nio.charset.StandardCharsets;
import java.util.ArrayList;
import java.util.Collections;
import java.util.LinkedHashMap;
import java.util.List;
import java.util.Map;
import java.util.Random;

class Http {
    static final String UA = "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/124.0.0.0 Safari/537.36";

    static class Resp {
        int code;
        String body = "";
        byte[] bytes = new byte[0];
        Map<String, List<String>> headers = new LinkedHashMap<>();

        String header(String name) {
            for (Map.Entry<String, List<String>> e : headers.entrySet()) {
                if (e.getKey() != null && e.getKey().equalsIgnoreCase(name)) {
                    List<String> v = e.getValue();
                    return v == null || v.isEmpty() ? "" : v.get(0);
                }
            }
            return "";
        }
    }

    static class Session {
        final Map<String, String> cookies = new LinkedHashMap<>();
        String json = "";
        String origin = "";
        String referer = "";

        void loadCookies(String blob) {
            try {
                org.json.JSONArray a = new org.json.JSONArray(blob == null ? "[]" : blob);
                for (int i = 0; i < a.length(); i++) {
                    org.json.JSONObject o = a.getJSONObject(i);
                    cookies.put(o.getString("name"), o.getString("value"));
                }
            } catch (Exception ignored) {
            }
        }

        String dumpCookies() {
            org.json.JSONArray a = new org.json.JSONArray();
            try {
                for (Map.Entry<String, String> e : cookies.entrySet()) {
                    org.json.JSONObject o = new org.json.JSONObject();
                    o.put("name", e.getKey());
                    o.put("value", e.getValue());
                    a.put(o);
                }
            } catch (Exception ignored) {
            }
            return a.toString();
        }

        boolean hasSession() {
            return cookies.containsKey("better-auth.session_token") || cookies.containsKey("better-auth.session_data");
        }

        String bearer() {
            String tok = cookies.get("better-auth.session_token");
            if (tok == null || tok.isEmpty()) return "";
            int dot = tok.indexOf('.');
            return dot > 0 ? tok.substring(0, dot) : tok;
        }

        void capture(Resp r) {
            List<String> set = r.headers.get("Set-Cookie");
            if (set == null) {
                for (Map.Entry<String, List<String>> e : r.headers.entrySet()) {
                    if (e.getKey() != null && e.getKey().equalsIgnoreCase("Set-Cookie")) set = e.getValue();
                }
            }
            if (set == null) return;
            for (String raw : set) {
                String[] parts = raw.split(";");
                if (parts.length == 0) continue;
                String kv = parts[0].trim();
                int eq = kv.indexOf('=');
                if (eq <= 0) continue;
                String name = kv.substring(0, eq).trim();
                String val = kv.substring(eq + 1).trim();
                if (val.isEmpty() || "deleted".equalsIgnoreCase(val)) cookies.remove(name);
                else cookies.put(name, val);
            }
        }

        String cookieHeader() {
            StringBuilder sb = new StringBuilder();
            for (Map.Entry<String, String> e : cookies.entrySet()) {
                if (sb.length() > 0) sb.append("; ");
                sb.append(e.getKey()).append('=').append(e.getValue());
            }
            return sb.toString();
        }
    }

    static Resp req(Session s, String method, String url, String jsonBody, Map<String, String> extra,
                    int connectMs, int readMs, boolean follow) throws Exception {
        String cur = url;
        int redirects = 0;
        while (true) {
            HttpURLConnection c = (HttpURLConnection) new URL(cur).openConnection();
            c.setInstanceFollowRedirects(false);
            c.setConnectTimeout(connectMs);
            c.setReadTimeout(readMs);
            c.setRequestMethod(method);
            c.setRequestProperty("User-Agent", UA);
            c.setRequestProperty("Accept", "application/json, text/plain, */*");
            c.setRequestProperty("Accept-Language", "en-US,en;q=0.9,ar;q=0.8");
            c.setRequestProperty("Sec-Fetch-Site", "same-origin");
            c.setRequestProperty("Sec-Fetch-Mode", "cors");
            c.setRequestProperty("Sec-Fetch-Dest", "empty");
            c.setRequestProperty("X-Requested-With", "XMLHttpRequest");
            if (s != null) {
                if (!s.json.isEmpty()) c.setRequestProperty("Content-Type", s.json);
                if (!s.origin.isEmpty()) c.setRequestProperty("Origin", s.origin);
                if (!s.referer.isEmpty()) c.setRequestProperty("Referer", s.referer);
                String ck = s.cookieHeader();
                if (!ck.isEmpty()) c.setRequestProperty("Cookie", ck);
            }
            if (extra != null) for (Map.Entry<String, String> e : extra.entrySet()) c.setRequestProperty(e.getKey(), e.getValue());
            byte[] payload = null;
            if (jsonBody != null) {
                payload = jsonBody.getBytes(StandardCharsets.UTF_8);
                c.setDoOutput(true);
                c.setFixedLengthStreamingMode(payload.length);
            }
            c.connect();
            if (payload != null) {
                try (OutputStream os = c.getOutputStream()) {
                    os.write(payload);
                }
            }
            Resp r = new Resp();
            r.code = c.getResponseCode();
            r.headers = c.getHeaderFields() == null ? new LinkedHashMap<>() : c.getHeaderFields();
            InputStream in = r.code >= 400 ? c.getErrorStream() : c.getInputStream();
            if (in != null) {
                try {
                    r.bytes = readAll(in);
                    r.body = new String(r.bytes, StandardCharsets.UTF_8);
                } catch (Exception ignored) {
                }
                in.close();
            }
            if (s != null) s.capture(r);
            c.disconnect();
            if (follow && (r.code == 301 || r.code == 302 || r.code == 303 || r.code == 307 || r.code == 308)) {
                String loc = r.header("Location");
                if (loc == null || loc.isEmpty() || redirects++ > 6) return r;
                if (loc.startsWith("/")) {
                    URL base = new URL(cur);
                    loc = base.getProtocol() + "://" + base.getHost() + (base.getPort() > 0 ? ":" + base.getPort() : "") + loc;
                } else if (!loc.startsWith("http")) {
                    return r;
                }
                if (r.code == 303 || (r.code == 302 && "POST".equals(method))) method = "GET";
                if (r.code == 303) jsonBody = null;
                cur = loc;
                continue;
            }
            return r;
        }
    }

    static Resp get(Session s, String url) throws Exception {
        return req(s, "GET", url, null, null, 10000, 30000, true);
    }

    static Resp fastGet(Session s, String url) throws Exception {
        return req(s, "GET", url, null, null, 6000, 12000, true);
    }

    static Resp post(Session s, String url, String jsonBody) throws Exception {
        return req(s, "POST", url, jsonBody, null, 15000, 60000, true);
    }

    static Resp post(Session s, String url, String jsonBody, Map<String, String> extra) throws Exception {
        return req(s, "POST", url, jsonBody, extra, 15000, 60000, true);
    }

    static byte[] readAll(InputStream in) throws Exception {
        ByteArrayOutputStream bo = new ByteArrayOutputStream();
        byte[] buf = new byte[16384];
        int n;
        while ((n = in.read(buf)) != -1) bo.write(buf, 0, n);
        return bo.toByteArray();
    }

    static String enc(String s) throws Exception {
        return URLEncoder.encode(s, "UTF-8");
    }

    static String rand(String alphabet, int n) {
        Random r = new Random();
        StringBuilder sb = new StringBuilder();
        for (int i = 0; i < n; i++) sb.append(alphabet.charAt(r.nextInt(alphabet.length())));
        return sb.toString();
    }

    static String htmlUnescape(String s) {
        if (s == null) return "";
        return s.replace("&amp;", "&").replace("&quot;", "\"").replace("&#39;", "'")
                .replace("&lt;", "<").replace("&gt;", ">");
    }

    static boolean download(Session s, String url, File dest, List<String> headerPairs) {
        try {
            HttpURLConnection c = (HttpURLConnection) new URL(url).openConnection();
            c.setInstanceFollowRedirects(true);
            c.setConnectTimeout(15000);
            c.setReadTimeout(180000);
            c.setRequestProperty("User-Agent", UA);
            c.setRequestProperty("Accept", "audio/mpeg,audio/*,image/avif,image/webp,image/jpeg,*/*;q=0.8");
            if (headerPairs != null) for (int i = 0; i + 1 < headerPairs.size(); i += 2) c.setRequestProperty(headerPairs.get(i), headerPairs.get(i + 1));
            c.connect();
            int code = c.getResponseCode();
            String ctype = c.getContentType() == null ? "" : c.getContentType().toLowerCase();
            if (code != 200) {
                c.disconnect();
                return false;
            }
            if (ctype.startsWith("text/html") && !url.toLowerCase().endsWith(".jpg")
                    && !url.toLowerCase().endsWith(".jpeg") && !url.toLowerCase().endsWith(".png")
                    && !url.toLowerCase().endsWith(".webp")) {
                c.disconnect();
                return false;
            }
            File part = new File(dest.getParentFile(), dest.getName() + ".part");
            try (InputStream in = c.getInputStream(); FileOutputStream fo = new FileOutputStream(part)) {
                byte[] buf = new byte[32768];
                int n;
                while ((n = in.read(buf)) != -1) fo.write(buf, 0, n);
            }
            c.disconnect();
            if (part.length() < 1024) {
                part.delete();
                return false;
            }
            if (ctype.startsWith("text/html")) {
                byte[] head = new byte[Math.min(64, (int) part.length())];
                try (InputStream in = new java.io.FileInputStream(part)) {
                    in.read(head);
                }
                String t = new String(head, StandardCharsets.UTF_8).trim().toLowerCase();
                if (t.startsWith("<") || t.startsWith("{") || t.startsWith("[")) {
                    part.delete();
                    return false;
                }
            }
            if (!part.renameTo(dest)) {
                part.delete();
                return false;
            }
            return true;
        } catch (Exception e) {
            return false;
        }
    }

    static String detectExt(File f) {
        try (InputStream in = new java.io.FileInputStream(f)) {
            byte[] h = new byte[64];
            int n = in.read(h);
            if (n < 4) return "";
            byte[] b = new byte[n];
            System.arraycopy(h, 0, b, 0, n);
            String s = new String(b, StandardCharsets.UTF_8).trim().toLowerCase();
            if (s.startsWith("<") || s.startsWith("{") || s.startsWith("[")) return "";
            if (starts(b, "ID3".getBytes())) return ".mp3";
            if (starts(b, "fLaC".getBytes())) return ".flac";
            if (starts(b, "RIFF".getBytes())) return ".wav";
            if (b.length >= 12 && starts(new byte[]{b[4], b[5], b[6], b[7]}, "ftyp".getBytes())) return ".m4a";
            if (b[0] == (byte) 0xff && (b[1] == (byte) 0xfb || b[1] == (byte) 0xf3 || b[1] == (byte) 0xf2
                    || b[1] == (byte) 0xfa || b[1] == (byte) 0xe3)) return ".mp3";
            return "";
        } catch (Exception e) {
            return "";
        }
    }

    static boolean starts(byte[] a, byte[] pre) {
        if (a.length < pre.length) return false;
        for (int i = 0; i < pre.length; i++) if (a[i] != pre[i]) return false;
        return true;
    }

    static String sanitize(String name) {
        if (name == null) return "track";
        name = name.replaceAll("[\\\\/*?:\"<>|]", "").trim().replaceAll("\\s+", "-").replaceAll("-{2,}", "-");
        name = name.replaceAll("^[\\-.]|[\\-.]$", "");
        if (name.isEmpty()) name = "track";
        return name.substring(0, Math.min(60, name.length()));
    }

    static List<String> collect(org.json.JSONObject o, String... keys) {
        List<String> out = new ArrayList<>();
        for (String k : keys) {
            try {
                if (o.isNull(k)) continue;
                Object v = o.get(k);
                if (v instanceof String && !((String) v).trim().isEmpty()) out.add(((String) v).trim());
                else if (v instanceof Number) out.add(String.valueOf(v));
            } catch (Exception ignored) {
            }
        }
        return out;
    }

    static String pick(org.json.JSONObject o, String... keys) {
        List<String> v = collect(o, keys);
        return v.isEmpty() ? "" : v.get(0);
    }

    static final String[] MEDIA_BASES = {
            "https://crevid.ai/",
            "https://www.crevid.ai/",
            "https://musicfile.kie.ai/",
            "https://tempfile.aiquickdraw.com/",
            "https://cdn.kie.ai/"
    };
    static final String AUDIO_BASE = "https://tempfile.aiquickdraw.com/r/";
    static final String IMAGE_BASE = "https://musicfile.kie.ai/";
    static final String STREAM_BASE = "https://audiostream.kie.ai/stream/";

    static List<String> mediaCandidates(List<String> values) {
        List<String> abs = new ArrayList<>();
        List<String> rel = new ArrayList<>();
        for (String raw : values) {
            if (raw == null) continue;
            String v = raw.trim();
            if (v.isEmpty()) continue;
            if (v.startsWith("//")) abs.add("https:" + v);
            else if (v.startsWith("http")) abs.add(v);
            else {
                String clean = v.replaceFirst("^/+", "");
                String name = clean.contains("/") ? clean.substring(clean.lastIndexOf('/') + 1) : clean;
                rel.add(AUDIO_BASE + name);
                rel.add(IMAGE_BASE + name);
                rel.add(STREAM_BASE + name);
                rel.add(IMAGE_BASE + clean);
                for (String b : MEDIA_BASES) rel.add(b + clean);
            }
        }
        List<String> out = new ArrayList<>();
        java.util.Set<String> seen = new java.util.HashSet<>();
        for (String u : abs) if (u.contains("://") && seen.add(u)) out.add(u);
        for (String u : rel) if (u.contains("://") && seen.add(u)) out.add(u);
        return out;
    }
}
