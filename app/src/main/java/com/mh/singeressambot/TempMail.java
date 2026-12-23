package com.mh.singeressambot;

import org.json.JSONArray;
import org.json.JSONObject;

import java.util.ArrayList;
import java.util.Collections;
import java.util.HashMap;
import java.util.HashSet;
import java.util.List;
import java.util.Map;
import java.util.Set;
import java.util.concurrent.Callable;
import java.util.regex.Matcher;
import java.util.regex.Pattern;

class TempMail {
    interface Poller {
        JSONObject poll() throws Exception;
    }

    static class Box {
        String provider = "base";
        String address = "";
        Poller poller;
        final Set<String> seen = new HashSet<>();

        JSONObject poll(int timeoutSec) {
            long deadline = System.currentTimeMillis() + timeoutSec * 1000L;
            while (System.currentTimeMillis() < deadline) {
                try {
                    if (poller != null) {
                        JSONObject found = poller.poll();
                        if (found != null) return found;
                    }
                } catch (Exception ignored) {
                }
                try {
                    Thread.sleep(3500);
                } catch (InterruptedException e) {
                    return null;
                }
            }
            return null;
        }
    }

    static Http.Session mailSession() {
        Http.Session s = new Http.Session();
        s.json = "application/json, text/plain, */*";
        return s;
    }

    static JSONObject extractVerify(String text) {
        if (text == null || text.trim().isEmpty()) return null;
        String raw = Http.htmlUnescape(text);
        Matcher m = Pattern.compile("https?://[^\\s\"'<>]+").matcher(raw);
        List<String> links = new ArrayList<>();
        while (m.find()) {
            String u = m.group().replaceAll("[\\).,;]>\"']+$", "");
            String low = u.toLowerCase();
            if (low.contains("verify") || low.contains("magic") || low.contains("signin")
                    || low.contains("sign-in") || low.contains("login") || low.contains("callback")
                    || low.contains("token") || low.contains("confirm") || low.contains("auth")) {
                links.add(u);
            }
        }
        Collections.sort(links, (a, b) -> {
            int pa = a.toLowerCase().contains("crevid") ? 0 : 1;
            int pb = b.toLowerCase().contains("crevid") ? 0 : 1;
            if (pa != pb) return Integer.compare(pa, pb);
            return Integer.compare(a.length(), b.length());
        });
        if (!links.isEmpty()) {
            JSONObject o = new JSONObject();
            try {
                o.put("link", links.get(0));
                JSONArray arr = new JSONArray();
                for (int i = 0; i < Math.min(5, links.size()); i++) arr.put(links.get(i));
                o.put("links", arr);
            } catch (Exception ignored) {
            }
            return o;
        }
        String clean = raw.replaceAll("<[^>]+>", " ");
        Matcher om = Pattern.compile("(?<!\\d)(\\d{6})(?!\\d)").matcher(clean);
        if (om.find()) {
            JSONObject o = new JSONObject();
            try {
                o.put("otp", om.group(1));
            } catch (Exception ignored) {
            }
            return o;
        }
        return null;
    }

    static Box oneSec() throws Exception {
        Http.Session s = mailSession();
        Http.Resp r = Http.get(s, "https://www.1secmail.com/api/v1/?action=genRandomMailbox&count=1");
        if (r.code != 200) throw new Exception("1secmail " + r.code);
        JSONArray a = new JSONArray(r.body);
        if (a.length() == 0) throw new Exception("1secmail empty");
        String email = a.getString(0).trim();
        int at = email.indexOf('@');
        if (at <= 0) throw new Exception("1secmail bad");
        final String login = email.substring(0, at);
        final String domain = email.substring(at + 1);
        Box b = new Box();
        b.provider = "1secmail";
        b.address = email;
        b.poller = () -> {
            Http.Session ms = mailSession();
            Http.Resp mr = Http.get(ms, "https://www.1secmail.com/api/v1/?action=getMessages&login="
                    + Http.enc(login) + "&domain=" + Http.enc(domain));
            if (mr.code != 200) return null;
            JSONArray msgs = new JSONArray(mr.body);
            for (int i = 0; i < msgs.length(); i++) {
                String mid = msgs.getJSONObject(i).optString("id", "");
                if (mid.isEmpty() || b.seen.contains(mid)) continue;
                b.seen.add(mid);
                Http.Resp rr = Http.get(ms, "https://www.1secmail.com/api/v1/?action=readMessage&login="
                        + Http.enc(login) + "&domain=" + Http.enc(domain) + "&id=" + Http.enc(mid));
                if (rr.code != 200) continue;
                JSONObject data = new JSONObject(rr.body);
                String body = data.optString("subject", "") + "\n" + data.optString("textBody", "")
                        + "\n" + data.optString("htmlBody", "") + "\n" + data.optString("body", "");
                JSONObject payload = extractVerify(body);
                if (payload != null) return payload;
            }
            return null;
        };
        return b;
    }

