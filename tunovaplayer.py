
import os
import json
import time
import hashlib
import threading
import random
import socket

from kivy.app import App
from kivy.clock import Clock
from kivy.core.audio import SoundLoader
from kivy.core.image import Image as CoreImage
from kivy.core.window import Window
from kivy.metrics import dp
from kivy.graphics import Color, Ellipse, Line, RoundedRectangle
from kivy.uix.widget import Widget
from kivy.uix.boxlayout import BoxLayout
from kivy.uix.button import Button
from kivy.uix.behaviors import ButtonBehavior
from kivy.uix.image import Image as KivyImage
from kivy.uix.label import Label
from kivy.uix.textinput import TextInput
from kivy.uix.screenmanager import ScreenManager, Screen
from kivy.uix.scrollview import ScrollView
from kivy.uix.slider import Slider
from kivy.uix.popup import Popup

try:
    from mutagen import File as MutagenFile
    MUTAGEN_AVAILABLE = True
except ImportError:
    MUTAGEN_AVAILABLE = False

try:
    from android.permissions import request_permissions, Permission
    ANDROID_AVAILABLE = True
except ImportError:
    ANDROID_AVAILABLE = False

try:
    from jnius import autoclass
    JNIUS_AVAILABLE = True
except ImportError:
    JNIUS_AVAILABLE = False


# ============================================================
# TUNOVA MUSIC PLAYER
# Integrated background playback and Android media controls
# ============================================================

Window.clearcolor = (0.025, 0.018, 0.045, 1)

BG = (0.025, 0.018, 0.045, 1)
CARD = (0.075, 0.055, 0.115, 1)
PURPLE = (0.48, 0.18, 0.90, 1)
PINK = (0.90, 0.22, 0.65, 1)
WHITE = (0.96, 0.94, 1, 1)
GREY = (0.60, 0.57, 0.68, 1)

STORAGE = "/storage/emulated/0"

FORMATS = (
    ".mp3", ".wav", ".m4a", ".aac",
    ".flac", ".ogg", ".wma", ".opus"
)


# ============================================================
# BUTTONS AND UI HELPERS
# ============================================================

class RoundedButton(Button):

    def __init__(self, **kwargs):

        self._normal_color = kwargs.pop(
            "button_color", PURPLE
        )

        self._pressed_color = kwargs.pop(
            "pressed_color",
            (0.34, 0.10, 0.68, 1)
        )

        kwargs.setdefault("background_normal", "")
        kwargs.setdefault("background_down", "")
        kwargs.setdefault("background_color", (0, 0, 0, 0))
        kwargs.setdefault("color", WHITE)
        kwargs.setdefault("bold", True)

        super().__init__(**kwargs)

        with self.canvas.before:

            self._button_color_instruction = Color(
                *self._normal_color
            )

            self._button_shape = RoundedRectangle(
                pos=self.pos,
                size=self.size,
                radius=[dp(13)]
            )

        self.bind(
            pos=self._sync_shape,
            size=self._sync_shape,
            state=self._sync_state
        )

    def _sync_shape(self, *_):

        self._button_shape.pos = self.pos
        self._button_shape.size = self.size

    def _sync_state(self, *_):

        self._button_color_instruction.rgba = (
            self._pressed_color
            if self.state == "down"
            else self._normal_color
        )


def make_button(
    text,
    callback=None,
    height=45,
    color=PURPLE,
    font_size=13
):

    btn = RoundedButton(
        text=text,
        size_hint_y=None,
        height=dp(height),
        button_color=color,
        font_size=dp(font_size)
    )

    if callback:
        btn.bind(on_release=callback)

    return btn


def make_label(
    text,
    size=14,
    color=WHITE,
    bold=False,
    height=35
):

    return Label(
        text=text,
        font_size=dp(size),
        color=color,
        bold=bold,
        size_hint_y=None,
        height=dp(height),
        halign="center",
        valign="middle"
    )


def card_background(widget, color=CARD):

    with widget.canvas.before:

        Color(*color)

        widget.bg = RoundedRectangle(
            pos=widget.pos,
            size=widget.size,
            radius=[dp(14)]
        )

    widget.bind(
        pos=lambda obj, value: setattr(obj.bg, "pos", value),
        size=lambda obj, value: setattr(obj.bg, "size", value)
    )


# ============================================================
# CIRCULAR WAVEFORM ARTWORK
# ============================================================

class CircularArtwork(Widget):

    def __init__(self, **kwargs):

        super().__init__(**kwargs)

        self.texture = None

        self.bind(
            pos=self.draw_artwork,
            size=self.draw_artwork
        )

    def set_artwork(self, path):

        self.texture = None

        if path and os.path.isfile(path):

            try:
                self.texture = CoreImage(path).texture

            except Exception as error:
                print("Artwork loading error:", error)

        self.draw_artwork()

    def draw_artwork(self, *args):

        self.canvas.clear()

        side = min(
            self.width,
            self.height,
            dp(310)
        )

        if side <= 0:
            return

        x = self.center_x - side / 2
        y = self.center_y - side / 2

        with self.canvas:

            if self.texture:

                Color(1, 1, 1, 1)

                Ellipse(
                    pos=(x, y),
                    size=(side, side),
                    texture=self.texture
                )

            else:

                Color(0.25, 0.08, 0.48, 1)

                Ellipse(
                    pos=(x, y),
                    size=(side, side)
                )

                Color(0.85, 0.18, 0.60, 0.65)

                Ellipse(
                    pos=(
                        x + side * 0.15,
                        y + side * 0.15
                    ),
                    size=(
                        side * 0.70,
                        side * 0.70
                    )
                )

                heights = [
                    .18, .28, .42, .58, .35,
                    .70, .85, .45, .30, .65,
                    .92, .52, .38, .72, .48,
                    .30, .55, .40, .25
                ]

                Color(1, 0.58, 0.90, 0.95)

                for i, h in enumerate(heights):

                    px = (
                        self.center_x
                        - side * .31
                        + (i * side * .62 / len(heights))
                    )

                    half = side * h * .27

                    Line(
                        points=[
                            px,
                            self.center_y - half,
                            px,
                            self.center_y + half
                        ],
                        width=dp(3)
                    )


# ============================================================
# FALLBACK AUDIO ENGINE
# ============================================================

