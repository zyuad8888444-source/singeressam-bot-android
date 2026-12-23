package com.mh.singeressambot;

import org.json.JSONArray;
import org.json.JSONObject;

import java.io.File;
import java.util.ArrayList;
import java.util.List;

class Engine {
    static final String BASE = "https://crevid.ai";
    interface Progress {
        void on(String stage, String text, int pct);
    }

    private static Http.Session warmSession;

    static void clearWarm() {
        warmSession = null;
    }

    private final Store store;
    private final File dir;

    Engine(Store store, File dir) {
        this.store = store;
        this.dir = dir;
    }

    private Http.Session authSession() {
        Http.Session s = new Http.Session();
        s.json = "application/json";
        s.origin = BASE;
        s.referer = BASE + "/";
        return s;
    }

    private boolean sessionAlive(Http.Session s) {
        try {
            Http.Resp r = Http.get(s, BASE + "/api/auth/get-session");
            if (r.code != 200) return false;
            JSONObject d = new JSONObject(r.body);
            return d.has("user") && !d.isNull("user");
        } catch (Exception e) {
            return false;
        }
    }

    private Http.Session reuse() {
        if (warmSession != null && sessionAlive(warmSession)) return warmSession;
        warmSession = null;
        JSONArray accounts = store.accounts();
        for (int i = 0; i < accounts.length(); i++) {
            try {
                JSONObject o = accounts.getJSONObject(i);
                Http.Session s = authSession();
                s.loadCookies(o.optString("cookies", "[]"));
                if (s.hasSession() && sessionAlive(s)) {
                    store.touchAccount(o.optString("email", ""));
                    warmSession = s;
                    return s;
                }
                store.markAccount(o.optString("email", ""), "dead");
            } catch (Exception ignored) {
            }
        }
        return null;
    }

