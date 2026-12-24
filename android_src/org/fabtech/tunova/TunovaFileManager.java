
package org.fabtech.tunova;

import android.app.Activity;
import android.content.ContentUris;
import android.content.ContentValues;
import android.database.Cursor;
import android.net.Uri;
import android.os.Build;
import android.os.Environment;
import android.provider.MediaStore;
import android.util.Log;

import java.io.File;
import java.util.ArrayList;
import java.util.Collections;

public class TunovaFileManager {

    private static final String TAG = "TunovaFileManager";
    private static final int DELETE_REQUEST_CODE = 7412;

    public static String deleteFile(Activity activity, String path) {

        if (activity == null || path == null || path.trim().isEmpty()) {
            return "Invalid file or activity.";
        }

        try {
            File target = new File(path).getCanonicalFile();

            if (!target.exists()) {
                return "File does not exist.";
            }

            // Android 11 and newer: request system approval.
            if (Build.VERSION.SDK_INT >= Build.VERSION_CODES.R) {

                Uri uri = findAudioUri(activity, target);

                if (uri == null) {
                    return "Audio file could not be found in MediaStore.";
                }

                android.app.PendingIntent pendingIntent =
                        MediaStore.createDeleteRequest(
                                activity.getContentResolver(),
                                Collections.singletonList(uri)
                        );

                activity.startIntentSenderForResult(
                        pendingIntent.getIntentSender(),
                        DELETE_REQUEST_CODE,
                        null,
                        0,
                        0,
                        0
                );

                return "Android is asking you to approve deletion.";

            }

            // Android 10: delete and request approval if required.
            if (Build.VERSION.SDK_INT == Build.VERSION_CODES.Q) {

                Uri uri = findAudioUri(activity, target);

                if (uri == null) {
                    return "Audio file could not be found in MediaStore.";
                }

                try {

                    int deleted = activity.getContentResolver().delete(
                            uri,
                            null,
                            null
                    );

                    return deleted > 0
                            ? "Song deleted successfully."
                            : "Could not delete the song.";

                } catch (SecurityException e) {

                    if (e instanceof android.app.RecoverableSecurityException) {

                        android.app.RecoverableSecurityException recoverable =
                                (android.app.RecoverableSecurityException) e;

                        activity.startIntentSenderForResult(
                                recoverable.getUserAction()
                                        .getActionIntent()
                                        .getIntentSender(),
                                DELETE_REQUEST_CODE,
                                null,
                                0,
                                0,
                                0
                        );

                        return "Android is asking you to approve deletion.";
                    }

                    throw e;
                }
            }

            // Older Android versions.
            boolean deleted = target.delete();

            return deleted
                    ? "Song deleted successfully."
                    : "Could not delete the song.";

        } catch (Exception e) {

            Log.e(TAG, "File deletion failed", e);

            return "Deletion error: " + e.getMessage();
        }
    }

    private static Uri findAudioUri(
            Activity activity,
            File target
    ) throws Exception {

        Uri collection =
                MediaStore.Audio.Media.EXTERNAL_CONTENT_URI;

        String[] projection = {
                MediaStore.Audio.Media._ID,
                MediaStore.Audio.Media.DISPLAY_NAME,
                MediaStore.Audio.Media.RELATIVE_PATH
        };

        String targetName = target.getName();

        String targetPath = target.getCanonicalPath();

        Cursor cursor = activity.getContentResolver().query(
                collection,
                projection,
                MediaStore.Audio.Media.DISPLAY_NAME + "=?",
                new String[]{targetName},
                null
        );

        if (cursor == null) {
            return null;
        }

        try {

            int idColumn = cursor.getColumnIndexOrThrow(
                    MediaStore.Audio.Media._ID
            );

            int nameColumn = cursor.getColumnIndexOrThrow(
                    MediaStore.Audio.Media.DISPLAY_NAME
            );

            int pathColumn = cursor.getColumnIndexOrThrow(
                    MediaStore.Audio.Media.RELATIVE_PATH
            );

            while (cursor.moveToNext()) {

                String name = cursor.getString(nameColumn);
                String relativePath = cursor.getString(pathColumn);

                if (name == null || relativePath == null) {
                    continue;
                }

                File candidate = new File(
                        Environment.getExternalStorageDirectory(),
                        relativePath + name
                ).getCanonicalFile();

                if (candidate.getCanonicalPath().equals(targetPath)) {

                    long id = cursor.getLong(idColumn);

                    return ContentUris.withAppendedId(
                            collection,
                            id
                    );
                }
            }

        } finally {

            cursor.close();
        }

        return null;
    }
}