class AudioEngine:

    def __init__(self):

        self.native = False
        self.player = None
        self.sound = None
        self.duration = 0.0
        self.paused = False
        self.loaded = False
        self.last_error = ""

        if JNIUS_AVAILABLE:

            try:
                self.MediaPlayer = autoclass(
                    "android.media.MediaPlayer"
                )

                self.native = True

            except Exception as error:

                self.last_error = str(error)

                print(
                    "Android MediaPlayer unavailable:",
                    error
                )

    def load_and_play(self, path):

        self.stop()
        self.last_error = ""

        if not path or not os.path.isfile(path):

            self.last_error = (
                "Audio file does not exist or is not readable."
            )

            return False

        if self.native:

            player = None

            try:

                player = self.MediaPlayer()

                player.setAudioStreamType(3)

                player.setDataSource(path)
                player.prepare()
                player.start()

                self.player = player

                self.duration = max(
                    0.0,
                    player.getDuration() / 1000.0
                )

                self.paused = False
                self.loaded = True

                return True

            except Exception as error:

                self.last_error = (
                    "Android MediaPlayer: " + str(error)
                )

                print(self.last_error)

                if player is not None:

                    try:
                        player.release()
                    except Exception:
                        pass

                self.player = None

        try:

            sound = SoundLoader.load(path)

            if sound is None:

                self.last_error += (
                    " | Kivy SoundLoader could not decode this file."
                )

                return False

            sound.play()

            self.sound = sound
            self.duration = float(sound.length or 0)
            self.paused = False
            self.loaded = True

            return True

        except Exception as error:

            self.last_error += (
                " | Kivy audio: " + str(error)
            )

            print("Kivy audio playback error:", error)

            return False

    def get_position(self):

        if not self.loaded:
            return 0.0

        try:

            if self.native and self.player:

                return max(
                    0.0,
                    self.player.getCurrentPosition() / 1000.0
                )

            if self.sound:

                return max(
                    0.0,
                    float(self.sound.get_pos() or 0)
                )

        except Exception as error:

            print("Get position error:", error)

        return 0.0

    def get_duration(self):

        if not self.loaded:
            return 0.0

        try:

            if self.native and self.player:

                return max(
                    0.0,
                    self.player.getDuration() / 1000.0
                )

            if self.sound:

                return max(
                    0.0,
                    float(self.sound.length or self.duration)
                )

        except Exception:
            pass

        return self.duration

    def is_playing(self):

        if not self.loaded or self.paused:
            return False

        try:

            if self.native and self.player:
                return bool(self.player.isPlaying())

            if self.sound:
                return self.sound.state == "play"

        except Exception:
            pass

        return False

    def pause(self):

        if not self.loaded:
            return

        try:

            if self.native and self.player:

                if self.player.isPlaying():
                    self.player.pause()

            elif self.sound:

                self.sound.stop()

            self.paused = True

        except Exception as error:

            print("Pause error:", error)

    def resume(self, position=None):

        if not self.loaded:
            return False

        try:

            if self.native and self.player:

                if position is not None:

                    self.player.seekTo(
                        int(max(0, position) * 1000)
                    )

                self.player.start()

            elif self.sound:

                if position is not None:
                    self.sound.seek(max(0, position))

                self.sound.play()

            self.paused = False

            return True

        except Exception as error:

            print("Resume error:", error)

            return False

    def seek(self, position):

        if not self.loaded:
            return

        position = max(
            0.0,
            min(
                float(position),
                self.get_duration() or 0
            )
        )

        try:

            if self.native and self.player:

                self.player.seekTo(
                    int(position * 1000)
                )

            elif self.sound:

                self.sound.seek(position)

        except Exception as error:

            print("Seek error:", error)

    def stop(self):

        try:

            if self.native and self.player:

                try:

                    if self.player.isPlaying():
                        self.player.stop()

                except Exception:
                    pass

                try:
                    self.player.release()
                except Exception:
                    pass

            elif self.sound:

                self.sound.stop()

        except Exception as error:

            print("Stop error:", error)

        finally:

            self.player = None
            self.sound = None
            self.duration = 0.0
            self.paused = False
            self.loaded = False


# ============================================================
# ANDROID BACKGROUND AUDIO SERVICE CLIENT
# ============================================================

class BackgroundAudioEngine:

    HOST = "127.0.0.1"
    PORT = 8765

    def __init__(self):

        self._loaded = False
        self._playing = False
        self._position = 0.0
        self._duration = 0.0
        self._path = ""

        self._lock = threading.RLock()
        self._running = True

        self.started = False
        self.last_error = ""

        self.media_action_callback = None

        if not JNIUS_AVAILABLE:
            return

        try:

            Service = autoclass(
                "org.fabtech.tunova.ServiceMusicservice"
            )

            Activity = autoclass(
                "org.kivy.android.PythonActivity"
            )

            Service.start(
                Activity.mActivity,
                ""
            )

            self.started = True

            self._poll_thread = threading.Thread(
                target=self._poll_status,
                daemon=True
            )

            self._poll_thread.start()

        except Exception as error:

            self.last_error = str(error)

            print(
                "Background service start failed:",
                error
            )

            self.started = False

    @property
    def loaded(self):

        with self._lock:
            return self._loaded

    def set_media_action_callback(self, callback):

        self.media_action_callback = callback

    def _request(self, action, **values):

        payload = {
            "action": action
        }

        payload.update(values)

        raw = (
            json.dumps(payload) + "\n"
        ).encode("utf-8")

        with socket.create_connection(
            (self.HOST, self.PORT),
            timeout=2.0
        ) as connection:

            connection.settimeout(
                20.0 if action == "play" else 2.0
            )

            connection.sendall(raw)

            response = b""

            while not response.endswith(b"\n"):

                chunk = connection.recv(4096)

                if not chunk:
                    break

                response += chunk

        if not response:

            raise RuntimeError(
                "Background service returned no response"
            )

        return json.loads(
            response.decode("utf-8")
        )

    def _wait_for_service(self, seconds=8.0):

        deadline = time.time() + seconds

        while time.time() < deadline:

            try:

                self._request("status")

                return True

            except Exception:

                time.sleep(0.25)

        return False

    def _handle_media_event(self):

        try:

            result = self._request("take_event")

            action = result.get("event")

            if action and self.media_action_callback:

                Clock.schedule_once(
                    lambda dt, a=action:
                    self.media_action_callback(a),
                    0
                )

        except Exception:
            pass

    def _poll_status(self):

        while self._running:

            try:

                status = self._request("status")

                with self._lock:

                    self._loaded = bool(
                        status.get("loaded", False)
                    )

                    self._playing = bool(
                        status.get("playing", False)
                    )

                    self._position = float(
                        status.get("position", 0) or 0
                    )

                    self._duration = float(
                        status.get("duration", 0) or 0
                    )

                    self._path = (
                        status.get("path", "") or ""
                    )

                self._handle_media_event()

            except Exception:
                pass

            time.sleep(0.4)

    def load_and_play(self, path, metadata=None):

        if not self.started or not os.path.isfile(path):
            return False

        if not self._wait_for_service():

            self.last_error = (
                "Background audio service did not become ready."
            )

            print(self.last_error)

            return False

        try:

            result = self._request(
                "play",
                path=path,
                metadata=metadata or {}
            )

            ok = bool(result.get("ok", False))

            if not ok:

                self.last_error = result.get(
                    "error",
                    "Background service could not play the file."
                )

                print(
                    "Background playback error:",
                    self.last_error
                )

            if ok:

                with self._lock:

                    self._loaded = True
                    self._playing = True
                    self._position = 0.0
                    self._path = path

            return ok

        except Exception as error:

            self.last_error = str(error)

            print(
                "Background play command failed:",
                error
            )

            return False

    def get_position(self):

        with self._lock:
            return self._position

    def get_duration(self):

        with self._lock:
            return self._duration

    def is_playing(self):

        with self._lock:
            return self._playing

    def pause(self):

        try:

            self._request("pause")

            with self._lock:
                self._playing = False

        except Exception as error:

            print("Background pause failed:", error)

    def resume(self, position=None):

        try:

            if position is not None:
                self.seek(position)

            self._request("resume")

            with self._lock:
                self._playing = True

            return True

        except Exception as error:

            print("Background resume failed:", error)

            return False

    def seek(self, position):

        try:

            position = max(
                0.0,
                float(position)
            )

            self._request(
                "seek",
                position=position
            )

            with self._lock:
                self._position = position

        except Exception as error:

            print("Background seek failed:", error)

    def stop(self):

        if not self.started:
            return

        try:

            self._request("stop")

        except Exception as error:

            print("Background stop failed:", error)

        with self._lock:

            self._loaded = False
            self._playing = False
            self._position = 0.0
            self._duration = 0.0
            self._path = ""

    def shutdown_client(self):

        self._running = False


