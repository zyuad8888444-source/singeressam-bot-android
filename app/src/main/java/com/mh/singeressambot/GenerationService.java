package com.mh.singeressambot;

import android.app.Notification;
import android.app.NotificationChannel;
import android.app.NotificationManager;
import android.app.PendingIntent;
import android.app.Service;
import android.content.Context;
import android.content.Intent;
import android.content.pm.ServiceInfo;
import android.os.Build;
import android.os.IBinder;

import org.json.JSONArray;

import java.io.File;

public class GenerationService extends Service {
    public static final String ACT_PROGRESS = "com.mh.singeressambot.PROGRESS";
    public static final String ACT_DONE = "com.mh.singeressambot.DONE";
    public static final String ACT_ERROR = "com.mh.singeressambot.ERROR";

    public static volatile boolean running = false;
    public static volatile String lastStage = "";
    public static volatile String lastText = "";
    public static volatile int lastPct = 0;
    public static volatile String lastSongs = "";
    public static volatile String lastError = "";

    private static final String CHANNEL = "singer_gen";
    private static final int NOTIF_ID = 7711;

    @Override
    public int onStartCommand(Intent intent, int flags, int startId) {
        String prompt = intent == null ? "" : intent.getStringExtra("prompt");
        if (prompt == null || prompt.trim().isEmpty()) {
            stopSelf();
            return START_NOT_STICKY;
        }
        final String p = prompt.trim();
        running = true;
        lastStage = "start";
        lastText = "بدء التوليد...";
        lastPct = 4;
        lastSongs = "";
        lastError = "";

        showForeground("بدء التوليد...", 4);

        new Thread(() -> {
            try {
                Store store = new Store(GenerationService.this);
                File dir = store.songsDir();
                Engine engine = new Engine(store, dir);
                JSONArray songs = engine.generate(p, (stage, text, pct) -> {
                    lastStage = stage == null ? "" : stage;
                    lastText = text == null ? "" : text;
                    lastPct = pct;
                    showForeground(lastText, pct);
                    broadcast(ACT_PROGRESS, lastStage, lastText, lastPct, "");
                });
                lastSongs = songs.toString();
                lastPct = 100;
                lastStage = "done";
                lastText = "اكتمل التوليد";
                showForeground("اكتمل التوليد — " + songs.length() + " أغنية", 100);
                broadcast(ACT_DONE, "done", lastText, 100, lastSongs);
            } catch (Exception e) {
                String msg = e.getMessage() == null ? "فشل التوليد" : e.getMessage();
                lastError = msg;
                lastStage = "error";
                lastText = msg;
                showForeground("توقف التوليد: " + msg, 0);
                broadcast(ACT_ERROR, "error", msg, 0, "");
            } finally {
                running = false;
                stopSelf();
            }
        }, "gen-fg").start();
        return START_NOT_STICKY;
    }

    private Notification buildNotification(String text, int pct) {
        if (Build.VERSION.SDK_INT >= 26) {
            NotificationChannel ch = new NotificationChannel(CHANNEL, "توليد الأغاني",
                    NotificationManager.IMPORTANCE_LOW);
            ch.setDescription("يُبقي التوليد يعملاً حتى عند الخروج من التطبيق");
            ch.setShowBadge(false);
            NotificationManager nm = (NotificationManager) getSystemService(Context.NOTIFICATION_SERVICE);
            if (nm != null) nm.createNotificationChannel(ch);
        }
        Intent open = new Intent(this, MainActivity.class);
        open.addFlags(Intent.FLAG_ACTIVITY_SINGLE_TOP | Intent.FLAG_ACTIVITY_CLEAR_TOP);
        int pf = PendingIntent.FLAG_UPDATE_CURRENT | (Build.VERSION.SDK_INT >= 23 ? PendingIntent.FLAG_IMMUTABLE : 0);
        PendingIntent pi = PendingIntent.getActivity(this, 0, open, pf);

        Notification.Builder b;
        if (Build.VERSION.SDK_INT >= 26) b = new Notification.Builder(this, CHANNEL);
        else b = new Notification.Builder(this);
        b.setSmallIcon(R.drawable.ic_notif)
                .setContentTitle("Singer Essam — جاري التوليد")
                .setContentText(text)
                .setSubText(pct + "%")
                .setProgress(100, pct, false)
                .setContentIntent(pi)
                .setOngoing(true)
                .setOnlyAlertOnce(true)
                .setCategory(Notification.CATEGORY_SERVICE);
        return b.build();
    }

    private void showForeground(String text, int pct) {
        try {
            Notification n = buildNotification(text, pct);
            if (Build.VERSION.SDK_INT >= 34) {
                startForeground(NOTIF_ID, n, ServiceInfo.FOREGROUND_SERVICE_TYPE_DATA_SYNC);
            } else {
                startForeground(NOTIF_ID, n);
            }
        } catch (Exception ignored) {
        }
    }

    private void broadcast(String action, String stage, String text, int pct, String songs) {
        try {
            Intent i = new Intent(action);
            i.setPackage(getPackageName());
            i.putExtra("stage", stage);
            i.putExtra("text", text);
            i.putExtra("pct", pct);
            i.putExtra("songs", songs);
            sendBroadcast(i);
        } catch (Exception ignored) {
        }
    }

    @Override
    public void onDestroy() {
        running = false;
        super.onDestroy();
    }

    @Override
    public IBinder onBind(Intent intent) {
        return null;
    }
}
