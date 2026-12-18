
import os
import json
import socketserver
import threading
import queue

from jnius import autoclass

MediaPlayer = autoclass("android.media.MediaPlayer")
AudioManager = autoclass("android.media.AudioManager")
PythonService = autoclass("org.kivy.android.PythonService")

TunovaMediaSession = autoclass(
    "org.fabtech.tunova.TunovaMediaSession"
)

HOST = "127.0.0.1"
PORT = 8765

events = queue.Queue()


class MusicService:

    def __init__(self):
        self.player = None
        self.current_file = ""
        self.last_error = ""

        self.title = "Tunova Music Player"
        self.artist = "Unknown Artist"
        self.album = "Tunova"
        self.cover = ""

        self.lock = threading.RLock()
        self.paused = False
        self.prepared = False

    def update_android_state(self):
        try:
            playing = False
            position = 0
            duration = 0

            with self.lock:
                player = self.player

                if player is not None and self.prepared:
                    playing = bool(player.isPlaying())
                    position = int(player.getCurrentPosition())
                    duration = int(player.getDuration())

            TunovaMediaSession.updateState(
                playing,
                max(0, position),
                max(0, duration)
            )

        except Exception as error:
            print("TUNOVA MEDIA STATE ERROR:", error)

    def update_metadata(self):
        try:
            TunovaMediaSession.updateMetadataWithArtwork(
                self.title or "Unknown Title",
                self.artist or "Unknown Artist",
                self.album or "Tunova",
                self.cover or ""
            )

        except Exception as error:
            print("TUNOVA METADATA ERROR:", error)

    def stop(self):
        with self.lock:
            old_player = self.player

            self.player = None
            self.current_file = ""
            self.paused = False
            self.prepared = False

            if old_player is not None:
                try:
                    old_player.stop()
                except Exception as error:
                    print("TUNOVA STOP WARNING:", error)

                try:
                    old_player.release()
                except Exception as error:
                    print("TUNOVA RELEASE WARNING:", error)

            self.update_android_state()

    def play(self, filepath, metadata=None):

        if not filepath or not os.path.isfile(filepath):
            self.last_error = (
                "Audio file does not exist or cannot be accessed."
            )
            return False

        with self.lock:

            self.stop()

            player = None

            try:
                metadata = metadata or {}

                self.title = (
                    metadata.get("title")
                    or os.path.splitext(
                        os.path.basename(filepath)
                    )[0]
                )

                self.artist = (
                    metadata.get("artist")
                    or "Unknown Artist"
                )

                self.album = (
                    metadata.get("album")
                    or "Tunova"
                )

                self.cover = metadata.get("cover") or ""

                player = MediaPlayer()

                player.setAudioStreamType(
                    AudioManager.STREAM_MUSIC
                )

                player.setDataSource(filepath)
                player.prepare()

                self.player = player
                self.current_file = filepath
                self.prepared = True
                self.paused = False

                player.start()

                self.last_error = ""

                self.update_metadata()
                self.update_android_state()

                print("TUNOVA PLAYING:", filepath)

                return True

            except Exception as error:

                self.last_error = str(error)

                print(
                    "TUNOVA PLAYBACK ERROR:",
                    self.last_error
                )

                if player is not None:
                    try:
                        player.release()
                    except Exception:
                        pass

                self.player = None
                self.current_file = ""
                self.prepared = False
                self.paused = False

                self.update_android_state()

                return False

    def pause(self):

        with self.lock:
            try:
                if self.player is None or not self.prepared:
                    return False

                if self.player.isPlaying():
                    self.player.pause()

                self.paused = True

                self.update_android_state()

                print("TUNOVA PAUSED")

                return True

            except Exception as error:

                self.last_error = str(error)

                print("TUNOVA PAUSE ERROR:", error)

                return False

    def resume(self):

        with self.lock:
            try:
                if self.player is None or not self.prepared:
                    return False

                if not self.player.isPlaying():
                    self.player.start()

                self.paused = False

                self.update_android_state()

                print("TUNOVA RESUMED")

                return True

            except Exception as error:

                self.last_error = str(error)

                print("TUNOVA RESUME ERROR:", error)

                return False

    def seek(self, position):

        with self.lock:
            try:
                if self.player is None or not self.prepared:
                    return False

                milliseconds = max(
                    0,
                    int(float(position) * 1000)
                )

                duration = int(self.player.getDuration())

                milliseconds = min(
                    milliseconds,
                    max(0, duration)
                )

                self.player.seekTo(milliseconds)

                self.update_android_state()

                return True

            except Exception as error:

                self.last_error = str(error)

                print("TUNOVA SEEK ERROR:", error)

                return False

    def status(self):

        with self.lock:

            if self.player is None or not self.prepared:
                return {
                    "loaded": False,
                    "playing": False,
                    "position": 0,
                    "duration": 0,
                    "path": "",
                    "paused": False,
                    "error": self.last_error
                }

            try:
                playing = bool(self.player.isPlaying())

                position = (
                    self.player.getCurrentPosition() / 1000.0
                )

                duration = (
                    self.player.getDuration() / 1000.0
                )

                return {
                    "loaded": True,
                    "playing": playing,
                    "position": position,
                    "duration": duration,
                    "path": self.current_file,
                    "paused": not playing,
                    "error": self.last_error
                }

            except Exception as error:

                self.last_error = str(error)

                print("TUNOVA STATUS ERROR:", error)

                return {
                    "loaded": False,
                    "playing": False,
                    "position": 0,
                    "duration": 0,
                    "path": "",
                    "paused": False,
                    "error": self.last_error
                }