# ============================================================
# HYBRID AUDIO ENGINE
# ============================================================

class HybridAudioEngine:

    def __init__(self):

        self.background = BackgroundAudioEngine()
        self.fallback = AudioEngine()

        self.active = None
        self.last_error = ""

    @property
    def loaded(self):

        return bool(
            self.active is not None
            and self.active.loaded
        )

    def set_media_action_callback(self, callback):

        self.background.set_media_action_callback(
            callback
        )

    def load_and_play(self, path, metadata=None):

        self.stop()
        self.last_error = ""

        if self.background.started:

            try:

                if self.background.load_and_play(
                    path,
                    metadata
                ):

                    self.active = self.background

                    print(
                        "TUNOVA: foreground-service playback active."
                    )

                    return True

                self.last_error = (
                    self.background.last_error
                )

            except Exception as error:

                self.last_error = (
                    "Background playback: " + str(error)
                )

                print(self.last_error)

        try:

            if self.fallback.load_and_play(path):

                self.active = self.fallback

                print(
                    "TUNOVA: normal MediaPlayer fallback active."
                )

                return True

            if self.fallback.last_error:

                self.last_error += (
                    " | " + self.fallback.last_error
                )

        except Exception as error:

            self.last_error += (
                " | Fallback playback: " + str(error)
            )

            print(self.last_error)

        if not self.last_error:

            self.last_error = (
                "Both playback engines failed to open this file."
            )

        return False

    def get_position(self):

        return (
            self.active.get_position()
            if self.active else 0.0
        )

    def get_duration(self):

        return (
            self.active.get_duration()
            if self.active else 0.0
        )

    def is_playing(self):

        return (
            self.active.is_playing()
            if self.active else False
        )

    
def pause(self):

    try:
        if self.active:
            result = self.active.pause()

            if result is False:
                return False

            return True

        return False

    except Exception as error:
        print("TUNOVA HYBRID PAUSE ERROR:", error)
        return False


def resume(self, position=None):

    try:
        if self.active:
            return bool(self.active.resume(position))

        return False

    except Exception as error:
        print("TUNOVA HYBRID RESUME ERROR:", error)
        return False
        

    def seek(self, position):

        if self.active:
            self.active.seek(position)

    def stop(self):

        try:
            self.background.stop()

        except Exception as error:
            print("Background stop error:", error)

        try:
            self.fallback.stop()

        except Exception as error:
            print("Fallback stop error:", error)

        self.active = None

    def shutdown(self):

        try:
            self.background.shutdown_client()

        except Exception:
            pass


# ============================================================
# MAIN APPLICATION
# ============================================================

