
package org.fabtech.tunova;

import android.app.Notification;
import android.app.NotificationChannel;
import android.app.NotificationManager;
import android.app.PendingIntent;
import android.content.Context;
import android.content.Intent;
import android.graphics.Bitmap;
import android.graphics.BitmapFactory;
import android.media.MediaMetadata;
import android.media.session.MediaSession;
import android.media.session.PlaybackState;
import android.os.Build;
import android.os.SystemClock;
import android.util.Log;

public class TunovaMediaSession {

    private static final String TAG = "TunovaMediaSession";
    private static final String CHANNEL_ID = "tunova_playback";
    private static final int NOTIFICATION_ID = 2002;

    private static final String ACTION_PLAY =
        "org.fabtech.tunova.PLAY";

    private static final String ACTION_PAUSE =
        "org.fabtech.tunova.PAUSE";

    private static final String ACTION_NEXT =
        "org.fabtech.tunova.NEXT";

    private static final String ACTION_PREVIOUS =
        "org.fabtech.tunova.PREVIOUS";

    private static MediaSession session;
    private static NotificationManager notificationManager;
    private static Context appContext;
    private static Bitmap currentArtwork;

    private static String currentTitle = "Tunova Music Player";
    private static String currentArtist = "Unknown Artist";
    private static String currentAlbum = "Tunova";

    private static void sendCommand(String action) {

        new Thread(() -> {

            try {
                java.net.Socket socket =
                    new java.net.Socket("127.0.0.1", 8765);

                socket.setSoTimeout(2000);

                java.io.OutputStream output =
                    socket.getOutputStream();

                String message =
                    "{\"action\":\"" + action + "\"}\n";

                output.write(message.getBytes("UTF-8"));
                output.flush();

                socket.close();

            } catch (Exception error) {
                Log.e(TAG, "Media command failed: " + action, error);
            }

        }).start();
    }

    private static void sendSeekCommand(long position) {

        new Thread(() -> {

            try {
                java.net.Socket socket =
                    new java.net.Socket("127.0.0.1", 8765);

                socket.setSoTimeout(2000);

                java.io.OutputStream output =
                    socket.getOutputStream();

                String message =
                    "{\"action\":\"seek\",\"position\":" +
                    (position / 1000.0) + "}\n";

                output.write(message.getBytes("UTF-8"));
                output.flush();

                socket.close();

            } catch (Exception error) {
                Log.e(TAG, "Seek command failed", error);
            }

        }).start();
    }

    private static void createChannel(Context context) {

        notificationManager =
            (NotificationManager) context.getSystemService(
                Context.NOTIFICATION_SERVICE
            );

        if (Build.VERSION.SDK_INT >= 26) {

            NotificationChannel channel =
                new NotificationChannel(
                    CHANNEL_ID,
                    "Tunova Music Playback",
                    NotificationManager.IMPORTANCE_LOW
                );

            channel.setDescription(
                "Tunova music playback controls"
            );

            channel.setShowBadge(false);

            channel.setLockscreenVisibility(
                Notification.VISIBILITY_PUBLIC
            );

            notificationManager.createNotificationChannel(channel);
        }
    }

    public static synchronized void start(Context context) {

        try {
            if (session != null && session.isActive()) {
                return;
            }

            appContext = context.getApplicationContext();

            createChannel(appContext);

            session = new MediaSession(
                appContext,
                "TunovaMusicPlayer"
            );

            session.setFlags(
                MediaSession.FLAG_HANDLES_MEDIA_BUTTONS |
                MediaSession.FLAG_HANDLES_TRANSPORT_CONTROLS
            );

            session.setCallback(new MediaSession.Callback() {

                @Override
                public void onPlay() {
                    sendCommand("resume");
                }

                @Override
                public void onPause() {
                    sendCommand("pause");
                }

                @Override
                public void onSkipToNext() {
                    sendCommand("next");
                }

                @Override
                public void onSkipToPrevious() {
                    sendCommand("previous");
                }

                @Override
                public void onStop() {
                    sendCommand("stop");
                }

                @Override
                public void onSeekTo(long position) {
                    sendSeekCommand(position);
                }
            });

            session.setActive(true);

            updateMetadataWithArtwork(
                currentTitle,
                currentArtist,
                currentAlbum,
                ""
            );

            updateState(false, 0, 0);

            Log.i(TAG, "Tunova MediaSession started");

        } catch (Exception error) {
            Log.e(TAG, "MediaSession startup failed", error);
        }
    }

    public static synchronized void updateMetadata(
        String title,
        String artist,
        String album
    ) {

        updateMetadataWithArtwork(
            title,
            artist,
            album,
            ""
        );
    }

