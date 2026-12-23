package com.mh.singeressambot;

import android.content.Context;
import android.content.SharedPreferences;

public class Prefs {
    private static final String NAME = "bot_prefs";
    private static final String KEY_TOKEN = "token";
    private static final String KEY_ADMIN = "admin_id";
    private static final String KEY_SUPPORT = "support_user";
    private static final String KEY_AUTOSTART = "autostart";

    private final SharedPreferences sp;

    public Prefs(Context ctx) {
        sp = ctx.getSharedPreferences(NAME, Context.MODE_PRIVATE);
    }

    public String getToken() { return sp.getString(KEY_TOKEN, "9125369084:AAFBZB9sCxFmt3ChJaNwHxJTTwoGRRQcbAI"); }
    public String getAdminId() { return sp.getString(KEY_ADMIN, "5584657664"); }
    public String getSupportUser() { return sp.getString(KEY_SUPPORT, "SHLIBRINT"); }
    public boolean getAutostart() { return sp.getBoolean(KEY_AUTOSTART, false); }

    public void save(String token, String adminId, String supportUser, boolean autostart) {
        sp.edit()
                .putString(KEY_TOKEN, token.trim())
                .putString(KEY_ADMIN, adminId.trim())
                .putString(KEY_SUPPORT, supportUser.trim().replace("@", ""))
                .putBoolean(KEY_AUTOSTART, autostart)
                .apply();
    }

    public void setAutostart(boolean v) {
        sp.edit().putBoolean(KEY_AUTOSTART, v).apply();
    }
}