class TunovaMusicPlayer(App):

    def build(self):

        self.title = "TUNOVA MUSIC PLAYER"

        self.songs = []

        self.audio = HybridAudioEngine()

        self.audio.set_media_action_callback(
            self.handle_media_action
        )

        print(
            "TUNOVA hybrid audio engine initialized."
        )

        self.current_index = -1

        self.favorites = []
        self.recent = []
        self.playlists = {}

        self.paused = False
        self.shuffle = False
        self.repeat = False

        self.scanning = False
        self.scan_thread = None

        self.is_seeking = False
        self.last_error = ""

        self.load_data()

        self.manager = ScreenManager()

        self.library = LibraryScreen(
            name="library"
        )

        self.player = PlayerScreen(
            name="player"
        )

        self.manager.add_widget(self.library)
        self.manager.add_widget(self.player)

        Clock.schedule_interval(
            self.update_playback,
            0.3
        )

        Clock.schedule_once(
            self.startup_scan,
            1.0
        )

        return self.manager

    # ---------------------- MEDIA CONTROLS --------------------

    def handle_media_action(self, action):

        print(
            "TUNOVA MEDIA ACTION:",
            action
        )

        if action == "next":

            self.next_song()

        elif action == "previous":

            self.previous_song()

        elif action == "play_pause":

            self.toggle_playback()

    # ---------------------- PERMISSIONS -----------------------

    def startup_scan(self, dt):

        if ANDROID_AVAILABLE:

            try:

                perms = []

                try:
                    perms.append(
                        Permission.READ_MEDIA_AUDIO
                    )
                except Exception:
                    pass

                try:
                    perms.append(
                        Permission.READ_EXTERNAL_STORAGE
                    )
                except Exception:
                    pass

                try:
                    perms.append(
                        Permission.POST_NOTIFICATIONS
                    )
                except Exception:
                    pass

                if perms:

                    request_permissions(
                        perms,
                        self.permission_callback
                    )

                else:

                    self.scan_music()

            except Exception as error:

                print(
                    "Permission request error:",
                    error
                )

                self.scan_music()

        else:

            self.scan_music()

    def permission_callback(
        self,
        permissions,
        results
    ):

        Clock.schedule_once(
            lambda dt: self.scan_music(),
            0.4
        )

    # ---------------------- LOCAL DATA ------------------------

    def load_data(self):

        self.data_file = os.path.join(
            self.user_data_dir,
            "tunova_data.json"
        )

        try:

            with open(
                self.data_file,
                "r",
                encoding="utf-8"
            ) as file:

                data = json.load(file)

            self.favorites = data.get(
                "favorites", []
            )

            self.recent = data.get(
                "recent", []
            )

            self.playlists = data.get(
                "playlists", {}
            )

        except Exception:

            self.favorites = []
            self.recent = []
            self.playlists = {}

    def save_data(self):

        data = {
            "favorites": self.favorites,
            "recent": self.recent[-100:],
            "playlists": self.playlists
        }

        try:

            os.makedirs(
                self.user_data_dir,
                exist_ok=True
            )

            temp = self.data_file + ".tmp"

            with open(
                temp,
                "w",
                encoding="utf-8"
            ) as file:

                json.dump(
                    data,
                    file,
                    indent=2
                )

            os.replace(
                temp,
                self.data_file
            )

        except Exception as error:

            print(
                "Save data error:",
                error
            )

    # ---------------------- MUSIC SCANNER ---------------------

    def scan_music(self):

        if self.scanning:
            return

        self.scanning = True

        self.library.status.text = (
            "Searching for music..."
        )

        self.scan_thread = threading.Thread(
            target=self._scan_worker,
            daemon=True
        )

        self.scan_thread.start()

    def _scan_worker(self):

        found = []

        if not os.path.isdir(STORAGE):

            Clock.schedule_once(
                lambda dt: self._scan_finished(
                    [],
                    "Phone storage is not accessible. Check file permission."
                ),
                0
            )

            return

        try:

            for root, dirs, files in os.walk(STORAGE):

                dirs[:] = [
                    d for d in dirs
                    if d != "Android"
                    and not d.startswith(".")
                ]

                for filename in files:

                    if filename.lower().endswith(FORMATS):

                        path = os.path.join(
                            root,
                            filename
                        )

                        try:

                            found.append(
                                self.read_metadata(path)
                            )

                        except Exception as error:

                            print(
                                "Skipping file:",
                                path,
                                error
                            )

        except Exception as error:

            print(
                "Scanner error:",
                error
            )

        found.sort(
            key=lambda item: item["title"].lower()
        )

        Clock.schedule_once(
            lambda dt: self._scan_finished(
                found,
                None
            ),
            0
        )

    def _scan_finished(
        self,
        found,
        error_message
    ):

        self.songs = found

        valid = {
            song["path"]
            for song in found
        }

        self.favorites = [
            p for p in self.favorites
            if p in valid
        ]

        self.recent = [
            p for p in self.recent
            if p in valid
        ]

        for name in list(self.playlists):

            self.playlists[name] = [
                p for p in self.playlists[name]
                if p in valid
            ]

        self.save_data()

        self.scanning = False

        if error_message:

            self.library.status.text = error_message

        else:

            self.library.status.text = (
                f"{len(found)} songs found on this phone"
            )

        self.library.refresh_list()

    def read_metadata(self, path):

        title = os.path.splitext(
            os.path.basename(path)
        )[0]

        artist = "Unknown Artist"
        album = "Unknown Album"
        duration = 0.0
        cover = None

        if MUTAGEN_AVAILABLE:

            try:

                audio = MutagenFile(path)

                if audio:

                    tags = audio.tags or {}

                    def get_tag(*names):

                        for name in names:

                            value = tags.get(name)

                            if value:

                                try:
                                    value = value[0]
                                except Exception:
                                    pass

                                return str(value)

                        return None

                    title = (
                        get_tag(
                            "title",
                            "TIT2",
                            "\xa9nam"
                        )
                        or title
                    )

                    artist = (
                        get_tag(
                            "artist",
                            "TPE1",
                            "\xa9ART"
                        )
                        or artist
                    )

                    album = (
                        get_tag(
                            "album",
                            "TALB",
                            "\xa9alb"
                        )
                        or album
                    )

                    try:

                        duration = float(
                            audio.info.length or 0
                        )

                    except Exception:

                        duration = 0.0

                    cover = self.extract_cover(
                        path,
                        audio
                    )

            except Exception as error:

                print(
                    "Metadata read error:",
                    error
                )

        return {
            "title": title,
            "artist": artist,
            "album": album,
            "duration": duration,
            "cover": cover,
            "path": path
        }

    def extract_cover(self, path, audio):

        try:

            tags = audio.tags

            if not tags:
                return None

            pictures = []

            if hasattr(tags, "getall"):

                pictures = tags.getall("APIC")

            if not pictures and hasattr(
                tags,
                "pictures"
            ):

                pictures = tags.pictures

            if not pictures:

                try:
                    pictures = tags.get("covr", [])
                except Exception:
                    pictures = []

            if not pictures:
                return None

            picture = pictures[0]

            data = getattr(
                picture,
                "data",
                picture
            )

            if not isinstance(data, bytes):
                data = bytes(data)

            folder = os.path.join(
                self.user_data_dir,
                "covers"
            )

            os.makedirs(
                folder,
                exist_ok=True
            )

            filename = (
                hashlib.md5(
                    path.encode("utf-8")
                ).hexdigest()
                + ".jpg"
            )

            cover_path = os.path.join(
                folder,
                filename
            )

            if not os.path.isfile(cover_path):

                with open(
                    cover_path,
                    "wb"
                ) as file:

                    file.write(data)

            return cover_path

        except Exception as error:

            print(
                "Artwork extraction error:",
                error
            )

            return None

    # ---------------------- PLAYBACK ---------------------------

    def play_song(self, index):

        if not self.songs:

            self.library.status.text = (
                "No songs found. Check storage permission."
            )

            return

        index = index % len(self.songs)

        song = self.songs[index]

        if not os.path.isfile(song["path"]):

            self.library.status.text = (
                "This audio file cannot be found."
            )

            return

        self.audio.stop()

        self.library.status.text = (
            "Opening: " + song["title"]
        )

        metadata = {
            "title": song.get(
                "title",
                "Unknown Title"
            ),
            "artist": song.get(
                "artist",
                "Unknown Artist"
            ),
            "album": song.get(
                "album",
                "Tunova"
            ),
            "cover": song.get("cover") or ""
        }

        success = self.audio.load_and_play(
            song["path"],
            metadata
        )

        if not success:

            self.library.status.text = (
                "Playback failed. Check the file or player."
            )

            self.last_error = (
                str(
                    getattr(
                        self.audio,
                        "last_error",
                        "Playback failed."
                    )
                )
                + "\nFile: "
                + song["path"]
            )

            print("TUNOVA PLAYBACK FAILURE:")
            print(self.last_error)

            return

        self.current_index = index
        self.paused = False

        path = song["path"]

        self.recent = [
            p for p in self.recent
            if p != path
        ]

        self.recent.append(path)
        self.recent = self.recent[-100:]

        self.save_data()

        self.player.update_song(song)

        self.manager.current = "player"

        self.library.status.text = (
            "Now playing: " + song["title"]
        )

        self.update_playback_buttons()

        print(
            "TUNOVA playing:",
            song["path"]
        )

    def get_position(self):

        return self.audio.get_position()


def toggle_playback(self):

    try:
        if not self.audio.loaded:

            if self.current_index >= 0:
                self.play_song(self.current_index)
            else:
                self.library.status.text = (
                    "Choose a song first."
                )

            return

        if self.audio.is_playing():

            success = self.audio.pause()

            if success is not False:
                self.paused = True

        else:

            position = self.audio.get_position()

            success = self.audio.resume(position)

            if success:
                self.paused = False

        self.update_playback_buttons()

    except Exception as error:

        print("TUNOVA PLAYBACK CONTROL ERROR:", error)

        try:
            self.library.status.text = (
                "Playback control failed. Try again."
            )
        except Exception:
            pass


    def update_playback_buttons(self):

        icon = (
            "PLAY"
            if self.paused
            else "PAUSE"
        )

        self.player.play_button.text = icon

        self.library.mini_play.text = icon

    def seek_song(self, position):

        if not self.audio.loaded:
            return

        self.audio.seek(position)

    def update_playback(self, dt):

        if (
            not self.audio.loaded
            or self.current_index < 0
        ):

            return

        # Synchronize UI with actual playback state.
        self.paused = not self.audio.is_playing()

        self.update_playback_buttons()

        duration = self.audio.get_duration()
        position = self.audio.get_position()

        if duration > 0:

            self.player.update_progress(
                position,
                duration
            )

            if (
                not self.paused
                and position >= duration - 0.35
            ):

                self.next_song()

        self.library.update_mini_player()

    def next_song(self):

        if not self.songs:
            return

        if self.repeat and self.current_index >= 0:

            self.play_song(
                self.current_index
            )

            return

        if self.shuffle and len(self.songs) > 1:

            choices = [
                i for i in range(len(self.songs))
                if i != self.current_index
            ]

            self.play_song(
                random.choice(choices)
            )

            return

        self.play_song(
            (self.current_index + 1)
            % len(self.songs)
        )

    def previous_song(self):

        if not self.songs:
            return

        if (
            self.audio.loaded
            and self.audio.get_position() > 3
        ):

            self.seek_song(0)

            return

        self.play_song(
            (self.current_index - 1)
            % len(self.songs)
        )

    def stop_music(self):

        self.audio.stop()

        self.paused = False
        self.current_index = -1

        self.update_playback_buttons()

        self.library.update_mini_player()

    def on_stop(self):

        try:
            self.audio.shutdown()
        except Exception:
            pass