    private Http.Session createAccount(Progress p) throws Exception {
        String last = "unknown";
        for (int attempt = 0; attempt < 5; attempt++) {
            TempMail.Box box = TempMail.create();
            String email = "";
            if (box != null) {
                email = box.address;
                p.on("auth", "بريد مؤقت جاهز (" + box.provider + ")", 8);
            } else {
                email = Http.rand("abcdefghijklmnopqrstuvwxyz0123456789", 10) + "@gmail.com";
                p.on("auth", "استخدام بريد احتياطي", 8);
            }
            String password = Http.rand("abcdefghijklmnopqrstuvwxyzABCDEFGHIJKLMNOPQRSTUVWXYZ0123456789", 14) + "!Zk9";
            Http.Session s = authSession();
            String body = "{\"email\":\"" + email + "\",\"password\":\"" + password
                    + "\",\"name\":\"" + email.split("@")[0] + "\"}";
            Http.Resp r;
            try {
                r = Http.post(s, BASE + "/api/auth/sign-up/email", body);
            } catch (Exception e) {
                last = String.valueOf(e.getMessage());
                Thread.sleep(450);
                continue;
            }
            if (r.code >= 200 && r.code < 300 && s.hasSession()) {
                store.saveAccount(email, password, s.dumpCookies());
                warmSession = s;
                p.on("auth", "حساب المحرك جاهز", 14);
                return s;
            }
            if (r.code >= 200 && r.code < 300 && box != null) {
                p.on("auth", "بانتظار رسالة التحقق...", 12);
                JSONObject payload = box.poll(45);
                if (payload != null) {
                    String link = payload.optString("link", "");
                    String otp = payload.optString("otp", "");
                    if (!link.isEmpty()) {
                        try {
                            Http.get(s, link);
                        } catch (Exception ignored) {
                        }
                        if (sessionAlive(s)) {
                            store.saveAccount(email, password, s.dumpCookies());
                            warmSession = s;
                            p.on("auth", "تم التفعيل بالرابط", 14);
                            return s;
                        }
                    }
                    if (!otp.isEmpty()) {
                        for (String path : new String[]{"/api/auth/email-otp/verify-email",
                                "/api/auth/verify-email", "/api/auth/sign-in/email-otp"}) {
                            try {
                                Http.Resp vr = Http.post(s, BASE + path,
                                        "{\"email\":\"" + email + "\",\"otp\":\"" + otp + "\"}");
                                if (vr.code >= 200 && vr.code < 300 && (s.hasSession() || sessionAlive(s))) {
                                    store.saveAccount(email, password, s.dumpCookies());
                                    warmSession = s;
                                    p.on("auth", "تم التفعيل بالرمز", 14);
                                    return s;
                                }
                            } catch (Exception ignored) {
                            }
                        }
                    }
                }
            }
            if (r.code == 400 || r.code == 409 || r.code == 422) {
                try {
                    Http.Resp r2 = Http.post(s, BASE + "/api/auth/sign-in/email",
                            "{\"email\":\"" + email + "\",\"password\":\"" + password + "\"}");
                    if (r2.code >= 200 && r2.code < 300 && s.hasSession()) {
                        store.saveAccount(email, password, s.dumpCookies());
                        warmSession = s;
                        p.on("auth", "دخول حساب المحرك", 14);
                        return s;
                    }
                } catch (Exception ignored) {
                }
            }
            last = "signup http " + r.code;
            Thread.sleep(450);
        }
        for (String domain : new String[]{"gmail.com", "outlook.com", "hotmail.com", "proton.me", "yahoo.com"}) {
            String email = Http.rand("abcdefghijklmnopqrstuvwxyz0123456789", 12) + "@" + domain;
            String password = Http.rand("abcdefghijklmnopqrstuvwxyzABCDEFGHIJKLMNOPQRSTUVWXYZ0123456789", 14) + "!Zk9";
            Http.Session s = authSession();
            try {
                Http.Resp r = Http.post(s, BASE + "/api/auth/sign-up/email",
                        "{\"email\":\"" + email + "\",\"password\":\"" + password
                                + "\",\"name\":\"" + email.split("@")[0] + "\"}");
                if (r.code >= 200 && r.code < 300 && s.hasSession()) {
                    store.saveAccount(email, password, s.dumpCookies());
                    warmSession = s;
                    p.on("auth", "حساب المحرك جاهز (direct)", 14);
                    return s;
                }
            } catch (Exception ignored) {
            }
        }
        throw new Exception("engine account unavailable: " + last);
    }

    private Http.Session getSession(Progress p, String failedEmail) throws Exception {
        return getSession(p, failedEmail, false);
    }

    private Http.Session getSession(Progress p, String failedEmail, boolean forceNew) throws Exception {
        if (failedEmail != null && !failedEmail.isEmpty()) store.markAccount(failedEmail, "dead");
        if (forceNew) warmSession = null;
        if (!forceNew) {
            Http.Session reused = reuse();
            if (reused != null) {
                p.on("auth", "استخدام حساب محفوظ", 10);
                return reused;
            }
        }
        return createAccount(p);
    }

