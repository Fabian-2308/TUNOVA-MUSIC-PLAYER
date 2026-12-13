
import os
import json
import time
import threading

from jnius import autoclass


PythonService = autoclass(
    'org.kivy.android.PythonService'
)

MediaPlayer = autoclass(
    'android.media.MediaPlayer'
)

AudioManager = autoclass(
    'android.media.AudioManager'
)

Environment = autoclass(
    'android.os.Environment'
)

class MusicService:

    def __init__(self):
        self.player = None
        self.current_file = None
        self.playing = False
        self.lock = threading.RLock()

    def stop(self):
        with self.lock:
            if self.player:
                try:
                    self.player.stop()
                    self.player.release()
                except Exception:
                    pass

            self.player = None
            self.playing = False

    def play(self, filepath):

        if not filepath:
            return False

        if not os.path.isfile(filepath):
            return False

        with self.lock:
            self.stop()

            try:
                self.player = MediaPlayer()
                self.player.setAudioStreamType(
                    AudioManager.STREAM_MUSIC
                )
                self.player.setDataSource(filepath)
                self.player.prepare()
                self.player.start()

                self.current_file = filepath
                self.playing = True

                return True

            except Exception as error:
                print("Playback error:", error)
                self.stop()
                return False

    def pause(self):
        with self.lock:
            if self.player and self.playing:
                self.player.pause()
                self.playing = False

    def resume(self):
        with self.lock:
            if self.player and not self.playing:
                self.player.start()
                self.playing = True

    def seek(self, position):
        with self.lock:
            if self.player:
                self.player.seekTo(int(position))

    def is_playing(self):
        with self.lock:
            try:
                return (
                    self.player is not None
                    and self.player.isPlaying()
                )
            except Exception:
                return False


def main():

    service = MusicService()

    print("TUNOVA BACKGROUND SERVICE STARTED")

    while True:
        time.sleep(1)


if __name__ == "__main__":
    main()