# ============================================================
# LIBRARY SCREEN
# ============================================================

class SongRow(ButtonBehavior, BoxLayout):

    def __init__(
        self,
        song,
        on_tap,
        active=False,
        **kwargs
    ):

        super().__init__(
            orientation="horizontal",
            size_hint_y=None,
            height=dp(76),
            padding=[dp(10), dp(7)],
            spacing=dp(11),
            **kwargs
        )

        self.song = song
        self.is_active = active

        self._normal = (
            0.105, 0.075, 0.19, 1
        )

        self._active = (
            0.20, 0.09, 0.34, 1
        )

        self._pressed = (
            0.28, 0.12, 0.44, 1
        )

        with self.canvas.before:

            self._bg_color = Color(
                *(self._active if active else self._normal)
            )

            self._bg_rect = RoundedRectangle(
                pos=self.pos,
                size=self.size,
                radius=[dp(16)]
            )

        self.bind(
            pos=self._sync_bg,
            size=self._sync_bg,
            state=self._sync_state
        )

        self.bind(
            on_release=lambda *_: on_tap(song)
        )

        cover_box = BoxLayout(
            size_hint=(None, 1),
            width=dp(58)
        )

        if (
            song.get("cover")
            and os.path.isfile(song["cover"])
        ):

            cover = KivyImage(
                source=song["cover"],
                size_hint=(None, None),
                size=(dp(54), dp(54)),
                pos_hint={"center_y": 0.5}
            )

            cover_box.add_widget(cover)

        else:

            art = Label(
                text="MUSIC",
                font_size=dp(10),
                bold=True,
                color=(0.95, 0.68, 1, 1),
                size_hint=(None, None),
                size=(dp(54), dp(54))
            )

            with art.canvas.before:

                Color(
                    0.31, 0.12, 0.48, 1
                )

                art._tile = RoundedRectangle(
                    pos=art.pos,
                    size=art.size,
                    radius=[dp(12)]
                )

            art.bind(
                pos=lambda w, v: setattr(
                    w._tile,
                    "pos",
                    v
                ),
                size=lambda w, v: setattr(
                    w._tile,
                    "size",
                    v
                )
            )

            cover_box.add_widget(art)

        self.add_widget(cover_box)

        details = BoxLayout(
            orientation="vertical",
            spacing=dp(2)
        )

        title = Label(
            text=song.get(
                "title",
                "Unknown title"
            ),
            color=WHITE,
            bold=True,
            font_size=dp(13),
            halign="left",
            valign="middle",
            shorten=True,
            shorten_from="center",
            size_hint_y=0.58
        )

        title.bind(
            size=lambda w, *_: setattr(
                w,
                "text_size",
                w.size
            )
        )

        artist = Label(
            text=song.get(
                "artist",
                "Unknown Artist"
            ),
            color=GREY,
            font_size=dp(11),
            halign="left",
            valign="middle",
            shorten=True,
            shorten_from="right",
            size_hint_y=0.42
        )

        artist.bind(
            size=lambda w, *_: setattr(
                w,
                "text_size",
                w.size
            )
        )

        details.add_widget(title)
        details.add_widget(artist)

        self.add_widget(details)

        duration = song.get(
            "duration",
            0
        ) or 0

        mins, secs = divmod(
            max(0, int(duration)),
            60
        )

        self.add_widget(
            Label(
                text=(
                    f"{mins:02d}:{secs:02d}"
                    if duration
                    else "--:--"
                ),
                color=(0.70, 0.62, 0.82, 1),
                font_size=dp(10),
                size_hint=(None, 1),
                width=dp(42)
            )
        )

    def _sync_bg(self, *_):

        self._bg_rect.pos = self.pos
        self._bg_rect.size = self.size

    def _sync_state(self, *_):

        if self.state == "down":

            self._bg_color.rgba = self._pressed

        else:

            self._bg_color.rgba = (
                self._active
                if getattr(self, "is_active", False)
                else self._normal
            )