    static Box mailTmLike(String baseUrl, String name) throws Exception {
        final String base = baseUrl.replaceAll("/+$", "");
        Http.Session s = mailSession();
        s.json = "application/json";
        Http.Resp dom = Http.get(s, base + "/domains");
        if (dom.code != 200) throw new Exception(name + " domains " + dom.code);
        JSONObject dj = new JSONObject(dom.body);
        JSONArray members = dj.optJSONArray("hydra:member");
        if (members == null) members = dj.optJSONArray("domains");
        String domain = "";
        if (members != null) {
            for (int i = 0; i < members.length(); i++) {
                JSONObject d = members.getJSONObject(i);
                if (Boolean.FALSE.equals(d.optBoolean("isActive", true))) continue;
                if (d.optString("domain", "").isEmpty()) continue;
                domain = d.getString("domain");
                break;
            }
        }
        if (domain.isEmpty()) throw new Exception(name + " no domain");
        final String address = Http.rand("abcdefghijklmnopqrstuvwxyz0123456789", 12) + "@" + domain;
        final String password = Http.rand("abcdefghijklmnopqrstuvwxyzABCDEFGHIJKLMNOPQRSTUVWXYZ0123456789", 14) + "A1!";
        Http.post(s, base + "/accounts", "{\"address\":\"" + address + "\",\"password\":\"" + password + "\"}");
        Http.Resp tok = Http.post(s, base + "/token", "{\"address\":\"" + address + "\",\"password\":\"" + password + "\"}");
        if (tok.code != 200) throw new Exception(name + " token " + tok.code);
        final String token = new JSONObject(tok.body).optString("token", "");
        if (token.isEmpty()) throw new Exception(name + " no token");
        Box b = new Box();
        b.provider = name;
        b.address = address;
        b.poller = () -> {
            Http.Session ms = mailSession();
            Map<String, String> h = new HashMap<>();
            h.put("Authorization", "Bearer " + token);
            Http.Resp r = Http.req(ms, "GET", base + "/messages", null, h, 12000, 25000, true);
            if (r.code != 200) return null;
            JSONObject data = new JSONObject(r.body);
            JSONArray msgs = data.optJSONArray("hydra:member");
            if (msgs == null) msgs = data.optJSONArray("messages");
            if (msgs == null) return null;
            for (int i = 0; i < msgs.length(); i++) {
                JSONObject m = msgs.getJSONObject(i);
                String mid = m.optString("id", m.optString("@id", ""));
                if (mid.isEmpty() || b.seen.contains(mid)) continue;
                b.seen.add(mid);
                String id = mid.contains("/") ? mid.substring(mid.lastIndexOf('/') + 1) : mid;
                Http.Resp rr = Http.req(ms, "GET", base + "/messages/" + id, null, h, 12000, 25000, true);
                if (rr.code != 200) continue;
                JSONObject msg = new JSONObject(rr.body);
                StringBuilder parts = new StringBuilder();
                appendField(parts, msg, "subject");
                appendField(parts, msg, "intro");
                appendField(parts, msg, "text");
                appendField(parts, msg, "html");
                JSONObject payload = extractVerify(parts.toString());
                if (payload != null) return payload;
            }
            return null;
        };
        return b;
    }