    public static synchronized void updateMetadataWithArtwork(
        String title,
        String artist,
        String album,
        String artworkPath
    ) {

        try {
            if (session == null || appContext == null) {
                return;
            }

            currentTitle =
                title == null ? "Unknown Title" : title;

            currentArtist =
                artist == null ? "Unknown Artist" : artist;

            currentAlbum =
                album == null ? "Tunova" : album;

            MediaMetadata.Builder builder =
                new MediaMetadata.Builder()
                    .putString(
                        MediaMetadata.METADATA_KEY_TITLE,
                        currentTitle
                    )
                    .putString(
                        MediaMetadata.METADATA_KEY_ARTIST,
                        currentArtist
                    )
                    .putString(
                        MediaMetadata.METADATA_KEY_ALBUM,
                        currentAlbum
                    );

            if (currentArtwork != null) {
                currentArtwork.recycle();
                currentArtwork = null;
            }

            if (artworkPath != null &&
                !artworkPath.isEmpty()) {

                Bitmap bitmap =
                    BitmapFactory.decodeFile(artworkPath);

                if (bitmap != null) {

                    currentArtwork = bitmap;

                    builder.putBitmap(
                        MediaMetadata.METADATA_KEY_ALBUM_ART,
                        bitmap
                    );

                    builder.putBitmap(
                        MediaMetadata.METADATA_KEY_ART,
                        bitmap
                    );
                }
            }

            session.setMetadata(builder.build());

            showNotification(false);

        } catch (Exception error) {
            Log.e(TAG, "Artwork metadata update failed", error);
        }
    }

    public static synchronized void updateState(
        boolean playing,
        long position,
        long duration
    ) {

        try {
            if (session == null) {
                return;
            }

            long actions =
                PlaybackState.ACTION_PLAY |
                PlaybackState.ACTION_PAUSE |
                PlaybackState.ACTION_PLAY_PAUSE |
                PlaybackState.ACTION_SKIP_TO_NEXT |
                PlaybackState.ACTION_SKIP_TO_PREVIOUS |
                PlaybackState.ACTION_STOP |
                PlaybackState.ACTION_SEEK_TO;

            PlaybackState state =
                new PlaybackState.Builder()
                    .setActions(actions)
                    .setState(
                        playing
                            ? PlaybackState.STATE_PLAYING
                            : PlaybackState.STATE_PAUSED,
                        Math.max(0, position),
                        1.0f,
                        SystemClock.elapsedRealtime()
                    )
                    .build();

            session.setPlaybackState(state);

            showNotification(playing);

        } catch (Exception error) {
            Log.e(TAG, "Playback state update failed", error);
        }
    }

    private static PendingIntent createActionIntent(
        Context context,
        String action,
        int requestCode
    ) {

        Intent intent = new Intent(context, MediaActionReceiver.class);

        intent.setAction(action);

        int flags = PendingIntent.FLAG_UPDATE_CURRENT;

        if (Build.VERSION.SDK_INT >= 23) {
            flags |= PendingIntent.FLAG_IMMUTABLE;
        }

        return PendingIntent.getBroadcast(
            context,
            requestCode,
            intent,
            flags
        );
    }

    private static void showNotification(boolean playing) {

        try {
            if (appContext == null || session == null ||
                notificationManager == null) {
                return;
            }

            Notification.Builder builder;

            if (Build.VERSION.SDK_INT >= 26) {

                builder = new Notification.Builder(
                    appContext,
                    CHANNEL_ID
                );

            } else {

                builder = new Notification.Builder(appContext);
            }

            int icon =
                appContext.getApplicationInfo().icon;

            if (icon == 0) {
                icon = android.R.drawable.ic_media_play;
            }

            builder.setSmallIcon(icon)
                .setContentTitle(currentTitle)
                .setContentText(currentArtist)
                .setVisibility(Notification.VISIBILITY_PUBLIC)
                .setOngoing(playing)
                .setOnlyAlertOnce(true)
                .setShowWhen(false)
                .setCategory(Notification.CATEGORY_TRANSPORT);

            if (currentArtwork != null) {
                builder.setLargeIcon(currentArtwork);
            }

            builder.addAction(
                android.R.drawable.ic_media_previous,
                "Previous",
                createActionIntent(
                    appContext,
                    ACTION_PREVIOUS,
                    101
                )
            );

            builder.addAction(
                playing
                    ? android.R.drawable.ic_media_pause
                    : android.R.drawable.ic_media_play,
                playing ? "Pause" : "Play",
                createActionIntent(
                    appContext,
                    playing ? ACTION_PAUSE : ACTION_PLAY,
                    102
                )
            );

            builder.addAction(
                android.R.drawable.ic_media_next,
                "Next",
                createActionIntent(
                    appContext,
                    ACTION_NEXT,
                    103
                )
            );

            builder.setStyle(
                new Notification.MediaStyle()
                    .setMediaSession(session.getSessionToken())
                    .setShowActionsInCompactView(0, 1, 2)
            );

            notificationManager.notify(
                NOTIFICATION_ID,
                builder.build()
            );

        } catch (Exception error) {
            Log.e(TAG, "Notification update failed", error);
        }
    }

    public static synchronized void release() {

        try {
            if (notificationManager != null) {
                notificationManager.cancel(NOTIFICATION_ID);
            }

            if (session != null) {
                session.setActive(false);
                session.release();
                session = null;
            }

            if (currentArtwork != null) {
                currentArtwork.recycle();
                currentArtwork = null;
            }

            appContext = null;

        } catch (Exception error) {
            Log.e(TAG, "MediaSession release failed", error);
        }
    }
}