music = MusicService()


class CommandHandler(socketserver.StreamRequestHandler):

    def handle(self):

        try:
            raw = self.rfile.readline(65536)

            if not raw:
                return

            command = json.loads(raw.decode("utf-8"))
            action = command.get("action", "")

            if action == "play":

                success = music.play(
                    command.get("path", ""),
                    command.get("metadata", {})
                )

                result = {
                    "ok": success,
                    "error": music.last_error
                }

            elif action == "pause":

                success = music.pause()

                result = {
                    "ok": success,
                    "error": music.last_error
                }

            elif action == "resume":

                success = music.resume()

                result = {
                    "ok": success,
                    "error": music.last_error
                }

            elif action == "seek":

                success = music.seek(
                    command.get("position", 0)
                )

                result = {
                    "ok": success,
                    "error": music.last_error
                }

            elif action == "stop":

                music.stop()

                result = {"ok": True}

            elif action in (
                "next",
                "previous",
                "play_pause"
            ):

                events.put(action)

                result = {"ok": True}

            elif action == "take_event":

                try:
                    result = {
                        "event": events.get_nowait()
                    }

                except queue.Empty:
                    result = {"event": None}

            elif action == "status":

                result = music.status()

            else:

                result = {
                    "ok": False,
                    "error": "Unknown command"
                }

            response = json.dumps(result) + "\n"

            self.wfile.write(response.encode("utf-8"))
            self.wfile.flush()

        except Exception as error:

            print("TUNOVA COMMAND ERROR:", error)

            try:
                response = json.dumps({
                    "ok": False,
                    "error": str(error)
                }) + "\n"

                self.wfile.write(response.encode("utf-8"))
                self.wfile.flush()

            except Exception:
                pass


class MusicServer(socketserver.ThreadingTCPServer):

    allow_reuse_address = True
    daemon_threads = True


def main():

    print("TUNOVA BACKGROUND SERVICE STARTING")

    try:
        context = PythonService.mService

        if context is not None:
            TunovaMediaSession.start(context)

        with MusicServer(
            (HOST, PORT),
            CommandHandler
        ) as server:

            print("TUNOVA SERVICE READY")

            server.serve_forever()

    except Exception as error:

        print(
            "TUNOVA SERVICE STARTUP ERROR:",
            error
        )

    finally:

        music.stop()

        try:
            TunovaMediaSession.release()
        except Exception as error:
            print("TUNOVA MEDIA SESSION RELEASE ERROR:", error)


if __name__ == "__main__":
    main()
