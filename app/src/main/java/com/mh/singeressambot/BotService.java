package com.mh.singeressambot;

import android.app.Notification;
import android.app.NotificationChannel;
import android.app.NotificationManager;
import android.app.PendingIntent;
import android.app.Service;
import android.content.Context;
import android.content.Intent;
import android.os.Build;
import android.os.IBinder;

import androidx.core.app.NotificationCompat;

import com.chaquo.python.PyObject;
import com.chaquo.python.Python;
import com.chaquo.python.android.AndroidPlatform;

import java.io.File;

public class BotService extends Service {
    public static final String ACTION_START = "com.mh.singeressambot.START";
    public static final String ACTION_STOP = "com.mh.singeressambot.STOP";
    public static final String CHANNEL_ID = "singeressambot";
    private static volatile boolean running = false;

    public static boolean isRunning() { return running; }

    @Override
    public void onCreate() {
        super.onCreate();
        createChannel();
        if (!Python.isStarted()) {
            Python.start(new AndroidPlatform(this));
        }
    }

    @Override
    public int onStartCommand(Intent intent, int flags, int startId) {
        String action = intent != null ? intent.getAction() : ACTION_START;
        if (ACTION_STOP.equals(action)) {
            stopBot();
            stopForeground(true);
            stopSelf();
            return START_NOT_STICKY;
        }
        startForeground(1, buildNotification("البوت يعمل..."));
        startBot();
        return START_STICKY;
    }

    private void startBot() {
        try {
            Prefs prefs = new Prefs(this);
            File dir = getExternalFilesDir(null);
            if (dir == null) dir = getFilesDir();
            File data = new File(dir, "botdata");
            File songs = new File(data, "songs");
            //noinspection ResultOfMethodCallIgnored
            data.mkdirs();
            //noinspection ResultOfMethodCallIgnored
            songs.mkdirs();

            Python py = Python.getInstance();
            PyObject runner = py.getModule("android_runner");
            PyObject cfg = PyObject.fromJava(new java.util.HashMap<String, String>() {{
                put("data_dir", data.getAbsolutePath());
                put("db_path", new File(data, "bot_data.sqlite3").getAbsolutePath());
                put("songs_dir", songs.getAbsolutePath());
                put("log_path", new File(data, "bot.log").getAbsolutePath());
                put("token", prefs.getToken());
                put("admin_id", prefs.getAdminId());
                put("support_user", prefs.getSupportUser());
            }});
            String result = runner.callAttr("start_bot", cfg).toString();
            running = true;
            updateNotification("البوت يعمل ✅ (" + result + ")");
        } catch (Exception e) {
            running = false;
            updateNotification("خطأ: " + safe(e.getMessage()));
            stopSelf();
        }
    }

    private void stopBot() {
        try {
            if (Python.isStarted()) {
                Python py = Python.getInstance();
                py.getModule("android_runner").callAttr("stop_bot");
            }
        } catch (Exception ignored) {}
        running = false;
    }

    private void updateNotification(String text) {
        NotificationManager nm = (NotificationManager) getSystemService(Context.NOTIFICATION_SERVICE);
        if (nm != null) nm.notify(1, buildNotification(text));
    }

    private Notification buildNotification(String text) {
        Intent openIntent = new Intent(this, MainActivity.class);
        PendingIntent pi = PendingIntent.getActivity(this, 0, openIntent,
                PendingIntent.FLAG_UPDATE_CURRENT | (Build.VERSION.SDK_INT >= 23 ? PendingIntent.FLAG_IMMUTABLE : 0));

        Intent stopIntent = new Intent(this, BotService.class).setAction(ACTION_STOP);
        PendingIntent stopPi = PendingIntent.getService(this, 1, stopIntent,
                PendingIntent.FLAG_UPDATE_CURRENT | (Build.VERSION.SDK_INT >= 23 ? PendingIntent.FLAG_IMMUTABLE : 0));

        return new NotificationCompat.Builder(this, CHANNEL_ID)
                .setContentTitle("Singer Essam Bot")
                .setContentText(text)
                .setSmallIcon(android.R.drawable.ic_btn_speak_now)
                .setContentIntent(pi)
                .addAction(android.R.drawable.ic_media_pause, "إيقاف", stopPi)
                .setOngoing(true)
                .setOnlyAlertOnce(true)
                .build();
    }

    private void createChannel() {
        if (Build.VERSION.SDK_INT >= Build.VERSION_CODES.O) {
            NotificationChannel ch = new NotificationChannel(CHANNEL_ID, "SingerEssamBot", NotificationManager.IMPORTANCE_LOW);
            ch.setDescription("تشغيل بوت SingerEssam");
            NotificationManager nm = getSystemService(NotificationManager.class);
            if (nm != null) nm.createNotificationChannel(ch);
        }
    }

    private String safe(String s) {
        if (s == null) return "خطأ غير معروف";
        return s.length() > 120 ? s.substring(0, 120) : s;
    }

    @Override
    public void onDestroy() {
        stopBot();
        super.onDestroy();
    }

    @Override
    public IBinder onBind(Intent intent) { return null; }
}
