
package org.fabtech.tunova;

import android.app.Service;
import android.app.Notification;
import android.app.NotificationChannel;
import android.app.NotificationManager;
import android.app.PendingIntent;
import android.content.ContentValues;
import android.content.Context;
import android.content.Intent;
import android.content.pm.ServiceInfo;
import android.media.AudioFormat;
import android.media.AudioRecord;
import android.media.MediaRecorder;
import android.net.Uri;
import android.os.Build;
import android.os.Environment;
import android.os.IBinder;
import android.provider.MediaStore;
import android.util.Log;

import java.io.File;
import java.io.FileOutputStream;
import java.io.OutputStream;
import java.io.IOException;
import java.io.RandomAccessFile;
import java.nio.ByteBuffer;
import java.nio.channels.FileChannel;
import java.util.Locale;

public class TunovaRecordingService extends Service {

    private static final String TAG = "TunovaRecorder";
    private static final String CHANNEL_ID = "tunova_recording";
    private static final int NOTIFICATION_ID = 3003;

    private static final String ACTION_START =
            "org.fabtech.tunova.RECORD_START";
    private static final String ACTION_STOP =
            "org.fabtech.tunova.RECORD_STOP";
    private static final String ACTION_PAUSE =
            "org.fabtech.tunova.RECORD_PAUSE";
    private static final String ACTION_RESUME =
            "org.fabtech.tunova.RECORD_RESUME";

    private static final String EXTRA_PATH = "recording_path";
    private static final String EXTRA_RATE = "sample_rate";

    private AudioRecord audioRecord;
    private Thread recordingThread;

    private volatile boolean isRecording = false;
    private volatile boolean isPaused = false;

    private String outputPath;
    private int sampleRate = 48000;
    private long totalAudioBytes = 0;

    private OutputStream recordingOutput;
    private Uri recordingUri;
    private boolean usingMediaStore = false;

    private final Object pauseLock = new Object();

    public static void startRecording(
            Context context, String path, int rate) {

        Intent intent = new Intent(
                context, TunovaRecordingService.class);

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
        sendAction(context, ACTION_STOP);
    }

    public static void pauseRecording(Context context) {
        sendAction(context, ACTION_PAUSE);
    }

    public static void resumeRecording(Context context) {
        sendAction(context, ACTION_RESUME);
    }

    private static void sendAction(
            Context context, String action) {

        Intent intent = new Intent(
                context, TunovaRecordingService.class);

        intent.setAction(action);

        if (Build.VERSION.SDK_INT >= Build.VERSION_CODES.O) {
            context.startForegroundService(intent);
        } else {
            context.startService(intent);
        }
    }

    @Override
    public void onCreate() {
        super.onCreate();
        createNotificationChannel();
    }

