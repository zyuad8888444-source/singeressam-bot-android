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
import java.util.HashMap;

public class BackendService extends Service {
    public static final String CHANNEL_ID = "singeressam_backend";
    private static volatile boolean started = false;

    public static boolean isStartedFlag() { return started; }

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
        startForeground(1, buildNotification("الخدمة المحلية تعمل"));
        startBackend();
        return START_STICKY;
    }

    private void startBackend() {
        try {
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
            HashMap<String, String> cfg = new HashMap<>();
            cfg.put("data_dir", data.getAbsolutePath());
            cfg.put("db_path", new File(data, "bot_data.sqlite3").getAbsolutePath());
            cfg.put("songs_dir", songs.getAbsolutePath());
            cfg.put("log_path", new File(data, "bot.log").getAbsolutePath());
            cfg.put("admin_pin", "1234");
            runner.callAttr("start_backend", PyObject.fromJava(cfg));
            started = true;
        } catch (Exception e) {
            started = false;
        }
    }

    private Notification buildNotification(String text) {
        Intent openIntent = new Intent(this, MainActivity.class);
        PendingIntent pi = PendingIntent.getActivity(this, 0, openIntent,
                PendingIntent.FLAG_UPDATE_CURRENT | (Build.VERSION.SDK_INT >= 23 ? PendingIntent.FLAG_IMMUTABLE : 0));
        return new NotificationCompat.Builder(this, CHANNEL_ID)
                .setContentTitle("Singer Essam")
                .setContentText(text)
                .setSmallIcon(android.R.drawable.ic_btn_speak_now)
                .setContentIntent(pi)
                .setOngoing(true)
                .setOnlyAlertOnce(true)
                .build();
    }

    private void createChannel() {
        if (Build.VERSION.SDK_INT >= Build.VERSION_CODES.O) {
            NotificationChannel ch = new NotificationChannel(CHANNEL_ID, "SingerEssam", NotificationManager.IMPORTANCE_LOW);
            NotificationManager nm = getSystemService(NotificationManager.class);
            if (nm != null) nm.createNotificationChannel(ch);
        }
    }

    @Override
    public IBinder onBind(Intent intent) { return null; }
}
