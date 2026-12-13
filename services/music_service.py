
import os
import json
import socketserver
import threading

from jnius import autoclass

MediaPlayer = autoclass("android.media.MediaPlayer")
AudioManager = autoclass("android.media.AudioManager")

HOST = "127.0.0.1"
PORT = 8765


class MusicService:
    def __init__(self):
        self.player = None
        self.current_file = ""
        self.lock = threading.RLock()

    def stop(self):
        with self.lock:
            if self.player:
                try:
                    if self.player.isPlaying():
                        self.player.stop()
                except Exception:
                    pass

                try:
                    self.player.release()
                except Exception:
                    pass

            self.player = None
            self.current_file = ""

    def play(self, filepath):
        if not filepath or not os.path.isfile(filepath):
            return False

        with self.lock:
            self.stop()

            try:
                player = MediaPlayer()
                player.setAudioStreamType(
                    AudioManager.STREAM_MUSIC
                )
                player.setDataSource(filepath)
                player.prepare()
                player.start()

                self.player = player
                self.current_file = filepath
                return True

            except Exception as error:
                print("Playback error:", error)
                self.stop()
                return False

    def pause(self):
        with self.lock:
            if self.player and self.player.isPlaying():
                self.player.pause()

    def resume(self):
        with self.lock:
            if self.player:
                try:
                    if not self.player.isPlaying():
                        self.player.start()
                except Exception as error:
                    print("Resume error:", error)

    def seek(self, position):
        with self.lock:
            if self.player:
                try:
                    self.player.seekTo(
                        max(0, int(float(position) * 1000))
                    )
                except Exception as error:
                    print("Seek error:", error)

    def status(self):
        with self.lock:
            if not self.player:
                return {
                    "loaded": False,
                    "playing": False,
                    "position": 0,
                    "duration": 0
                }

            try:
                return {
                    "loaded": True,
                    "playing": bool(self.player.isPlaying()),
                    "position": self.player.getCurrentPosition() / 1000,
                    "duration": self.player.getDuration() / 1000,
                    "path": self.current_file
                }
            except Exception:
                return {
                    "loaded": False,
                    "playing": False,
                    "position": 0,
                    "duration": 0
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
                result = {"ok": music.play(command.get("path", ""))}

            elif action == "pause":
                music.pause()
                result = {"ok": True}

            elif action == "resume":
                music.resume()
                result = {"ok": True}

            elif action == "seek":
                music.seek(command.get("position", 0))
                result = {"ok": True}

            elif action == "stop":
                music.stop()
                result = {"ok": True}

            elif action == "status":
                result = music.status()

            else:
                result = {
                    "ok": False,
                    "error": "Unknown command"
                }

            self.wfile.write(
                (json.dumps(result) + "\n").encode("utf-8")
            )
            self.wfile.flush()

        except Exception as error:
            print("Command error:", error)


class MusicServer(socketserver.ThreadingTCPServer):
    allow_reuse_address = True
    daemon_threads = True


def main():
    print("TUNOVA BACKGROUND SERVICE STARTING")

    try:
        with MusicServer((HOST, PORT), CommandHandler) as server:
            print("TUNOVA SERVICE READY")
            server.serve_forever()

    except Exception as error:
        print("Service startup error:", error)

    finally:
        music.stop()


if __name__ == "__main__":
    main()
