
package org.fabtech.tunova;

import android.content.Context;
import android.media.MediaMetadata;
import android.media.session.MediaSession;
import android.media.session.PlaybackState;
import android.os.SystemClock;
import android.graphics.Bitmap;
import android.util.Log;

import java.io.OutputStream;
import java.net.Socket;
import java.nio.charset.StandardCharsets;

public class TunovaMediaSession {

    private static final String TAG = "TunovaMediaSession";
    private static MediaSession session;
    private static String currentTitle = "Tunova Music Player";
    private static String currentArtist = "Unknown Artist";

    private static void sendCommand(String command) {
        new Thread(() -> {
            try {
                Socket socket = new Socket("127.0.0.1", 8765);
                OutputStream output = socket.getOutputStream();

                String message = "{\"action\":\"" + command + "\"}\n";

                output.write(message.getBytes(StandardCharsets.UTF_8));
                output.flush();
                socket.close();

            } catch (Exception e) {
                Log.e(TAG, "Unable to send media command", e);
            }
        }).start();
    }

    public static synchronized void start(Context context) {
        try {
            if (session != null) {
                return;
            }

            session = new MediaSession(context, "TunovaMusicPlayer");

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
            });

            session.setActive(true);

            updateState(false, 0, 0);

            Log.i(TAG, "Tunova MediaSession started");

        } catch (Exception e) {
            Log.e(TAG, "MediaSession startup failed", e);
        }
    }

    public static synchronized void updateMetadata(
        String title,
        String artist,
        Bitmap artwork
    ) {
        try {
            if (session == null) {
                return;
            }

            currentTitle = title == null ? "Unknown Title" : title;
            currentArtist = artist == null ? "Unknown Artist" : artist;

            MediaMetadata.Builder metadata =
                new MediaMetadata.Builder();

            metadata.putString(
                MediaMetadata.METADATA_KEY_TITLE,
                currentTitle
            );

            metadata.putString(
                MediaMetadata.METADATA_KEY_ARTIST,
                currentArtist
            );

            metadata.putString(
                MediaMetadata.METADATA_KEY_ALBUM,
                "Tunova Music Player"
            );

            if (artwork != null) {
                metadata.putBitmap(
                    MediaMetadata.METADATA_KEY_ALBUM_ART,
                    artwork
                );
            }

            session.setMetadata(metadata.build());

        } catch (Exception e) {
            Log.e(TAG, "Metadata update failed", e);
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

            PlaybackState.Builder state =
                new PlaybackState.Builder();

            state.setActions(actions);

            state.setState(
                playing
                    ? PlaybackState.STATE_PLAYING
                    : PlaybackState.STATE_PAUSED,
                Math.max(0, position),
                1.0f,
                SystemClock.elapsedRealtime()
            );

            session.setPlaybackState(state.build());

        } catch (Exception e) {
            Log.e(TAG, "Playback state update failed", e);
        }
    }

    public static synchronized void release() {
        try {
            if (session != null) {
                session.setActive(false);
                session.release();
                session = null;
            }
        } catch (Exception e) {
            Log.e(TAG, "MediaSession release failed", e);
        }
    }
}