class LibraryScreen(Screen):

    def __init__(self, **kwargs):

        super().__init__(**kwargs)

        self.mode = "all"
        self.group_filter = None
        self.search_value = ""
        self._last_displayed_songs = []

        root = BoxLayout(
            orientation="vertical",
            padding=[
                dp(15),
                dp(10),
                dp(15),
                dp(8)
            ],
            spacing=dp(8)
        )

        header = BoxLayout(
            size_hint_y=None,
            height=dp(48),
            spacing=dp(8)
        )

        brand = Label(
            text="[b]TUNOVA[/b]",
            markup=True,
            color=WHITE,
            font_size=dp(25),
            halign="left",
            valign="middle"
        )

        brand.bind(
            size=lambda w, *_: setattr(
                w,
                "text_size",
                w.size
            )
        )

        header.add_widget(brand)

        header.add_widget(
            make_button(
                "MUSIC",
                self.open_player,
                42,
                (0.20, 0.08, 0.36, 1),
                11
            )
        )

        root.add_widget(header)

        tagline = Label(
            text="FEEL THE SOUND. LIVE THE MOMENT.",
            color=(0.67, 0.61, 0.78, 1),
            font_size=dp(10),
            size_hint_y=None,
            height=dp(22)
        )

        root.add_widget(tagline)

        self.search = TextInput(
            hint_text="Search songs, artists or albums",
            multiline=False,
            size_hint_y=None,
            height=dp(48),
            background_normal="",
            background_active="",
            background_color=(0.10, 0.075, 0.18, 1),
            foreground_color=WHITE,
            cursor_color=(0.78, 0.43, 1, 1),
            hint_text_color=(0.60, 0.55, 0.70, 1),
            padding=[dp(14), dp(13)]
        )

        self.search.bind(
            text=self.on_search
        )

        root.add_widget(self.search)

        nav_scroll = ScrollView(
            size_hint_y=None,
            height=dp(43),
            do_scroll_x=True,
            do_scroll_y=False,
            bar_width=0
        )

        nav = BoxLayout(
            orientation="horizontal",
            size_hint=(None, 1),
            width=dp(760),
            spacing=dp(7)
        )

        for title, mode in [
            ("FOR YOU", "all"),
            ("SONGS", "songs"),
            ("PLAYLISTS", "playlists"),
            ("FOLDERS", "folders"),
            ("ALBUMS", "albums"),
            ("ARTISTS", "artists"),
            ("FAVOURITES", "favorites"),
            ("RECENT", "recent")
        ]:

            nav.add_widget(
                make_button(
                    title,
                    lambda x, m=mode: self.change_mode(m),
                    41,
                    (
                        (0.36, 0.12, 0.72, 1)
                        if mode == self.mode
                        else (0.10, 0.075, 0.18, 1)
                    ),
                    9
                )
            )

        nav_scroll.add_widget(nav)

        root.add_widget(nav_scroll)

        self.nav = nav

        self.status = Label(
            text="Preparing your music library...",
            color=(0.68, 0.63, 0.76, 1),
            font_size=dp(11),
            size_hint_y=None,
            height=dp(25)
        )

        root.add_widget(self.status)

        self.scroll = ScrollView(
            bar_width=dp(2),
            bar_color=(0.45, 0.20, 0.80, 0.8)
        )

        self.song_list = BoxLayout(
            orientation="vertical",
            size_hint_y=None,
            spacing=dp(9),
            padding=[
                dp(1),
                dp(3),
                dp(1),
                dp(12)
            ]
        )

        self.song_list.bind(
            minimum_height=self.song_list.setter("height")
        )

        self.scroll.add_widget(self.song_list)

        root.add_widget(self.scroll)

        self.mini = BoxLayout(
            size_hint_y=None,
            height=dp(62),
            padding=[dp(10), dp(6)],
            spacing=dp(9)
        )

        card_background(
            self.mini,
            (0.13, 0.075, 0.23, 1)
        )

        self.mini_title = Label(
            text="Nothing playing",
            color=WHITE,
            font_size=dp(12),
            halign="left",
            valign="middle",
            shorten=True,
            shorten_from="center"
        )

        self.mini_title.bind(
            size=lambda w, *_: setattr(
                w,
                "text_size",
                w.size
            )
        )

        self.mini.add_widget(self.mini_title)

        self.mini_play = make_button(
            "PLAY",
            self.toggle_mini_play,
            44,
            PURPLE,
            11
        )

        self.mini.add_widget(self.mini_play)

        self.mini_open = make_button(
            "OPEN",
            self.open_player,
            44,
            (0.10, 0.075, 0.18, 1),
            10
        )

        self.mini.add_widget(self.mini_open)

        root.add_widget(self.mini)

        bottom = BoxLayout(
            size_hint_y=None,
            height=dp(46),
            spacing=dp(6)
        )

        for title, mode in [
            ("HOME", "all"),
            ("SONGS", "songs"),
            ("FAVOURITES", "favorites"),
            ("PLAYLISTS", "playlists")
        ]:

            bottom.add_widget(
                make_button(
                    title,
                    lambda x, m=mode: self.change_mode(m),
                    43,
                    (0.10, 0.075, 0.18, 1),
                    9
                )
            )

        root.add_widget(bottom)

        self.add_widget(root)

    def change_mode(self, mode):

        self.mode = mode
        self.group_filter = None
        self.search.text = ""
        self.search_value = ""

        self.refresh_list()

    def on_search(self, instance, value):

        self.search_value = value.lower().strip()

        self.refresh_list()

    def open_player(self, instance=None):

        app = App.get_running_app()

        if app.audio.loaded:

            app.manager.current = "player"

        elif app.songs:

            app.play_song(0)

    def toggle_mini_play(self, instance):

        app = App.get_running_app()

        if app.audio.loaded:

            app.toggle_playback()

        elif app.songs:

            app.play_song(0)

    def _filtered_songs(self):

        app = App.get_running_app()

        songs = list(app.songs)

        if self.mode == "favorites":

            songs = [
                s for s in songs
                if s["path"] in app.favorites
            ]

        elif self.mode == "recent":

            by_path = {
                s["path"]: s
                for s in app.songs
            }

            songs = [
                by_path[p]
                for p in reversed(app.recent)
                if p in by_path
            ]

        elif self.mode == "playlists":

            return []

        elif self.mode in (
            "folders",
            "artists",
            "albums"
        ):

            return []

        if self.group_filter:

            field, value = self.group_filter

            if field == "folder":

                songs = [
                    s for s in songs
                    if os.path.dirname(s["path"]) == value
                ]

            else:

                songs = [
                    s for s in songs
                    if s.get(field) == value
                ]

        if self.search_value:

            q = self.search_value

            songs = [
                s for s in songs
                if q in s.get("title", "").lower()
                or q in s.get("artist", "").lower()
                or q in s.get("album", "").lower()
            ]

        return songs

    def refresh_list(self):

        self.song_list.clear_widgets()

        app = App.get_running_app()

        songs = self._filtered_songs()

        if self.mode == "artists":

            groups = sorted(
                set(
                    s.get(
                        "artist",
                        "Unknown Artist"
                    )
                    for s in app.songs
                )
            )

            self.status.text = (
                f"{len(groups)} artists"
            )

            self._show_groups(
                groups,
                "artist"
            )

            return

        if self.mode == "albums":

            groups = sorted(
                set(
                    s.get(
                        "album",
                        "Unknown Album"
                    )
                    for s in app.songs
                )
            )

            self.status.text = (
                f"{len(groups)} albums"
            )

            self._show_groups(
                groups,
                "album"
            )

            return

        if self.mode == "folders":

            groups = sorted(
                set(
                    os.path.dirname(s["path"])
                    for s in app.songs
                )
            )

            self.status.text = (
                f"{len(groups)} folders"
            )

            self._show_groups(
                groups,
                "folder"
            )

            return

        if self.mode == "playlists":

            self.status.text = (
                f"{len(app.playlists)} playlists"
            )

            self._show_playlists()

            return

        self._last_displayed_songs = songs

        self.status.text = (
            f"{len(app.songs)} songs on this phone"
            if not self.search_value
            else f"{len(songs)} matches"
        )

        if (
            self.mode == "all"
            and not self.search_value
            and songs
        ):

            self._show_recap(songs)

            self._add_section_title(
                "TOP PICKS FOR YOU",
                "Music from your phone"
            )

            display_songs = songs[:12]

        else:

            heading = {
                "songs": "ALL SONGS",
                "favorites": "YOUR FAVOURITES",
                "recent": "RECENTLY PLAYED",
                "all": "YOUR MUSIC"
            }.get(
                self.mode,
                "YOUR MUSIC"
            )

            self._add_section_title(
                heading,
                "Tap any song to start listening"
            )

            display_songs = songs

        for song in display_songs:

            self.add_song_row(song)

        self.update_mini_player()

    def _add_section_title(
        self,
        title,
        subtitle=None
    ):

        block = BoxLayout(
            orientation="vertical",
            size_hint_y=None,
            height=dp(54),
            spacing=dp(1),
            padding=[dp(2), dp(3)]
        )

        block.add_widget(
            Label(
                text=f"[b]{title}[/b]",
                markup=True,
                color=WHITE,
                font_size=dp(18),
                halign="left",
                valign="middle"
            )
        )

        if subtitle:

            block.add_widget(
                Label(
                    text=subtitle,
                    color=(0.61, 0.56, 0.71, 1),
                    font_size=dp(10),
                    halign="left"
                )
            )

        self.song_list.add_widget(block)

    def _show_recap(self, songs):

        app = App.get_running_app()

        recap = BoxLayout(
            orientation="vertical",
            size_hint_y=None,
            height=dp(285),
            padding=dp(11),
            spacing=dp(5)
        )

        card_background(
            recap,
            (0.25, 0.07, 0.48, 1)
        )

        heading = BoxLayout(
            size_hint_y=None,
            height=dp(42)
        )

        heading.add_widget(
            Label(
                text="[b]YOUR MUSIC RECAP[/b]",
                markup=True,
                color=WHITE,
                font_size=dp(16),
                halign="left"
            )
        )

        heading.add_widget(
            Label(
                text="TUNOVA",
                color=(1, 0.70, 0.22, 1),
                font_size=dp(11),
                size_hint_x=None,
                width=dp(55)
            )
        )

        recap.add_widget(heading)

        recap_songs = []

        by_path = {
            s["path"]: s
            for s in app.songs
        }

        for path in reversed(app.recent):

            if (
                path in by_path
                and by_path[path] not in recap_songs
            ):

                recap_songs.append(
                    by_path[path]
                )

            if len(recap_songs) == 3:
                break

        if not recap_songs:

            recap_songs = songs[:3]

        for song in recap_songs:

            row = SongRow(
                song,
                lambda selected:
                self.play_selected(selected),
                active=(
                    app.current_index >= 0
                    and app.current_index < len(app.songs)
                    and app.songs[
                        app.current_index
                    ]["path"] == song["path"]
                )
            )

            row.height = dp(62)

            recap.add_widget(row)

        self.song_list.add_widget(recap)

    def _show_groups(self, groups, field):

        for group in groups:

            label = (
                os.path.basename(group)
                if field == "folder"
                else group
            )

            self.song_list.add_widget(
                make_button(
                    label,
                    lambda x, g=group, f=field:
                    self.select_group(f, g),
                    52,
                    (0.10, 0.075, 0.18, 1),
                    11
                )
            )

    def select_group(self, field, value):

        self.group_filter = (
            field,
            value
        )

        self.mode = "songs"

        self.refresh_list()

    def _show_playlists(self):

        app = App.get_running_app()

        self.song_list.add_widget(
            make_button(
                "+ CREATE PLAYLIST",
                self.create_playlist,
                48,
                PURPLE,
                11
            )
        )

        for name, paths in app.playlists.items():

            self.song_list.add_widget(
                make_button(
                    f"{name}  -  {len(paths)} songs",
                    lambda x, n=name:
                    self.open_playlist(n),
                    50,
                    (0.10, 0.075, 0.18, 1),
                    11
                )
            )

    def create_playlist(self, instance=None):

        content = BoxLayout(
            orientation="vertical",
            padding=dp(12),
            spacing=dp(10)
        )

        field = TextInput(
            hint_text="Playlist name",
            multiline=False,
            size_hint_y=None,
            height=dp(46)
        )

        content.add_widget(field)

        popup = Popup(
            title="Create playlist",
            content=content,
            size_hint=(0.88, None),
            height=dp(190)
        )

        def save(_):

            name = field.text.strip()

            if not name:
                return

            app = App.get_running_app()

            if name in app.playlists:

                field.text = ""
                field.hint_text = "Playlist already exists"

                return

            app.playlists[name] = []

            app.save_data()

            popup.dismiss()

            self.refresh_list()

        content.add_widget(
            make_button(
                "SAVE PLAYLIST",
                save,
                44,
                PURPLE,
                11
            )
        )

        popup.open()

    def open_playlist(self, name):

        app = App.get_running_app()

        by_path = {
            s["path"]: s
            for s in app.songs
        }

        self.song_list.clear_widgets()

        self.status.text = name

        self._add_section_title(
            name.upper(),
            "Tap a track to play"
        )

        self.song_list.add_widget(
            make_button(
                "BACK TO PLAYLISTS",
                lambda x: self.change_mode("playlists"),
                42,
                (0.10, 0.075, 0.18, 1),
                10
            )
        )

        for path in app.playlists.get(name, []):

            if path in by_path:

                self.add_song_row(
                    by_path[path]
                )

    def add_song_row(self, song):

        app = App.get_running_app()

        row = SongRow(
            song,
            lambda selected:
            self.play_selected(selected),
            active=(
                app.current_index >= 0
                and app.current_index < len(app.songs)
                and app.songs[
                    app.current_index
                ]["path"] == song["path"]
            )
        )

        self.song_list.add_widget(row)

    def play_selected(self, song):

        app = App.get_running_app()

        try:

            index = next(
                i for i, item in enumerate(app.songs)
                if item["path"] == song["path"]
            )

        except StopIteration:

            self.status.text = (
                "This song is no longer in the library."
            )

            return

        app.play_song(index)

    def update_mini_player(self):

        app = App.get_running_app()

        if (
            app.current_index >= 0
            and app.current_index < len(app.songs)
        ):

            song = app.songs[
                app.current_index
            ]

            self.mini_title.text = song.get(
                "title",
                "Unknown title"
            )

            self.mini_play.text = (
                "PLAY"
                if app.paused
                else "PAUSE"
            )

        else:

            self.mini_title.text = (
                "Nothing playing"
            )

            self.mini_play.text = "PLAY"


