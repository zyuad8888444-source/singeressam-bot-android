package com.mh.singeressambot;

import android.Manifest;
import android.content.Intent;
import android.content.pm.PackageManager;
import android.os.Build;
import android.os.Bundle;
import android.os.Handler;
import android.os.Looper;
import android.widget.Button;
import android.widget.EditText;
import android.widget.TextView;
import android.widget.Toast;

import androidx.appcompat.app.AppCompatActivity;
import androidx.core.app.ActivityCompat;
import androidx.core.content.ContextCompat;

import java.io.File;
import java.io.RandomAccessFile;

public class MainActivity extends AppCompatActivity {
    private EditText tokenInput;
    private EditText adminInput;
    private EditText supportInput;
    private TextView statusText;
    private TextView logText;
    private Prefs prefs;
    private final Handler handler = new Handler(Looper.getMainLooper());
    private final Runnable tick = new Runnable() {
        @Override
        public void run() {
            refreshStatus();
            readLogTail();
            handler.postDelayed(this, 2000);
        }
    };

    @Override
    protected void onCreate(Bundle savedInstanceState) {
        super.onCreate(savedInstanceState);
        setContentView(R.layout.activity_main);

        prefs = new Prefs(this);
        tokenInput = findViewById(R.id.tokenInput);
        adminInput = findViewById(R.id.adminInput);
        supportInput = findViewById(R.id.supportInput);
        statusText = findViewById(R.id.statusText);
        logText = findViewById(R.id.logText);
        Button saveBtn = findViewById(R.id.saveBtn);
        Button startBtn = findViewById(R.id.startBtn);
        Button stopBtn = findViewById(R.id.stopBtn);

        tokenInput.setText(prefs.getToken());
        adminInput.setText(prefs.getAdminId());
        supportInput.setText(prefs.getSupportUser());

        saveBtn.setOnClickListener(v -> {
            save();
            Toast.makeText(this, "تم الحفظ", Toast.LENGTH_SHORT).show();
        });

        startBtn.setOnClickListener(v -> {
            save();
            askNotificationPermission();
            Intent i = new Intent(this, BotService.class).setAction(BotService.ACTION_START);
            ContextCompat.startForegroundService(this, i);
            prefs.setAutostart(true);
            statusText.setText(R.string.status_starting);
            Toast.makeText(this, "تم بدء البوت", Toast.LENGTH_SHORT).show();
        });

        stopBtn.setOnClickListener(v -> {
            Intent i = new Intent(this, BotService.class).setAction(BotService.ACTION_STOP);
            startService(i);
            prefs.setAutostart(false);
            statusText.setText(R.string.status_stopped);
        });

        if (prefs.getAutostart() && !BotService.isRunning()) {
            Intent i = new Intent(this, BotService.class).setAction(BotService.ACTION_START);
            ContextCompat.startForegroundService(this, i);
        }
    }

    private void save() {
        prefs.save(tokenInput.getText().toString(), adminInput.getText().toString(), supportInput.getText().toString(), prefs.getAutostart());
    }

    private void askNotificationPermission() {
        if (Build.VERSION.SDK_INT >= 33) {
            if (ContextCompat.checkSelfPermission(this, Manifest.permission.POST_NOTIFICATIONS) != PackageManager.PERMISSION_GRANTED) {
                ActivityCompat.requestPermissions(this, new String[]{Manifest.permission.POST_NOTIFICATIONS}, 100);
            }
        }
    }

    private void refreshStatus() {
        statusText.setText(BotService.isRunning() ? R.string.status_running : R.string.status_stopped);
    }

    private void readLogTail() {
        try {
            File dir = getExternalFilesDir(null);
            if (dir == null) dir = getFilesDir();
            File log = new File(new File(dir, "botdata"), "bot.log");
            if (!log.exists()) {
                logText.setText("لا يوجد سجل بعد.");
                return;
            }
            String tail = tail(log, 3500);
            if (tail.isEmpty()) tail = "السجل فارغ.";
            logText.setText(tail);
        } catch (Exception e) {
            logText.setText("تعذر قراءة السجل: " + e.getMessage());
        }
    }

    private String tail(File file, int maxBytes) throws Exception {
        long len = file.length();
        long start = Math.max(0, len - maxBytes);
        try (RandomAccessFile raf = new RandomAccessFile(file, "r")) {
            raf.seek(start);
            byte[] bytes = new byte[(int) (len - start)];
            raf.readFully(bytes);
            String s = new String(bytes);
            if (start > 0) {
                int nl = s.indexOf('\n');
                if (nl >= 0 && nl + 1 < s.length()) s = s.substring(nl + 1);
            }
            return s.trim();
        }
    }

    @Override
    protected void onResume() {
        super.onResume();
        handler.post(tick);
    }

    @Override
    protected void onPause() {
        super.onPause();
        handler.removeCallbacks(tick);
    }
}
