
package org.fabtech.tunova;

import android.app.Service;
import android.app.Notification;
import android.app.NotificationChannel;
import android.app.NotificationManager;
import android.app.PendingIntent;
import android.content.Context;
import android.content.Intent;
import android.content.pm.ServiceInfo;
import android.media.AudioFormat;
import android.media.AudioRecord;
import android.media.MediaRecorder;
import android.os.Build;
import android.os.IBinder;
import android.util.Log;

import java.io.File;
import java.io.FileOutputStream;
import java.io.RandomAccessFile;
import java.io.IOException;

public class TunovaRecordingService extends Service {

    private static final String TAG = "TunovaRecorder";

    private static final String CHANNEL_ID = "tunova_recording";
    private static final int NOTIFICATION_ID = 3003;

    private static final String ACTION_START =
            "org.fabtech.tunova.RECORD_START";

    private static final String ACTION_STOP =
            "org.fabtech.tunova.RECORD_STOP";

    private static final String EXTRA_PATH = "recording_path";
    private static final String EXTRA_RATE = "sample_rate";

    private AudioRecord audioRecord;
    private Thread recordingThread;

    private volatile boolean isRecording = false;

    private String outputPath;
    private int sampleRate = 48000;

    private long totalAudioBytes = 0;

    public static void startRecording(
            Context context,
            String path,
            int rate
    ) {
        Intent intent = new Intent(context, TunovaRecordingService.class);

        intent.setAction(ACTION_START);
        intent.putExtra(EXTRA_PATH, path);
        intent.putExtra(EXTRA_RATE, rate);

        if (Build.VERSION.SDK_INT >= Build.VERSION_CODES.O) {
            context.startForegroundService(intent);
        } else {
            context.startService(intent);
        }
    }

    public static void stopRecording(Context context) {
        Intent intent = new Intent(context, TunovaRecordingService.class);
        intent.setAction(ACTION_STOP);
        context.startService(intent);
    }

    @Override
    public void onCreate() {
        super.onCreate();
        createNotificationChannel();
    }

    @Override
    public int onStartCommand(Intent intent, int flags, int startId) {

        if (intent == null) {
            return START_NOT_STICKY;
        }

        String action = intent.getAction();

        if (ACTION_STOP.equals(action)) {
            finishRecording();
            return START_NOT_STICKY;
        }

        if (ACTION_START.equals(action)) {

            outputPath = intent.getStringExtra(EXTRA_PATH);
            sampleRate = intent.getIntExtra(EXTRA_RATE, 48000);

            if (outputPath == null || outputPath.isEmpty()) {
                stopSelf();
                return START_NOT_STICKY;
            }

            startRecordingForeground();

            try {
                beginRecording();
            } catch (Exception e) {
                Log.e(TAG, "Could not start recording", e);
                finishRecording();
            }
        }

        return START_NOT_STICKY;
    }

    private void startRecordingForeground() {

        Notification notification = buildNotification();

        if (Build.VERSION.SDK_INT >= 29) {
            startForeground(
                    NOTIFICATION_ID,
                    notification,
                    ServiceInfo.FOREGROUND_SERVICE_TYPE_MICROPHONE
            );
        } else {
            startForeground(NOTIFICATION_ID, notification);
        }
    }

    private void createNotificationChannel() {

        if (Build.VERSION.SDK_INT >= Build.VERSION_CODES.O) {

            NotificationChannel channel = new NotificationChannel(
                    CHANNEL_ID,
                    "Tunova Audio Recording",
                    NotificationManager.IMPORTANCE_LOW
            );

            channel.setDescription(
                    "Notification shown while Tunova is recording audio"
            );

            NotificationManager manager =
                    getSystemService(NotificationManager.class);

            if (manager != null) {
                manager.createNotificationChannel(channel);
            }
        }
    }

    private Notification buildNotification() {

        Intent stopIntent = new Intent(this, TunovaRecordingService.class);
        stopIntent.setAction(ACTION_STOP);

        PendingIntent stopPendingIntent = PendingIntent.getService(
                this,
                3004,
                stopIntent,
                PendingIntent.FLAG_UPDATE_CURRENT |
                        PendingIntent.FLAG_IMMUTABLE
        );

        Notification.Builder builder;

        if (Build.VERSION.SDK_INT >= Build.VERSION_CODES.O) {
            builder = new Notification.Builder(this, CHANNEL_ID);
        } else {
            builder = new Notification.Builder(this);
        }

        builder.setContentTitle("Tunova is recording")
                .setContentText("Your audio recording is in progress")
                .setSmallIcon(android.R.drawable.ic_btn_speak_now)
                .setOngoing(true)
                .setCategory(Notification.CATEGORY_SERVICE)
                .addAction(
                        android.R.drawable.ic_media_pause,
                        "Stop recording",
                        stopPendingIntent
                );

        return builder.build();
    }