    static Box guerrilla() throws Exception {
        Http.Session s = mailSession();
        Http.Resp r = Http.get(s, "https://api.guerrillamail.com/ajax.php?f=get_email_address");
        if (r.code != 200) throw new Exception("guerrilla " + r.code);
        JSONObject d = new JSONObject(r.body);
        String addr = d.optString("email_addr", "");
        final String sid = d.optString("sid_token", "");
        if (!addr.contains("@")) throw new Exception("guerrilla no address");
        Box b = new Box();
        b.provider = "guerrillamail";
        b.address = addr;
        b.poller = () -> {
            Http.Session ms = mailSession();
            Http.Resp cr = Http.get(ms, "https://api.guerrillamail.com/ajax.php?f=check_email&seq=0&sid_token="
                    + Http.enc(sid));
            if (cr.code != 200) return null;
            JSONArray list = new JSONObject(cr.body).optJSONArray("list");
            if (list == null) return null;
            for (int i = 0; i < list.length(); i++) {
                String mid = list.getJSONObject(i).optString("mail_id", "");
                if (mid.isEmpty() || b.seen.contains(mid)) continue;
                b.seen.add(mid);
                Http.Resp rr = Http.get(ms, "https://api.guerrillamail.com/ajax.php?f=fetch_email&email_id="
                        + Http.enc(mid) + "&sid_token=" + Http.enc(sid));
                if (rr.code != 200) continue;
                JSONObject msg = new JSONObject(rr.body);
                String body = msg.optString("mail_subject", "") + "\n" + msg.optString("mail_body", "")
                        + "\n" + msg.optString("mail_excerpt", "");
                JSONObject payload = extractVerify(body);
                if (payload != null) return payload;
            }
            return null;
        };
        return b;
    }

    static Box tempMailLol() throws Exception {
        Http.Session s = mailSession();
        Http.Resp r = Http.get(s, "https://api.tempmail.lol/generate");
        if (r.code != 200) throw new Exception("tempmail.lol " + r.code);
        JSONObject d = new JSONObject(r.body);
        String addr = d.optString("address", "");
        final String token = d.optString("token", "");
        if (!addr.contains("@") || token.isEmpty()) throw new Exception("tempmail.lol invalid");
        Box b = new Box();
        b.provider = "tempmail.lol";
        b.address = addr;
        b.poller = () -> {
            Http.Resp rr = Http.get(mailSession(), "https://api.tempmail.lol/auth/" + Http.enc(token));
            if (rr.code != 200) return null;
            JSONArray emails = new JSONObject(rr.body).optJSONArray("email");
            if (emails == null) return null;
            for (int i = 0; i < emails.length(); i++) {
                JSONObject m = emails.getJSONObject(i);
                String mid = m.optString("id", m.optString("subject", "")) + "|" + m.optString("from", "");
                if (b.seen.contains(mid)) continue;
                b.seen.add(mid);
                String body = m.optString("subject", "") + "\n" + m.optString("body", "") + "\n" + m.optString("html", "");
                JSONObject payload = extractVerify(body);
                if (payload != null) return payload;
            }
            return null;
        };
        return b;
    }

    static Box create() {
        List<Callable<Box>> providers = new ArrayList<>();
        providers.add(TempMail::oneSec);
        providers.add(() -> mailTmLike("https://api.mail.tm", "mail.tm"));
        providers.add(() -> mailTmLike("https://api.mail.gw", "mail.gw"));
        providers.add(TempMail::guerrilla);
        providers.add(TempMail::tempMailLol);
        List<Integer> order = new ArrayList<>();
        for (int i = 0; i < providers.size(); i++) order.add(i);
        Collections.shuffle(order);
        for (int idx : order) {
            try {
                return providers.get(idx).call();
            } catch (Exception ignored) {
            }
        }
        return null;
    }

    private static void appendField(StringBuilder sb, JSONObject o, String key) {
        try {
            if (o.isNull(key)) return;
            Object v = o.get(key);
            if (v instanceof JSONArray) {
                JSONArray a = (JSONArray) v;
                for (int i = 0; i < a.length(); i++) sb.append(a.optString(i)).append('\n');
            } else {
                sb.append(String.valueOf(v)).append('\n');
            }
        } catch (Exception ignored) {
        }
    }
}