    @Override
    public int onStartCommand(
            Intent intent, int flags, int startId) {

        if (intent == null || intent.getAction() == null) {
            return START_NOT_STICKY;
        }

        String action = intent.getAction();

        if (ACTION_STOP.equals(action)) {
            finishRecording();

        } else if (ACTION_PAUSE.equals(action)) {
            pauseInternal();

        } else if (ACTION_RESUME.equals(action)) {
            resumeInternal();

        } else if (ACTION_START.equals(action)) {

            if (isRecording) {
                return START_NOT_STICKY;
            }

            outputPath = intent.getStringExtra(EXTRA_PATH);
            sampleRate = intent.getIntExtra(EXTRA_RATE, 48000);

            if (outputPath == null || outputPath.trim().isEmpty()) {
                stopSelf();
                return START_NOT_STICKY;
            }

            try {
                startRecordingForeground();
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

            NotificationChannel channel =
                    new NotificationChannel(
                            CHANNEL_ID,
                            "Tunova Audio Recording",
                            NotificationManager.IMPORTANCE_LOW
                    );

            channel.setDescription(
                    "Notification shown while Tunova records audio"
            );

            NotificationManager manager =
                    getSystemService(NotificationManager.class);

            if (manager != null) {
                manager.createNotificationChannel(channel);
            }
        }
    }

    private Notification buildNotification() {

        Intent stopIntent =
                new Intent(this, TunovaRecordingService.class);

        stopIntent.setAction(ACTION_STOP);

        PendingIntent stopPendingIntent =
                PendingIntent.getService(
                        this,
                        3004,
                        stopIntent,
                        PendingIntent.FLAG_UPDATE_CURRENT |
                                PendingIntent.FLAG_IMMUTABLE
                );

        Notification.Builder builder =
                Build.VERSION.SDK_INT >= Build.VERSION_CODES.O
                        ? new Notification.Builder(this, CHANNEL_ID)
                        : new Notification.Builder(this);

        builder.setContentTitle(
                        isPaused
                                ? "Tunova recording paused"
                                : "Tunova is recording"
                )
                .setContentText(
                        isPaused
                                ? "Recording is paused"
                                : "Audio is being saved"
                )
                .setSmallIcon(android.R.drawable.ic_btn_speak_now)
                .setOngoing(true)
                .setCategory(Notification.CATEGORY_SERVICE)
                .addAction(
                        0,
                        "Stop recording",
                        stopPendingIntent
                );

        return builder.build();
    }

    private void updateNotification() {

        NotificationManager manager =
                (NotificationManager)
                        getSystemService(Context.NOTIFICATION_SERVICE);

        if (manager != null) {
            manager.notify(
                    NOTIFICATION_ID,
                    buildNotification()
            );
        }
    }

    private void beginRecording() throws Exception {

        int minBuffer = AudioRecord.getMinBufferSize(
                sampleRate,
                AudioFormat.CHANNEL_IN_MONO,
                AudioFormat.ENCODING_PCM_16BIT
        );

        if (minBuffer <= 0) {
            throw new IOException(
                    "Unsupported recording configuration"
            );
        }

        int bufferSize = Math.max(minBuffer * 2, 8192);

        audioRecord = new AudioRecord(
                MediaRecorder.AudioSource.MIC,
                sampleRate,
                AudioFormat.CHANNEL_IN_MONO,
                AudioFormat.ENCODING_PCM_16BIT,
                bufferSize
        );

        if (audioRecord.getState()
                != AudioRecord.STATE_INITIALIZED) {

            throw new IOException(
                    "Microphone could not be initialized"
            );
        }

        openRecordingFile();

        recordingOutput.write(new byte[44]);

        totalAudioBytes = 0;
        isPaused = false;
        isRecording = true;

        audioRecord.startRecording();

        recordingThread = new Thread(() -> {

            byte[] buffer = new byte[4096];

            try {

                while (isRecording) {

                    waitWhilePaused();

                    if (!isRecording) {
                        break;
                    }

                    AudioRecord recorder = audioRecord;

                    if (recorder == null) {
                        break;
                    }

                    int bytesRead = recorder.read(
                            buffer, 0, buffer.length
                    );

                    if (bytesRead > 0 &&
                            isRecording && !isPaused) {

                        recordingOutput.write(
                                buffer, 0, bytesRead
                        );

                        totalAudioBytes += bytesRead;

                    } else if (bytesRead < 0 &&
                            isRecording && !isPaused) {

                        Log.w(
                                TAG,
                                "AudioRecord read returned: " + bytesRead
                        );

                        Thread.sleep(20);
                    }
                }

            } catch (InterruptedException e) {

                Thread.currentThread().interrupt();

            } catch (Exception e) {

                if (isRecording) {
                    Log.e(TAG, "Recording thread error", e);
                }

            } finally {

                closeAndFinalizeRecording();
            }

        }, "TunovaRecordingThread");

        recordingThread.start();

        updateNotification();

        Log.i(TAG, "Recording started");
    }

    private void waitWhilePaused()
            throws InterruptedException {

        synchronized (pauseLock) {

            while (isPaused && isRecording) {
                pauseLock.wait();
            }
        }
    }

    private void openRecordingFile() throws Exception {

        String fileName = new File(outputPath).getName();

        if (!fileName.toLowerCase(Locale.US).endsWith(".wav")) {
            fileName += ".wav";
        }

        if (Build.VERSION.SDK_INT >= Build.VERSION_CODES.Q) {

            ContentValues values = new ContentValues();

            values.put(
                    MediaStore.MediaColumns.DISPLAY_NAME,
                    fileName
            );

            values.put(
                    MediaStore.MediaColumns.MIME_TYPE,
                    "audio/wav"
            );

            values.put(
                    MediaStore.MediaColumns.RELATIVE_PATH,
                    Environment.DIRECTORY_MUSIC +
                            "/Tunova Recordings"
            );

            values.put(
                    MediaStore.MediaColumns.IS_PENDING,
                    1
            );

            recordingUri = getContentResolver().insert(
                    MediaStore.Audio.Media.EXTERNAL_CONTENT_URI,
                    values
            );

            if (recordingUri == null) {
                throw new IOException(
                        "Could not create public recording"
                );
            }

            recordingOutput =
                    getContentResolver().openOutputStream(
                            recordingUri, "w"
                    );

            if (recordingOutput == null) {
                throw new IOException(
                        "Could not open recording output"
                );
            }

            usingMediaStore = true;

        } else {

            File folder = new File(
                    Environment.getExternalStoragePublicDirectory(
                            Environment.DIRECTORY_MUSIC
                    ),
                    "Tunova Recordings"
            );

            if (!folder.exists() && !folder.mkdirs()) {
                throw new IOException(
                        "Could not create recording folder"
                );
            }

            File outputFile = new File(folder, fileName);

            recordingUri = Uri.fromFile(outputFile);

            recordingOutput = new FileOutputStream(
                    outputFile, false
            );

            usingMediaStore = false;
        }
    }

    private void pauseInternal() {

        if (!isRecording || isPaused) {
            return;
        }

        isPaused = true;

        try {

            if (audioRecord != null &&
                    audioRecord.getRecordingState()
                            == AudioRecord.RECORDSTATE_RECORDING) {

                audioRecord.stop();
            }

        } catch (Exception e) {

            Log.w(TAG, "Pause warning", e);
        }

        updateNotification();

        Log.i(TAG, "Recording paused");
    }

    private void resumeInternal() {

        if (!isRecording || !isPaused) {
            return;
        }

        try {

            if (audioRecord == null) {
                throw new IOException(
                        "Recorder is unavailable"
                );
            }

            audioRecord.startRecording();

            isPaused = false;

            synchronized (pauseLock) {
                pauseLock.notifyAll();
            }

            updateNotification();

            Log.i(TAG, "Recording resumed");

        } catch (Exception e) {

            Log.e(TAG, "Could not resume recording", e);
        }
    }

    private void finishRecording() {

        if (!isRecording) {
            stopForeground(true);
            stopSelf();
            return;
        }

        isRecording = false;
        isPaused = false;

        synchronized (pauseLock) {
            pauseLock.notifyAll();
        }

        try {

            if (audioRecord != null &&
                    audioRecord.getRecordingState()
                            == AudioRecord.RECORDSTATE_RECORDING) {

                audioRecord.stop();
            }

        } catch (Exception e) {

            Log.w(TAG, "Stop warning", e);
        }

        Thread thread = recordingThread;

        if (thread != null &&
                thread != Thread.currentThread()) {

            try {

                thread.join(10000);

            } catch (InterruptedException e) {

                Thread.currentThread().interrupt();
            }

            if (thread.isAlive()) {

                Log.e(
                        TAG,
                        "Recording thread did not finish in time"
                );

                return;
            }
        }

        recordingThread = null;

        stopForeground(true);
        stopSelf();
    }

    private void closeAndFinalizeRecording() {

        try {

            if (recordingOutput != null) {

                recordingOutput.flush();
                recordingOutput.close();
                recordingOutput = null;
            }

        } catch (Exception e) {

            Log.e(TAG, "Could not close recording", e);
        }

        try {

            finalizeWavFile();

        } catch (Exception e) {

            Log.e(TAG, "Could not finalize WAV", e);
        }

        releaseAudioRecord();

        Log.i(
                TAG,
                "Recording finished: " + recordingUri
        );
    }

    private void finalizeWavFile() throws Exception {

        if (recordingUri == null) {
            return;
        }

        byte[] header = createWavHeader(
                totalAudioBytes,
                sampleRate,
                1
        );

        if (usingMediaStore &&
                Build.VERSION.SDK_INT >= Build.VERSION_CODES.Q) {

            android.os.ParcelFileDescriptor pfd =
                    getContentResolver().openFileDescriptor(
                            recordingUri, "rw"
                    );

            if (pfd == null) {
                throw new IOException(
                        "Could not update WAV header"
                );
            }

            try {

                FileOutputStream stream =
                        new FileOutputStream(
                                pfd.getFileDescriptor()
                        );

                FileChannel channel = stream.getChannel();

                channel.position(0);

                channel.write(ByteBuffer.wrap(header));

                channel.force(true);

                stream.close();

            } finally {

                pfd.close();
            }

            ContentValues values = new ContentValues();

            values.put(
                    MediaStore.MediaColumns.IS_PENDING,
                    0
            );

            getContentResolver().update(
                    recordingUri,
                    values,
                    null,
                    null
            );

        } else {

            File file = new File(recordingUri.getPath());

            RandomAccessFile wavFile =
                    new RandomAccessFile(file, "rw");

            try {

                wavFile.seek(0);
                wavFile.write(header);

            } finally {

                wavFile.close();
            }
        }
    }

    private byte[] createWavHeader(
            long audioLength,
            int rate,
            int channels) {

        long byteRate = (long) rate * channels * 2;

        byte[] header = new byte[44];

        writeAscii(header, 0, "RIFF");
        writeInt(header, 4, audioLength + 36);
        writeAscii(header, 8, "WAVE");
        writeAscii(header, 12, "fmt ");

        writeInt(header, 16, 16);
        writeShort(header, 20, 1);
        writeShort(header, 22, channels);
        writeInt(header, 24, rate);
        writeInt(header, 28, byteRate);
        writeShort(header, 32, channels * 2);
        writeShort(header, 34, 16);

        writeAscii(header, 36, "data");
        writeInt(header, 40, audioLength);

        return header;
    }

    private void writeAscii(
            byte[] data, int offset, String value) {

        for (int i = 0; i < value.length(); i++) {
            data[offset + i] = (byte) value.charAt(i);
        }
    }

    private void writeInt(
            byte[] data, int offset, long value) {

        data[offset] = (byte) (value & 0xff);
        data[offset + 1] = (byte) ((value >> 8) & 0xff);
        data[offset + 2] = (byte) ((value >> 16) & 0xff);
        data[offset + 3] = (byte) ((value >> 24) & 0xff);
    }

    private void writeShort(
            byte[] data, int offset, int value) {

        data[offset] = (byte) (value & 0xff);
        data[offset + 1] = (byte) ((value >> 8) & 0xff);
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

        if (isRecording) {
            finishRecording();
        }

        releaseAudioRecord();

        super.onDestroy();
    }

    @Override
    public IBinder onBind(Intent intent) {
        return null;
    }
}