# ============================================================
# NOW PLAYING SCREEN
# ============================================================

class PlayerScreen(Screen):

    def __init__(self, **kwargs):

        super().__init__(**kwargs)

        root = BoxLayout(
            orientation="vertical",
            padding=[
                dp(18),
                dp(12),
                dp(18),
                dp(12)
            ],
            spacing=dp(7)
        )

        header = BoxLayout(
            size_hint_y=None,
            height=dp(43),
            spacing=dp(5)
        )

        header.add_widget(
            Label(
                text="TUNOVA",
                color=WHITE,
                bold=True,
                font_size=dp(19),
                halign="left"
            )
        )

        header.add_widget(
            Label(
                text="NOW PLAYING",
                color=PURPLE,
                bold=True,
                font_size=dp(12)
            )
        )

        header.add_widget(
            make_button(
                "MENU",
                lambda x: self.show_options(),
                38,
                CARD,
                10
            )
        )

        root.add_widget(header)

        self.artwork = CircularArtwork(
            size_hint=(1, 0.45)
        )

        root.add_widget(self.artwork)

        self.title_label = Label(
            text="Choose a song",
            color=WHITE,
            bold=True,
            font_size=dp(19),
            size_hint_y=None,
            height=dp(45),
            shorten=True,
            shorten_from="center"
        )

        root.add_widget(self.title_label)

        self.artist_label = Label(
            text="TUNOVA MUSIC PLAYER",
            color=GREY,
            font_size=dp(13),
            size_hint_y=None,
            height=dp(30),
            shorten=True
        )

        root.add_widget(self.artist_label)

        self.progress = Slider(
            min=0,
            max=100,
            value=0,
            cursor_size=(
                dp(22),
                dp(22)
            ),
            size_hint_y=None,
            height=dp(38)
        )

        self.progress.bind(
            on_touch_down=self.seek_touch_down
        )

        self.progress.bind(
            on_touch_up=self.seek_touch_up
        )

        root.add_widget(self.progress)

        times = BoxLayout(
            size_hint_y=None,
            height=dp(24)
        )

        self.elapsed = Label(
            text="00:00",
            color=GREY,
            font_size=dp(11),
            halign="left"
        )

        self.remaining = Label(
            text="00:00",
            color=GREY,
            font_size=dp(11),
            halign="right"
        )

        times.add_widget(self.elapsed)
        times.add_widget(self.remaining)

        root.add_widget(times)

        controls = BoxLayout(
            size_hint_y=None,
            height=dp(76),
            spacing=dp(9)
        )

        controls.add_widget(
            make_button(
                "FAV",
                lambda x: self.favorite_current(),
                58,
                CARD,
                10
            )
        )

        controls.add_widget(
            make_button(
                "PREV",
                lambda x:
                App.get_running_app().previous_song(),
                58,
                CARD,
                10
            )
        )

        self.play_button = make_button(
            "PAUSE",
            lambda x:
            App.get_running_app().toggle_playback(),
            68,
            PURPLE,
            11
        )

        controls.add_widget(self.play_button)

        controls.add_widget(
            make_button(
                "NEXT",
                lambda x:
                App.get_running_app().next_song(),
                58,
                CARD,
                10
            )
        )

        controls.add_widget(
            make_button(
                "REPEAT",
                lambda x: self.toggle_repeat_one(),
                58,
                CARD,
                9
            )
        )

        root.add_widget(controls)

        options = BoxLayout(
            size_hint_y=None,
            height=dp(42),
            spacing=dp(10)
        )

        self.shuffle_button = make_button(
            "SHUFFLE OFF",
            self.toggle_shuffle,
            40,
            CARD,
            10
        )

        self.repeat_button = make_button(
            "REPEAT OFF",
            self.toggle_repeat,
            40,
            CARD,
            10
        )

        options.add_widget(
            self.shuffle_button
        )

        options.add_widget(
            self.repeat_button
        )

        root.add_widget(options)

        root.add_widget(
            make_button(
                "BACK TO MUSIC LIBRARY",
                self.back_library,
                46,
                CARD,
                12
            )
        )

        self.add_widget(root)

    def update_song(self, song):

        self.title_label.text = song["title"]

        self.artist_label.text = (
            f"{song['artist']}  -  {song['album']}"
        )

        self.artwork.set_artwork(
            song.get("cover")
        )

        self.progress.value = 0

        self.elapsed.text = "00:00"

        self.remaining.text = self.format_time(
            song.get("duration", 0)
        )

        self.play_button.text = "PAUSE"

    def update_progress(
        self,
        position,
        duration
    ):

        self.progress.max = max(
            float(duration),
            1.0
        )

        if not App.get_running_app().is_seeking:

            self.progress.value = min(
                float(position),
                self.progress.max
            )

        self.elapsed.text = self.format_time(
            position
        )

        self.remaining.text = self.format_time(
            duration
        )

    def seek_touch_down(
        self,
        slider,
        touch
    ):

        if slider.collide_point(*touch.pos):

            App.get_running_app().is_seeking = True

    def seek_touch_up(
        self,
        slider,
        touch
    ):

        app = App.get_running_app()

        if slider.collide_point(*touch.pos):

            app.seek_song(
                slider.value
            )

        app.is_seeking = False

    def toggle_shuffle(self, instance):

        app = App.get_running_app()

        app.shuffle = not app.shuffle

        self.shuffle_button.text = (
            "SHUFFLE ON"
            if app.shuffle
            else "SHUFFLE OFF"
        )

    def toggle_repeat(self, instance):

        app = App.get_running_app()

        app.repeat = not app.repeat

        self.repeat_button.text = (
            "REPEAT ON"
            if app.repeat
            else "REPEAT OFF"
        )

    def toggle_repeat_one(self):

        app = App.get_running_app()

        app.repeat = not app.repeat

        self.repeat_button.text = (
            "REPEAT ON"
            if app.repeat
            else "REPEAT OFF"
        )

    def favorite_current(self):

        app = App.get_running_app()

        if app.current_index >= 0:

            song = app.songs[
                app.current_index
            ]

            path = song["path"]

            if path in app.favorites:

                app.favorites.remove(path)

            else:

                app.favorites.append(path)

            app.save_data()

    def show_options(self):

        content = BoxLayout(
            orientation="vertical",
            padding=dp(10),
            spacing=dp(8)
        )

        popup = Popup(
            title="Playback options",
            content=content,
            size_hint=(0.88, None),
            height=dp(270)
        )

        content.add_widget(
            make_button(
                "ADD CURRENT SONG TO PLAYLIST",
                lambda x:
                self.add_current_to_playlist(popup),
                45,
                CARD,
                10
            )
        )

        content.add_widget(
            make_button(
                "STOP PLAYBACK",
                lambda x:
                self.stop_and_close(popup),
                45,
                CARD,
                12
            )
        )

        content.add_widget(
            make_button(
                "CLOSE",
                lambda x: popup.dismiss(),
                45,
                PURPLE,
                12
            )
        )

        popup.open()

    def add_current_to_playlist(
        self,
        parent_popup
    ):

        app = App.get_running_app()

        if app.current_index < 0:
            return

        if not app.playlists:

            parent_popup.dismiss()

            self._show_create_playlist_message()

            return

        song = app.songs[
            app.current_index
        ]

        content = BoxLayout(
            orientation="vertical",
            padding=dp(10),
            spacing=dp(7)
        )

        popup = Popup(
            title="Choose playlist",
            content=content,
            size_hint=(0.88, None),
            height=dp(320)
        )

        for name in app.playlists:

            content.add_widget(
                make_button(
                    name,
                    lambda x, n=name:
                    self._save_current_to_playlist(
                        n,
                        song,
                        popup,
                        parent_popup
                    ),
                    44,
                    CARD,
                    11
                )
            )

        popup.open()

    def _save_current_to_playlist(
        self,
        name,
        song,
        popup,
        parent_popup
    ):

        app = App.get_running_app()

        path = song["path"]

        if path not in app.playlists[name]:

            app.playlists[name].append(path)

        app.save_data()

        popup.dismiss()
        parent_popup.dismiss()

    def _show_create_playlist_message(self):

        content = BoxLayout(
            orientation="vertical",
            padding=dp(12),
            spacing=dp(8)
        )

        content.add_widget(
            Label(
                text=(
                    "Create a playlist from the "
                    "Playlists tab, then add songs here."
                ),
                color=WHITE
            )
        )

        popup = Popup(
            title="No playlists yet",
            content=content,
            size_hint=(0.85, None),
            height=dp(170)
        )

        content.add_widget(
            make_button(
                "OK",
                lambda x: popup.dismiss(),
                42
            )
        )

        popup.open()

    def stop_and_close(self, popup):

        App.get_running_app().stop_music()

        self.title_label.text = "Choose a song"

        self.artist_label.text = (
            "TUNOVA MUSIC PLAYER"
        )

        self.artwork.set_artwork(None)

        self.play_button.text = "PLAY"

        popup.dismiss()

    def back_library(self, instance):

        self.manager.current = "library"

    @staticmethod
    def format_time(seconds):

        try:

            seconds = max(
                0,
                int(float(seconds))
            )

        except Exception:

            seconds = 0

        return (
            f"{seconds // 60:02d}:"
            f"{seconds % 60:02d}"
        )


# ============================================================
# START APPLICATION
# ============================================================

if __name__ == "__main__":

    TunovaMusicPlayer().run()
