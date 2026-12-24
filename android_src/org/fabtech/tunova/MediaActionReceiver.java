
package org.fabtech.tunova;

import android.content.BroadcastReceiver;
import android.content.Context;
import android.content.Intent;
import android.util.Log;

import java.io.OutputStream;
import java.net.Socket;

public class MediaActionReceiver extends BroadcastReceiver {

    private static final String TAG = "TunovaMediaReceiver";

    private static void sendMusicCommand(String action) {

        new Thread(() -> {

            try (Socket socket = new Socket("127.0.0.1", 8765);
                 OutputStream output = socket.getOutputStream()) {

                String message =
                        "{\"action\":\"" + action + "\"}\n";

                output.write(message.getBytes("UTF-8"));
                output.flush();

            } catch (Exception error) {

                Log.e(TAG,
                        "Could not send media command: " + action,
                        error);
            }

        }, "TunovaMediaCommand").start();
    }

    @Override
    public void onReceive(Context context, Intent intent) {

        if (intent == null || intent.getAction() == null) {
            return;
        }

        String action = intent.getAction();

        switch (action) {

            case "org.fabtech.tunova.PLAY":
                sendMusicCommand("resume");
                break;

            case "org.fabtech.tunova.PAUSE":
                sendMusicCommand("pause");
                break;

            case "org.fabtech.tunova.NEXT":
                sendMusicCommand("next");
                break;

            case "org.fabtech.tunova.PREVIOUS":
                sendMusicCommand("previous");
                break;

            default:
                Log.w(TAG, "Unknown media action: " + action);
                break;
        }
    }
}