    private void beginRecording() throws Exception {

        if (isRecording) {
            return;
        }

        File outputFile = new File(outputPath);

        File parent = outputFile.getParentFile();

        if (parent != null && !parent.exists()) {
            if (!parent.mkdirs()) {
                throw new IOException("Could not create recording folder");
            }
        }

        int channelConfig = AudioFormat.CHANNEL_IN_MONO;

        int audioFormat = AudioFormat.ENCODING_PCM_16BIT;

        int minBuffer = AudioRecord.getMinBufferSize(
                sampleRate,
                channelConfig,
                audioFormat
        );

        if (minBuffer <= 0) {
            throw new IOException("Unsupported recording configuration");
        }

        int bufferSize = Math.max(minBuffer * 2, 8192);

        audioRecord = new AudioRecord(
                MediaRecorder.AudioSource.MIC,
                sampleRate,
                channelConfig,
                audioFormat,
                bufferSize
        );

        if (audioRecord.getState() != AudioRecord.STATE_INITIALIZED) {
            throw new IOException("Microphone could not be initialized");
        }

        FileOutputStream output = new FileOutputStream(outputFile, false);

        // Reserve the first 44 bytes for the WAV header.
        output.write(new byte[44]);

        totalAudioBytes = 0;

        audioRecord.startRecording();

        isRecording = true;

        final FileOutputStream recordingOutput = output;

        recordingThread = new Thread(() -> {

            byte[] buffer = new byte[4096];

            try {

                while (isRecording) {

                    int bytesRead = audioRecord.read(
                            buffer,
                            0,
                            buffer.length
                    );

                    if (bytesRead > 0) {
                        recordingOutput.write(buffer, 0, bytesRead);
                        totalAudioBytes += bytesRead;
                    }
                }

            } catch (Exception e) {
                Log.e(TAG, "Recording thread error", e);

            } finally {

                try {
                    recordingOutput.flush();
                    recordingOutput.close();
                } catch (IOException e) {
                    Log.e(TAG, "Could not close recording file", e);
                }

                finalizeWavFile();

                releaseAudioRecord();

                Log.i(TAG, "Recording finished: " + outputPath);
            }

        }, "TunovaRecordingThread");

        recordingThread.start();
    }

    private void finishRecording() {

        isRecording = false;

        if (audioRecord != null) {
            try {
                audioRecord.stop();
            } catch (Exception ignored) {
            }
        }

        if (recordingThread != null) {
            try {
                recordingThread.join(3000);
            } catch (InterruptedException e) {
                Thread.currentThread().interrupt();
            }
        }

        releaseAudioRecord();

        stopForeground(true);
        stopSelf();
    }

    private void finalizeWavFile() {

        if (outputPath == null) {
            return;
        }

        try {

            RandomAccessFile wavFile =
                    new RandomAccessFile(outputPath, "rw");

            writeWavHeader(
                    wavFile,
                    totalAudioBytes,
                    sampleRate,
                    1,
                    sampleRate * 2
            );

            wavFile.close();

        } catch (Exception e) {
            Log.e(TAG, "Could not finalize WAV file", e);
        }
    }

    private void writeWavHeader(
            RandomAccessFile file,
            long audioLength,
            long sampleRate,
            int channels,
            long byteRate
    ) throws IOException {

        long totalDataLength = audioLength + 36;

        file.seek(0);

        file.writeBytes("RIFF");
        writeInt(file, totalDataLength);
        file.writeBytes("WAVE");

        file.writeBytes("fmt ");
        writeInt(file, 16);

        writeShort(file, 1);
        writeShort(file, channels);

        writeInt(file, sampleRate);
        writeInt(file, byteRate);

        writeShort(file, channels * 2);
        writeShort(file, 16);

        file.writeBytes("data");
        writeInt(file, audioLength);
    }

    private void writeInt(RandomAccessFile file, long value)
            throws IOException {

        file.write((int) (value & 0xff));
        file.write((int) ((value >> 8) & 0xff));
        file.write((int) ((value >> 16) & 0xff));
        file.write((int) ((value >> 24) & 0xff));
    }

    private void writeShort(RandomAccessFile file, int value)
            throws IOException {

        file.write(value & 0xff);
        file.write((value >> 8) & 0xff);
    }

    private void releaseAudioRecord() {

        if (audioRecord != null) {

            try {
                audioRecord.release();
            } catch (Exception ignored) {
            }

            audioRecord = null;
        }
    }

    @Override
    public void onDestroy() {

        isRecording = false;

        if (audioRecord != null) {
            try {
                audioRecord.stop();
            } catch (Exception ignored) {
            }
        }

        releaseAudioRecord();

        super.onDestroy();
    }

    @Override
    public IBinder onBind(Intent intent) {
        return null;
    }
}