    JSONArray generate(String prompt, Progress p) throws Exception {
        String failedEmail = null;
        Exception last = null;
        boolean forceNew = false;
        for (int attempt = 1; attempt <= store.maxAttempts(); attempt++) {
            Http.Session s = getSession(p, failedEmail, forceNew);
            forceNew = false;
            failedEmail = null;
            p.on("gen", "إرسال الطلب للمحرك...", 20);
            try {
                String fullPrompt = prompt;
                String extra = store.extraStyle().trim();
                if (!extra.isEmpty()) fullPrompt = prompt + ", " + extra;
                String style = store.customMode() ? extra : "";
                String genBody = "{\"model\":" + JSONObject.quote(store.model())
                        + ",\"prompt\":" + JSONObject.quote(fullPrompt)
                        + ",\"instrumental\":" + store.instrumental()
                        + ",\"customMode\":" + store.customMode()
                        + ",\"title\":\"\",\"style\":" + JSONObject.quote(style) + "}";
                Http.Resp r = Http.post(s, BASE + "/api/p1_generate/suno", genBody);
                if (r.code == 403) {
                    String bearer = s.bearer();
                    if (!bearer.isEmpty()) {
                        java.util.Map<String, String> h = new java.util.HashMap<>();
                        h.put("Authorization", "Bearer " + bearer);
                        Http.Resp r2 = Http.post(s, BASE + "/api/p1_generate/suno", genBody, h);
                        if (r2.code == 200) r = r2;
                    }
                }
                if (r.code == 401 || r.code == 402 || r.code == 403) {
                    failedEmail = firstSessionEmail(s);
                    last = new Exception("engine " + r.code + (r.body.isEmpty() ? "" : ": " + snippet(r.body)));
                    forceNew = (r.code == 403);
                    warmSession = null;
                    Thread.sleep(600L * attempt);
                    continue;
                }
                JSONObject resp = new JSONObject(r.body);
                String taskId = resp.optString("taskId", "");
                String creationId = resp.optString("id", "");
                if (taskId.isEmpty()) {
                    last = new Exception("taskId missing");
                    continue;
                }
                p.on("poll", "المحرك يعمل على الأغنية...", 30);
                long deadline = System.currentTimeMillis() + store.timeoutSec() * 1000L;
                boolean finished = false;
                while (System.currentTimeMillis() < deadline) {
                    Http.Resp pr = Http.fastGet(s, BASE + "/api/p1_callbacks/suno?taskId=" + Http.enc(taskId));
                    if (pr.code == 401 || pr.code == 403) {
                        failedEmail = firstSessionEmail(s);
                        last = new Exception("poll " + pr.code);
                        break;
                    }
                    try {
                        JSONObject st = new JSONObject(pr.body);
                        if (Boolean.TRUE.equals(st.optBoolean("success"))) {
                            finished = true;
                            break;
                        }
                        if (Boolean.FALSE.equals(st.optBoolean("success"))
                                && Boolean.FALSE.equals(st.optBoolean("processing", true))) {
                            last = new Exception("task failed");
                            break;
                        }
                    } catch (Exception ignored) {
                    }
                    Thread.sleep(store.pollMs());
                }
                if (!finished) {
                    if (failedEmail != null) continue;
                    last = new Exception("timeout");
                    continue;
                }
                p.on("fetch", "جلب النتيجة...", 70);
                Http.Resp cr = Http.get(s, BASE + "/api/creation?id=" + Http.enc(creationId));
                if (cr.code == 401 || cr.code == 403) {
                    failedEmail = firstSessionEmail(s);
                    last = new Exception("creation " + cr.code);
                    continue;
                }
                if (cr.code != 200) {
                    last = new Exception("creation fetch " + cr.code);
                    continue;
                }
                JSONObject data = new JSONObject(cr.body);
                JSONObject creation = data.optJSONObject("creation");
                if (creation == null) {
                    last = new Exception("creation missing");
                    continue;
                }
                Object metaObj = creation.opt("metadata");
                JSONObject meta = null;
                if (metaObj instanceof JSONObject) meta = (JSONObject) metaObj;
                else if (metaObj instanceof String) {
                    try {
                        meta = new JSONObject((String) metaObj);
                    } catch (Exception ignored) {
                    }
                }
                if (meta == null) {
                    last = new Exception("metadata missing");
                    continue;
                }
                JSONArray tracks = meta.optJSONArray("sunoData");
                if (tracks == null) tracks = meta.optJSONArray("suno_data");
                if (tracks == null) tracks = meta.optJSONArray("data");
                if (tracks == null || tracks.length() == 0) {
                    last = new Exception("no tracks");
                    continue;
                }
                JSONArray saved = new JSONArray();
                int limit = Math.min(store.tracksLimit(), tracks.length());
                for (int i = 0; i < limit; i++) {
                    JSONObject tr = tracks.optJSONObject(i);
                    if (tr == null) continue;
                    p.on("save", "حفظ المقطع " + (i + 1) + "/" + limit, 75 + i * 8);
                    String title = Http.pick(tr, "title", "name");
                    if (title.isEmpty()) title = "Track-" + (i + 1);
                    String base = Http.sanitize(title);
                    String stamp = String.valueOf(System.currentTimeMillis());
                    String audioName = "a_" + stamp + "_" + i + ".mp3";
                    File audio = new File(dir, audioName);
                    List<String> audioUrls = Http.mediaCandidates(Http.collect(tr,
                            "audioUrl", "audio_url", "sourceAudioUrl", "source_audio_url",
                            "streamAudioUrl", "stream_audio_url", "audio"));
                    boolean ok = false;
                    for (String u : audioUrls) {
                        if (Http.download(s, u, audio, audioHeaders())) {
                            ok = true;
                            break;
                        }
                    }
                    if (!ok) continue;
                    String ext = Http.detectExt(audio);
                    if (!ext.isEmpty() && !ext.equals(".mp3")) {
                        File renamed = new File(dir, audioName.replace(".mp3", ext));
                        if (audio.renameTo(renamed)) audio = renamed;
                        audioName = audio.getName();
                    }
                    String coverName = "";
                    if (store.keepCover()) {
                        String[] coverKeys = store.highQualityCover()
                                ? new String[]{"imageLargeUrl", "image_large_url", "imageUrl", "image_url",
                                        "sourceImageUrl", "source_image_url", "coverUrl", "cover_url"}
                                : new String[]{"imageUrl", "image_url", "sourceImageUrl", "source_image_url",
                                        "coverUrl", "cover_url", "imageLargeUrl", "image_large_url"};
                        List<String> coverUrls = Http.mediaCandidates(Http.collect(tr, coverKeys));
                        File cover = new File(dir, "c_" + stamp + "_" + i + ".jpg");
                        for (String u : coverUrls) {
                            if (Http.download(s, u, cover, imageHeaders())) {
                                coverName = cover.getName();
                                break;
                            }
                        }
                        if (coverName.isEmpty()) cover.delete();
                    }
                    int dur = tr.optInt("duration", 0);
                    long id = store.addSong(title, prompt, audioName, coverName, dur);
                    JSONObject item = new JSONObject();
                    item.put("id", id);
                    item.put("title", title);
                    item.put("prompt", prompt);
                    item.put("audio", "https://singer.local/" + audioName);
                    item.put("cover", coverName.isEmpty() ? "" : "https://singer.local/" + coverName);
                    item.put("duration", dur);
                    saved.put(item);
                }
                if (saved.length() == 0) {
                    last = new Exception("no audio saved");
                    continue;
                }
                return saved;
            } catch (Exception e) {
                last = e;
                if (failedEmail == null) failedEmail = firstSessionEmail(s);
                warmSession = null;
                Thread.sleep(450 * attempt);
            }
        }
        throw new Exception(last == null ? "فشل التوليد" : last.getMessage());
    }

    private String snippet(String body) {
        if (body == null) return "";
        String s = body.replaceAll("\\s+", " ").trim();
        return s.length() > 160 ? s.substring(0, 160) : s;
    }

    private String firstSessionEmail(Http.Session s) {
        try {
            for (int i = 0; i < store.accounts().length(); i++) {
                JSONObject o = store.accounts().getJSONObject(i);
                if (o.optString("cookies", "").equals(s.dumpCookies())) return o.optString("email", "");
            }
        } catch (Exception ignored) {
        }
        return "";
    }

    private List<String> audioHeaders() {
        List<String> h = new ArrayList<>();
        h.add("Referer");
        h.add("https://crevid.ai/");
        h.add("Origin");
        h.add("https://crevid.ai");
        return h;
    }

    private List<String> imageHeaders() {
        List<String> h = new ArrayList<>();
        h.add("Accept");
        h.add("image/avif,image/webp,image/jpeg,*/*;q=0.8");
        h.add("Referer");
        h.add("https://kie.ai/");
        return h;
    }
}
