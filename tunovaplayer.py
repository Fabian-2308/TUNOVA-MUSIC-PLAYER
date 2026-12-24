import os
import json
import time
import random
import socket
import threading
import hashlib

from kivy.app import App
from kivy.clock import Clock
from kivy.core.audio import SoundLoader
from kivy.core.image import Image as CoreImage
from kivy.core.window import Window
from kivy.metrics import dp
from kivy.graphics import Color, Ellipse, Line, RoundedRectangle
from kivy.uix.boxlayout import BoxLayout
from kivy.uix.button import Button
from kivy.uix.behaviors import ButtonBehavior
from kivy.uix.image import Image
from kivy.uix.label import Label
from kivy.uix.textinput import TextInput
from kivy.uix.screenmanager import ScreenManager, Screen
from kivy.uix.scrollview import ScrollView
from kivy.uix.slider import Slider
from kivy.uix.popup import Popup
from kivy.uix.widget import Widget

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
# TUNOVA MUSIC PLAYER - COMPLETE APP
# ============================================================

Window.clearcolor = (0.025, 0.018, 0.045, 1)

BG = (0.025, 0.018, 0.045, 1)
CARD = (0.075, 0.055, 0.115, 1)
PURPLE = (0.48, 0.18, 0.90, 1)
PINK = (0.90, 0.22, 0.65, 1)
WHITE = (0.96, 0.94, 1, 1)
GREY = (0.60, 0.57, 0.68, 1)

STORAGE = "/storage/emulated/0"
FORMATS = (".mp3", ".wav", ".m4a", ".aac", ".flac",
           ".ogg", ".wma", ".opus")


def make_label(text, size=14, color=WHITE, bold=False, height=35):
    return Label(
        text=text, font_size=dp(size), color=color, bold=bold,
        size_hint_y=None, height=dp(height),
        halign="center", valign="middle"
    )


class RoundedButton(Button):
    def __init__(self, **kwargs):
        normal = kwargs.pop("button_color", PURPLE)
        pressed = kwargs.pop("pressed_color", (0.34, 0.10, 0.68, 1))
        kwargs.setdefault("background_normal", "")
        kwargs.setdefault("background_down", "")
        kwargs.setdefault("background_color", (0, 0, 0, 0))
        kwargs.setdefault("color", WHITE)
        kwargs.setdefault("bold", True)
        super().__init__(**kwargs)
        with self.canvas.before:
            self._color = Color(*normal)
            self._rect = RoundedRectangle(
                pos=self.pos, size=self.size, radius=[dp(13)]
            )
        self._normal = normal
        self._pressed = pressed
        self.bind(pos=self._sync, size=self._sync, state=self._state)

    def _sync(self, *_):
        self._rect.pos = self.pos
        self._rect.size = self.size

    def _state(self, *_):
        self._color.rgba = (
            self._pressed if self.state == "down" else self._normal
        )


def make_button(text, callback=None, height=45, color=PURPLE, font_size=13):
    button = RoundedButton(
        text=text, size_hint_y=None, height=dp(height),
        button_color=color, font_size=dp(font_size)
    )
    if callback:
        button.bind(on_release=callback)
    return button


def card_background(widget, color=CARD):
    with widget.canvas.before:
        Color(*color)
        widget._background_rect = RoundedRectangle(
            pos=widget.pos, size=widget.size, radius=[dp(14)]
        )
    def update(*_):
        widget._background_rect.pos = widget.pos
        widget._background_rect.size = widget.size
    widget.bind(pos=update, size=update)


class CircularArtwork(Widget):
    def __init__(self, **kwargs):
        super().__init__(**kwargs)
        self.texture = None
        self.bind(pos=self.draw, size=self.draw)

    def set_artwork(self, path):
        self.texture = None
        if path and os.path.isfile(path):
            try:
                self.texture = CoreImage(path).texture
            except Exception as exc:
                print("Artwork error:", exc)
        self.draw()

    def draw(self, *_):
        self.canvas.clear()
        side = min(self.width, self.height, dp(310))
        if side <= 0:
            return
        x, y = self.center_x - side / 2, self.center_y - side / 2
        with self.canvas:
            if self.texture:
                Color(1, 1, 1, 1)
                Ellipse(pos=(x, y), size=(side, side), texture=self.texture)
            else:
                Color(0.25, 0.08, 0.48, 1)
                Ellipse(pos=(x, y), size=(side, side))
                Color(0.85, 0.18, 0.60, 0.65)
                Ellipse(
                    pos=(x + side * .15, y + side * .15),
                    size=(side * .70, side * .70)
                )
                bars = [.18, .28, .42, .58, .35, .70, .85, .45, .30,
                        .65, .92, .52, .38, .72, .48, .30, .55, .40, .25]
                Color(1, .58, .90, .95)
                for i, value in enumerate(bars):
                    px = self.center_x - side * .31 + i * side * .62 / len(bars)
                    half = side * value * .27
                    Line(points=[px, self.center_y-half, px, self.center_y+half],
                         width=dp(3))


# ============================================================
# LOCAL AUDIO ENGINE
# ============================================================

class AudioEngine:
    """Fallback engine. Android MediaPlayer first, Kivy SoundLoader second."""

    def __init__(self):
        self.native = False
        self.MediaPlayer = None
        self.player = None
        self.sound = None
        self.duration = 0.0
        self.paused = False
        self.loaded = False
        self.last_error = ""
        self._paused_position = 0.0

        if JNIUS_AVAILABLE:
            try:
                self.MediaPlayer = autoclass("android.media.MediaPlayer")
                self.native = True
            except Exception as exc:
                self.last_error = str(exc)

    def load_and_play(self, path):
        self.stop()
        self.last_error = ""
        if not path or not os.path.isfile(path):
            self.last_error = "Audio file does not exist."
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
                self.duration = max(0, player.getDuration() / 1000.0)
                self.loaded = True
                self.paused = False
                self._paused_position = 0.0
                return True
            except Exception as exc:
                self.last_error = "Android MediaPlayer: " + str(exc)
                try:
                    if player:
                        player.release()
                except Exception:
                    pass
                self.player = None

        try:
            sound = SoundLoader.load(path)
            if sound is None:
                self.last_error += " | Kivy could not decode this audio file."
                return False
            sound.play()
            self.sound = sound
            self.duration = float(sound.length or 0)
            self.loaded = True
            self.paused = False
            self._paused_position = 0.0
            return True
        except Exception as exc:
            self.last_error += " | Kivy audio: " + str(exc)
            return False

    def get_position(self):
        if not self.loaded:
            return 0.0
        if self.paused:
            return self._paused_position
        try:
            if self.native and self.player:
                return max(0, self.player.getCurrentPosition() / 1000.0)
            if self.sound:
                return max(0, float(self.sound.get_pos() or 0))
        except Exception as exc:
            print("Position error:", exc)
        return self._paused_position

    def get_duration(self):
        if not self.loaded:
            return 0.0
        try:
            if self.native and self.player:
                return max(0, self.player.getDuration() / 1000.0)
            if self.sound:
                return max(0, float(self.sound.length or self.duration))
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
            return False
        try:
            self._paused_position = self.get_position()
            if self.native and self.player:
                if self.player.isPlaying():
                    self.player.pause()
            elif self.sound:
                # SoundLoader.stop() resets the stream, so preserve position
                # and seek back to it when resuming.
                self.sound.stop()
            self.paused = True
            return True
        except Exception as exc:
            print("Audio pause error:", exc)
            return False

    def resume(self, position=None):
        if not self.loaded:
            return False
        try:
            target = self._paused_position if position is None else max(0, float(position))
            if self.native and self.player:
                self.player.seekTo(int(target * 1000))
                self.player.start()
            elif self.sound:
                self.sound.seek(target)
                self.sound.play()
            self._paused_position = target
            self.paused = False
            return True
        except Exception as exc:
            print("Audio resume error:", exc)
            return False

    def seek(self, position):
        if not self.loaded:
            return False
        try:
            position = max(0, min(float(position), self.get_duration() or 0))
            if self.paused:
                self._paused_position = position
                if self.native and self.player:
                    self.player.seekTo(int(position * 1000))
                return True
            if self.native and self.player:
                self.player.seekTo(int(position * 1000))
            elif self.sound:
                self.sound.seek(position)
            return True
        except Exception as exc:
            print("Audio seek error:", exc)
            return False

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
        except Exception as exc:
            print("Audio stop error:", exc)
        finally:
            self.player = None
            self.sound = None
            self.duration = 0.0
            self.paused = False
            self.loaded = False
            self._paused_position = 0.0


# ============================================================
# ANDROID BACKGROUND SERVICE CLIENT
# ============================================================

class BackgroundAudioEngine:
    HOST = "127.0.0.1"
    PORT = 8765

    def __init__(self):
        self._lock = threading.RLock()
        self._running = True
        self._loaded = False
        self._playing = False
        self._position = 0.0
        self._duration = 0.0
        self._path = ""
        self.started = False
        self.last_error = ""
        self.media_action_callback = None
        self._poll_thread = None

        if not JNIUS_AVAILABLE:
            return
        try:
            Service = autoclass("org.fabtech.tunova.ServiceMusicservice")
            Activity = autoclass("org.kivy.android.PythonActivity")
            Service.start(Activity.mActivity, "")
            self.started = True
            self._poll_thread = threading.Thread(
                target=self._poll_status, daemon=True
            )
            self._poll_thread.start()
        except Exception as exc:
            self.last_error = str(exc)
            print("Background service start failed:", exc)

    @property
    def loaded(self):
        with self._lock:
            return self._loaded

    def set_media_action_callback(self, callback):
        self.media_action_callback = callback

    def _request(self, action, **values):
        payload = {"action": action}
        payload.update(values)
        raw = (json.dumps(payload) + "\n").encode("utf-8")
        with socket.create_connection((self.HOST, self.PORT), timeout=2.0) as conn:
            conn.settimeout(20.0 if action == "play" else 3.0)
            conn.sendall(raw)
            response = b""
            while not response.endswith(b"\n"):
                chunk = conn.recv(4096)
                if not chunk:
                    break
                response += chunk
        if not response:
            raise RuntimeError("Background service returned no response.")
        return json.loads(response.decode("utf-8"))

    def _wait_for_service(self, seconds=8):
        deadline = time.time() + seconds
        while time.time() < deadline:
            try:
                self._request("status")
                return True
            except Exception:
                time.sleep(.25)
        return False

    def _handle_media_event(self):
        try:
            result = self._request("take_event")
            action = result.get("event")
            if action and self.media_action_callback:
                Clock.schedule_once(
                    lambda dt, a=action: self.media_action_callback(a), 0
                )
        except Exception:
            pass

    def _poll_status(self):
        while self._running:
            try:
                status = self._request("status")
                with self._lock:
                    self._loaded = bool(status.get("loaded", False))
                    self._playing = bool(status.get("playing", False))
                    self._position = float(status.get("position", 0) or 0)
                    self._duration = float(status.get("duration", 0) or 0)
                    self._path = status.get("path", "") or ""
                self._handle_media_event()
            except Exception:
                pass
            time.sleep(.4)

    def load_and_play(self, path, metadata=None):
        if not self.started or not os.path.isfile(path):
            return False
        if not self._wait_for_service():
            self.last_error = "Background audio service did not become ready."
            return False
        try:
            result = self._request("play", path=path, metadata=metadata or {})
            ok = bool(result.get("ok", False))
            if not ok:
                self.last_error = result.get("error", "Background service could not play.")
            else:
                with self._lock:
                    self._loaded = True
                    self._playing = True
                    self._position = 0.0
                    self._path = path
            return ok
        except Exception as exc:
            self.last_error = str(exc)
            print("Background play error:", exc)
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
            result = self._request("pause")
            if result.get("ok", True) is False:
                return False
            with self._lock:
                self._playing = False
            return True
        except Exception as exc:
            print("Background pause error:", exc)
            return False

    def resume(self, position=None):
        try:
            if position is not None:
                self.seek(position)
            result = self._request("resume")
            if result.get("ok", True) is False:
                return False
            with self._lock:
                self._playing = True
            return True
        except Exception as exc:
            print("Background resume error:", exc)
            return False

    def seek(self, position):
        try:
            position = max(0, float(position))
            result = self._request("seek", position=position)
            if result.get("ok", True) is False:
                return False
            with self._lock:
                self._position = position
            return True
        except Exception as exc:
            print("Background seek error:", exc)
            return False

    def stop(self):
        if not self.started:
            return
        try:
            self._request("stop")
        except Exception as exc:
            print("Background stop error:", exc)
        with self._lock:
            self._loaded = False
            self._playing = False
            self._position = 0.0
            self._duration = 0.0
            self._path = ""

    def shutdown_client(self):
        self._running = False


# ============================================================
# HYBRID ENGINE - FIXED METHOD INDENTATION
# ============================================================

class HybridAudioEngine:
    def __init__(self):
        self.background = BackgroundAudioEngine()
        self.fallback = AudioEngine()
        self.active = None
        self.last_error = ""

    @property
    def loaded(self):
        return bool(self.active is not None and self.active.loaded)

    def set_media_action_callback(self, callback):
        self.background.set_media_action_callback(callback)

    def load_and_play(self, path, metadata=None):
        self.stop()
        self.last_error = ""
        if self.background.started:
            if self.background.load_and_play(path, metadata):
                self.active = self.background
                print("TUNOVA: foreground-service playback active.")
                return True
            self.last_error = self.background.last_error
        if self.fallback.load_and_play(path):
            self.active = self.fallback
            print("TUNOVA: local fallback playback active.")
            return True
        if self.fallback.last_error:
            self.last_error += " | " + self.fallback.last_error
        if not self.last_error:
            self.last_error = "Both audio engines failed to play this file."
        return False

    def get_position(self):
        return self.active.get_position() if self.active else 0.0

    def get_duration(self):
        return self.active.get_duration() if self.active else 0.0

    def is_playing(self):
        return self.active.is_playing() if self.active else False

    def pause(self):
        if not self.active:
            return False
        try:
            return self.active.pause() is not False
        except Exception as exc:
            print("Hybrid pause error:", exc)
            return False

    def resume(self, position=None):
        if not self.active:
            return False
        try:
            return bool(self.active.resume(position))
        except Exception as exc:
            print("Hybrid resume error:", exc)
            return False

    def seek(self, position):
        if self.active:
            return self.active.seek(position)
        return False

    def stop(self):
        try:
            self.background.stop()
        except Exception as exc:
            print("Background stop error:", exc)
        try:
            self.fallback.stop()
        except Exception as exc:
            print("Fallback stop error:", exc)
        self.active = None

    def shutdown(self):
        try:
            self.background.shutdown_client()
        except Exception:
            pass


# ============================================================
# SONG ROW
# ============================================================


class SongRow(ButtonBehavior, BoxLayout):

    def __init__(self, song, on_tap, active=False, **kwargs):
        super().__init__(
            orientation="horizontal",
            size_hint_y=None,
            height=dp(72),
            padding=[dp(9), dp(6)],
            spacing=dp(10),
            **kwargs
        )

        self.song = song
        self.on_tap_callback = on_tap
        self.is_active = active
        self.long_pressed = False
        self.hold_event = None

        self.normal = (0.105, 0.075, 0.19, 1)
        self.active_color = (0.20, 0.09, 0.34, 1)
        self.pressed = (0.28, 0.12, 0.44, 1)

        with self.canvas.before:
            self._bg_color = Color(
                *(self.active_color if active else self.normal)
            )
            self._bg = RoundedRectangle(
                pos=self.pos,
                size=self.size,
                radius=[dp(14)]
            )

        self.bind(
            pos=self._sync,
            size=self._sync,
            state=self._state,
            on_press=self._start_hold,
            on_release=self._finish_press
        )

        # Album artwork
        cover_box = BoxLayout(
            size_hint=(None, 1),
            width=dp(55)
        )

        cover_path = song.get("cover")

        if cover_path and os.path.isfile(cover_path):
            cover_box.add_widget(Image(source=cover_path))
        else:
            tile = Label(
                text="MUSIC",
                color=(.95, .68, 1, 1),
                font_size=dp(10),
                bold=True
            )

            with tile.canvas.before:
                Color(.31, .12, .48, 1)
                tile._tile = RoundedRectangle(
                    pos=tile.pos,
                    size=tile.size,
                    radius=[dp(10)]
                )

            tile.bind(
                pos=lambda w, v: setattr(w._tile, "pos", v),
                size=lambda w, v: setattr(w._tile, "size", v)
            )

            cover_box.add_widget(tile)

        self.add_widget(cover_box)

        # Song information
        details = BoxLayout(
            orientation="vertical",
            spacing=dp(1)
        )

        title = Label(
            text=song.get("title", "Unknown title"),
            color=WHITE,
            bold=True,
            font_size=dp(13),
            halign="left",
            valign="middle",
            shorten=True
        )

        title.bind(
            size=lambda w, *_: setattr(w, "text_size", w.size)
        )

        artist = Label(
            text=song.get("artist", "Unknown Artist"),
            color=GREY,
            font_size=dp(11),
            halign="left",
            valign="middle",
            shorten=True
        )

        artist.bind(
            size=lambda w, *_: setattr(w, "text_size", w.size)
        )

        details.add_widget(title)
        details.add_widget(artist)
        self.add_widget(details)

        # Duration
        duration = int(song.get("duration", 0) or 0)

        self.add_widget(
            Label(
                text=f"{duration//60:02d}:{duration%60:02d}"
                if duration else "--:--",
                color=GREY,
                font_size=dp(10),
                size_hint=(None, 1),
                width=dp(43)
            )
        )

    def _start_hold(self, *_):
        self.long_pressed = False

        if self.hold_event:
            self.hold_event.cancel()

        self.hold_event = Clock.schedule_once(
            self._long_press,
            1.0
        )

    def _long_press(self, *_):
        self.long_pressed = True

        app = App.get_running_app()

        if app:
            app.confirm_delete_song(self.song)

    def _finish_press(self, *_):

        if self.hold_event:
            self.hold_event.cancel()
            self.hold_event = None

        if not self.long_pressed:
            self.on_tap_callback(self.song)

    def _sync(self, *_):
        self._bg.pos = self.pos
        self._bg.size = self.size

    def _state(self, *_):
        self._bg_color.rgba = (
            self.pressed
            if self.state == "down"
            else (
                self.active_color
                if self.is_active
                else self.normal
            )
        )



# ============================================================
# LIBRARY SCREEN
# ============================================================

class LibraryScreen(Screen):
    def __init__(self, **kwargs):
        super().__init__(**kwargs)
        self.mode = "all"
        self.group_filter = None
        self.search_value = ""

        root = BoxLayout(orientation="vertical",
                         padding=[dp(14), dp(9), dp(14), dp(8)],
                         spacing=dp(7))

        header = BoxLayout(size_hint_y=None, height=dp(45), spacing=dp(8))
        brand = Label(text="[b]TUNOVA[/b]", markup=True, color=WHITE,
                      font_size=dp(24), halign="left", valign="middle")
        brand.bind(size=lambda w, *_: setattr(w, "text_size", w.size))
        header.add_widget(brand)
        header.add_widget(make_button("MUSIC", self.open_player, 40,
                                      (0.20, .08, .36, 1), 10))
        root.add_widget(header)
        root.add_widget(make_label("FEEL THE SOUND. LIVE THE MOMENT.",
                                   10, GREY, False, 20))

        self.search = TextInput(
            hint_text="Search songs, artists or albums", multiline=False,
            size_hint_y=None, height=dp(46), background_normal="",
            background_active="", background_color=(.10, .075, .18, 1),
            foreground_color=WHITE, cursor_color=PURPLE,
            hint_text_color=GREY, padding=[dp(13), dp(12)]
        )
        self.search.bind(text=self.on_search)
        root.add_widget(self.search)

        nav_scroll = ScrollView(size_hint_y=None, height=dp(42),
                                do_scroll_x=True, do_scroll_y=False,
                                bar_width=0)
        self.nav = BoxLayout(size_hint=(None, 1), width=dp(750), spacing=dp(6))
        for title, mode in [
            ("FOR YOU", "all"), ("SONGS", "songs"),
            ("PLAYLISTS", "playlists"), ("FOLDERS", "folders"),
            ("ALBUMS", "albums"), ("ARTISTS", "artists"),
            ("FAVOURITES", "favorites"), ("RECENT", "recent")
        ]:
            self.nav.add_widget(make_button(
                title, lambda btn, m=mode: self.change_mode(m),
                40, CARD, 9
            ))
        nav_scroll.add_widget(self.nav)
        root.add_widget(nav_scroll)

        self.status = make_label("Preparing your music library...", 11, GREY, False, 24)
        root.add_widget(self.status)

        self.scroll = ScrollView(bar_width=dp(2))
        self.song_list = BoxLayout(orientation="vertical", size_hint_y=None,
                                   spacing=dp(8), padding=[dp(1), dp(2), dp(1), dp(10)])
        self.song_list.bind(minimum_height=self.song_list.setter("height"))
        self.scroll.add_widget(self.song_list)
        root.add_widget(self.scroll)

        self.mini = BoxLayout(size_hint_y=None, height=dp(60),
                              padding=[dp(9), dp(5)], spacing=dp(8))
        card_background(self.mini, (.13, .075, .23, 1))
        self.mini_title = Label(text="Nothing playing", color=WHITE,
                                font_size=dp(11), halign="left",
                                valign="middle", shorten=True)
        self.mini_title.bind(size=lambda w, *_: setattr(w, "text_size", w.size))
        self.mini.add_widget(self.mini_title)
        self.mini_play = make_button("PLAY", self.toggle_mini_play, 43, PURPLE, 10)
        self.mini.add_widget(self.mini_play)
        self.mini.add_widget(make_button("OPEN", self.open_player, 43, CARD, 10))
        root.add_widget(self.mini)

        bottom = BoxLayout(size_hint_y=None, height=dp(43), spacing=dp(5))
        for title, mode in [("HOME", "all"), ("SONGS", "songs"),
                            ("FAVOURITES", "favorites"), ("PLAYLISTS", "playlists")]:
            bottom.add_widget(make_button(
                title, lambda btn, m=mode: self.change_mode(m),
                41, CARD, 9
            ))
        root.add_widget(bottom)
        self.add_widget(root)

    def change_mode(self, mode):
        self.mode = mode
        self.group_filter = None
        self.search.text = ""
        self.search_value = ""
        self.refresh_list()

    def on_search(self, _instance, value):
        self.search_value = value.lower().strip()
        self.refresh_list()

    def open_player(self, *_):
        app = App.get_running_app()
        if app.audio.loaded:
            app.manager.current = "player"
        elif app.songs:
            app.play_song(0)

    def toggle_mini_play(self, *_):
        app = App.get_running_app()
        if app.audio.loaded:
            app.toggle_playback()
        elif app.songs:
            app.play_song(0)

    def _filtered_songs(self):
        app = App.get_running_app()
        songs = list(app.songs)
        if self.mode == "favorites":
            songs = [s for s in songs if s["path"] in app.favorites]
        elif self.mode == "recent":
            by_path = {s["path"]: s for s in app.songs}
            songs = [by_path[p] for p in reversed(app.recent) if p in by_path]
        elif self.mode in ("playlists", "folders", "artists", "albums"):
            return []
        if self.group_filter:
            field, value = self.group_filter
            if field == "folder":
                songs = [s for s in songs if os.path.dirname(s["path"]) == value]
            else:
                songs = [s for s in songs if s.get(field) == value]
        if self.search_value:
            q = self.search_value
            songs = [s for s in songs if q in s.get("title", "").lower()
                     or q in s.get("artist", "").lower()
                     or q in s.get("album", "").lower()]
        return songs

    def refresh_list(self):
        self.song_list.clear_widgets()
        app = App.get_running_app()

        if self.mode in ("artists", "albums", "folders"):
            if self.mode == "artists":
                groups, field = sorted(set(s.get("artist", "Unknown Artist")
                                           for s in app.songs)), "artist"
            elif self.mode == "albums":
                groups, field = sorted(set(s.get("album", "Unknown Album")
                                           for s in app.songs)), "album"
            else:
                groups, field = sorted(set(os.path.dirname(s["path"])
                                           for s in app.songs)), "folder"
            self.status.text = f"{len(groups)} {self.mode}"
            for group in groups:
                label = os.path.basename(group) if field == "folder" else group
                self.song_list.add_widget(make_button(
                    label, lambda btn, g=group, f=field: self.select_group(f, g),
                    49, CARD, 11
                ))
            return

        if self.mode == "playlists":
            self.status.text = f"{len(app.playlists)} playlists"
            self.song_list.add_widget(make_button(
                "+ CREATE PLAYLIST", self.create_playlist, 46, PURPLE, 11
            ))
            for name, paths in app.playlists.items():
                self.song_list.add_widget(make_button(
                    f"{name}  -  {len(paths)} songs",
                    lambda btn, n=name: self.open_playlist(n),
                    49, CARD, 11
                ))
            return

        songs = self._filtered_songs()
        self.status.text = f"{len(songs)} songs shown"
        heading = "TOP PICKS FOR YOU" if self.mode == "all" else self.mode.upper()
        self._section(heading, "Tap any song to start listening")
        for song in songs:
            self.add_song_row(song)
        self.update_mini_player()

    def _section(self, title, subtitle=""):
        block = BoxLayout(orientation="vertical", size_hint_y=None,
                          height=dp(48), spacing=dp(1))
        block.add_widget(Label(text=f"[b]{title}[/b]", markup=True,
                               color=WHITE, font_size=dp(16),
                               halign="left", valign="middle"))
        block.add_widget(Label(text=subtitle, color=GREY, font_size=dp(10),
                               halign="left"))
        self.song_list.add_widget(block)

    def select_group(self, field, value):
        self.group_filter = (field, value)
        self.mode = "songs"
        self.refresh_list()

    def create_playlist(self, *_):
        content = BoxLayout(orientation="vertical", padding=dp(10), spacing=dp(8))
        field = TextInput(hint_text="Playlist name", multiline=False,
                          size_hint_y=None, height=dp(45))
        content.add_widget(field)
        popup = Popup(title="Create playlist", content=content,
                      size_hint=(.88, None), height=dp(180))
        def save(*_):
            name = field.text.strip()
            if not name:
                field.hint_text = "Enter a playlist name"
                return
            app = App.get_running_app()
            if name in app.playlists:
                field.text = ""
                field.hint_text = "That playlist already exists"
                return
            app.playlists[name] = []
            app.save_data()
            popup.dismiss()
            self.refresh_list()
        content.add_widget(make_button("SAVE", save, 42, PURPLE, 11))
        popup.open()

    def open_playlist(self, name):
        app = App.get_running_app()
        by_path = {s["path"]: s for s in app.songs}
        self.song_list.clear_widgets()
        self._section(name.upper(), "Tap a track to play")
        self.song_list.add_widget(make_button(
            "BACK TO PLAYLISTS", lambda *_: self.change_mode("playlists"),
            40, CARD, 10
        ))
        for path in app.playlists.get(name, []):
            if path in by_path:
                self.add_song_row(by_path[path])

    def add_song_row(self, song):
        app = App.get_running_app()
        active = (0 <= app.current_index < len(app.songs)
                  and app.songs[app.current_index]["path"] == song["path"])
        self.song_list.add_widget(SongRow(
            song, lambda selected: self.play_selected(selected), active=active
        ))

    def play_selected(self, song):
        app = App.get_running_app()
        for index, item in enumerate(app.songs):
            if item["path"] == song["path"]:
                app.play_song(index)
                return
        self.status.text = "This song is no longer in the library."

    def update_mini_player(self):
        app = App.get_running_app()
        if 0 <= app.current_index < len(app.songs):
            self.mini_title.text = app.songs[app.current_index].get("title", "Unknown")
            self.mini_play.text = "PLAY" if app.paused else "PAUSE"
        else:
            self.mini_title.text = "Nothing playing"
            self.mini_play.text = "PLAY"


# ============================================================
# PLAYER SCREEN
# ============================================================

class PlayerScreen(Screen):
    def __init__(self, **kwargs):
        super().__init__(**kwargs)
        root = BoxLayout(orientation="vertical",
                         padding=[dp(17), dp(10), dp(17), dp(10)],
                         spacing=dp(6))

        header = BoxLayout(size_hint_y=None, height=dp(42), spacing=dp(5))
        header.add_widget(Label(text="TUNOVA", color=WHITE, bold=True,
                                font_size=dp(19), halign="left"))
        header.add_widget(Label(text="NOW PLAYING", color=PURPLE,
                                bold=True, font_size=dp(11)))
        header.add_widget(make_button("MENU", self.show_options, 38, CARD, 9))
        root.add_widget(header)

        self.artwork = CircularArtwork(size_hint=(1, .34))
        root.add_widget(self.artwork)
        self.title_label = make_label("Choose a song", 18, WHITE, True, 42)
        root.add_widget(self.title_label)
        self.artist_label = make_label("TUNOVA MUSIC PLAYER", 12, GREY, False, 27)
        root.add_widget(self.artist_label)

        self.progress = Slider(min=0, max=100, value=0,
                                size_hint_y=None, height=dp(36))
        self.progress.bind(on_touch_down=self.seek_touch_down,
                           on_touch_up=self.seek_touch_up)
        root.add_widget(self.progress)

        times = BoxLayout(size_hint_y=None, height=dp(22))
        self.elapsed = Label(text="00:00", color=GREY, font_size=dp(10),
                             halign="left")
        self.remaining = Label(text="00:00", color=GREY, font_size=dp(10),
                               halign="right")
        times.add_widget(self.elapsed)
        times.add_widget(self.remaining)
        root.add_widget(times)

        controls = BoxLayout(size_hint_y=None, height=dp(66), spacing=dp(6))
        controls.add_widget(make_button("FAV", self.favorite_current, 54, CARD, 9))
        controls.add_widget(make_button("PREV",
            lambda *_: App.get_running_app().previous_song(), 54, CARD, 9))
        self.play_button = make_button("PAUSE",
            lambda *_: App.get_running_app().toggle_playback(), 60, PURPLE, 10)
        controls.add_widget(self.play_button)
        controls.add_widget(make_button("NEXT",
            lambda *_: App.get_running_app().next_song(), 54, CARD, 9))
        controls.add_widget(make_button("REPEAT",
            self.toggle_repeat, 54, CARD, 8))
        root.add_widget(controls)

        options = BoxLayout(size_hint_y=None, height=dp(40), spacing=dp(8))
        self.shuffle_button = make_button("SHUFFLE OFF", self.toggle_shuffle, 38, CARD, 9)
        self.repeat_button = make_button("REPEAT OFF", self.toggle_repeat, 38, CARD, 9)
        options.add_widget(self.shuffle_button)
        options.add_widget(self.repeat_button)
        root.add_widget(options)

        # Microphone recording controls. Recording runs in a separate
        # Android foreground service, so it is not tied to this screen.
        self.recording_status = make_label("RECORDING: OFF", 11, GREY, True, 25)
        root.add_widget(self.recording_status)
        recording_controls = BoxLayout(
            size_hint_y=None, height=dp(42), spacing=dp(8)
        )
        self.record_button = make_button(
            "START RECORDING", self.start_recording, 40, PINK, 9
        )
        self.pause_record_button = make_button(
            "PAUSE", self.pause_recording, 40, CARD, 9
        )
        self.stop_record_button = make_button(
            "STOP", self.stop_recording, 40, CARD, 9
        )
        self.pause_record_button.disabled = True
        self.stop_record_button.disabled = True
        recording_controls.add_widget(self.record_button)
        recording_controls.add_widget(self.pause_record_button)
        recording_controls.add_widget(self.stop_record_button)
        root.add_widget(recording_controls)

        root.add_widget(make_button("BACK TO MUSIC LIBRARY",
                                    self.back_library, 43, CARD, 11))
        self.add_widget(root)

    def update_song(self, song):
        self.title_label.text = song.get("title", "Unknown title")
        self.artist_label.text = f'{song.get("artist", "Unknown Artist")} - {song.get("album", "Unknown Album")}'
        self.artwork.set_artwork(song.get("cover"))
        self.progress.value = 0
        self.elapsed.text = "00:00"
        self.remaining.text = self.format_time(song.get("duration", 0))
        self.play_button.text = "PAUSE"

    def update_progress(self, position, duration):
        self.progress.max = max(float(duration), 1.0)
        app = App.get_running_app()
        if not app.is_seeking:
            self.progress.value = min(float(position), self.progress.max)
        self.elapsed.text = self.format_time(position)
        self.remaining.text = self.format_time(max(0, duration - position))

    def seek_touch_down(self, slider, touch):
        if slider.collide_point(*touch.pos):
            App.get_running_app().is_seeking = True

    def seek_touch_up(self, slider, touch):
        app = App.get_running_app()
        if slider.collide_point(*touch.pos):
            app.seek_song(slider.value)
        app.is_seeking = False

    def toggle_shuffle(self, *_):
        app = App.get_running_app()
        app.shuffle = not app.shuffle
        self.shuffle_button.text = "SHUFFLE ON" if app.shuffle else "SHUFFLE OFF"

    def toggle_repeat(self, *_):
        app = App.get_running_app()
        app.repeat = not app.repeat
        self.repeat_button.text = "REPEAT ON" if app.repeat else "REPEAT OFF"

    def favorite_current(self, *_):
        app = App.get_running_app()
        if not (0 <= app.current_index < len(app.songs)):
            return
        path = app.songs[app.current_index]["path"]
        if path in app.favorites:
            app.favorites.remove(path)
        else:
            app.favorites.append(path)
        app.save_data()

    def show_options(self, *_):
        content = BoxLayout(orientation="vertical", padding=dp(10), spacing=dp(8))
        popup = Popup(title="Playback options", content=content,
                      size_hint=(.88, None), height=dp(205))
        content.add_widget(make_button(
            "ADD CURRENT SONG TO PLAYLIST",
            lambda *_: self.add_current_to_playlist(popup), 43, CARD, 9
        ))
        content.add_widget(make_button(
            "STOP PLAYBACK", lambda *_: self.stop_and_close(popup), 43, CARD, 10
        ))
        content.add_widget(make_button("CLOSE", lambda *_: popup.dismiss(),
                                        43, PURPLE, 10))
        popup.open()

    def add_current_to_playlist(self, parent_popup):
        app = App.get_running_app()
        if not (0 <= app.current_index < len(app.songs)):
            return
        if not app.playlists:
            parent_popup.dismiss()
            self.message_popup("Create a playlist first from the library.")
            return
        song = app.songs[app.current_index]
        content = BoxLayout(orientation="vertical", padding=dp(9), spacing=dp(6))
        popup = Popup(title="Choose playlist", content=content,
                      size_hint=(.88, None), height=dp(300))
        for name in app.playlists:
            content.add_widget(make_button(
                name, lambda *_args, n=name: self.save_to_playlist(
                    n, song, popup, parent_popup
                ), 42, CARD, 10
            ))
        popup.open()

    def save_to_playlist(self, name, song, popup, parent_popup):
        app = App.get_running_app()
        path = song["path"]
        if path not in app.playlists[name]:
            app.playlists[name].append(path)
        app.save_data()
        popup.dismiss()
        parent_popup.dismiss()

    def message_popup(self, message):
        content = BoxLayout(orientation="vertical", padding=dp(10), spacing=dp(8))
        popup = Popup(title="Tunova", content=content,
                      size_hint=(.86, None), height=dp(160))
        content.add_widget(Label(text=message, color=WHITE))
        content.add_widget(make_button("OK", lambda *_: popup.dismiss(), 40))
        popup.open()

    def stop_and_close(self, popup):
        app = App.get_running_app()
        app.stop_music()
        self.title_label.text = "Choose a song"
        self.artist_label.text = "TUNOVA MUSIC PLAYER"
        self.artwork.set_artwork(None)
        self.play_button.text = "PLAY"
        popup.dismiss()

    def start_recording(self, *_):
        App.get_running_app().start_recording()

    def stop_recording(self, *_):
        App.get_running_app().stop_recording()

    def pause_recording(self, *_):
        App.get_running_app().toggle_recording_pause()

    def update_recording_ui(self, active, elapsed_text="00:00", paused=False):
        if active:
            self.recording_status.text = ("RECORDING PAUSED  " if paused else "RECORDING  ") + elapsed_text
            self.recording_status.color = GREY if paused else PINK
            self.record_button.text = "RECORDING..."
            self.record_button.disabled = True
            self.pause_record_button.text = "RESUME" if paused else "PAUSE"
            self.pause_record_button.disabled = False
            self.stop_record_button.disabled = False
        else:
            self.recording_status.text = "RECORDING: OFF"
            self.recording_status.color = GREY
            self.record_button.text = "START RECORDING"
            self.record_button.disabled = False
            self.pause_record_button.text = "PAUSE"
            self.pause_record_button.disabled = True
            self.stop_record_button.disabled = True

    def back_library(self, *_):
        self.manager.current = "library"

    @staticmethod
    def format_time(seconds):
        try:
            seconds = max(0, int(float(seconds)))
        except Exception:
            seconds = 0
        return f"{seconds // 60:02d}:{seconds % 60:02d}"


# ============================================================
# MAIN APP
# ============================================================

class TunovaMusicPlayer(App):
    def build(self):
        self.title = "TUNOVA MUSIC PLAYER"
        self.songs = []
        self.audio = HybridAudioEngine()
        self.audio.set_media_action_callback(self.handle_media_action)

        self.current_index = -1
        self.favorites = []
        self.recent = []
        self.playlists = {}
        self.paused = False
        self.shuffle = False
        self.repeat = False
        self.scanning = False
        self.is_seeking = False
        self.last_error = ""
        self.pending_delete_path = ""

        # Recording is handled by TunovaRecordingService.java, separately
        # from the music playback service.
        self.recording_active = False
        self.recording_started_at = 0.0
        self.recording_elapsed_before_pause = 0.0
        self.recording_paused = False
        self.recording_path = ""
        self.recording_rate = 48000
        self._recording_permission_pending = False

        self.load_data()

        self.manager = ScreenManager()
        self.library = LibraryScreen(name="library")
        self.player = PlayerScreen(name="player")
        self.manager.add_widget(self.library)
        self.manager.add_widget(self.player)
        self.player.update_recording_ui(False)
                if JNIUS_AVAILABLE and ANDROID_AVAILABLE:
            from android import activity
            activity.bind(
                on_activity_result=self.on_activity_result
            )

        Clock.schedule_interval(self.update_playback, .3)
        Clock.schedule_once(self.startup_scan, 1)
        return self.manager

    # Android notification/lock-screen event callback
    def handle_media_action(self, action):
        action = str(action).lower()
        print("TUNOVA MEDIA ACTION:", action)
        if action in ("next", "skip_next"):
            self.next_song()
        elif action in ("previous", "prev", "skip_previous"):
            self.previous_song()
        elif action in ("play_pause", "toggle"):
            self.toggle_playback()
        elif action in ("resume", "play"):
            if self.audio.loaded and not self.audio.is_playing():
                if self.audio.resume(self.audio.get_position()):
                    self.paused = False
                    self.update_playback_buttons()
        elif action == "pause":
            if self.audio.loaded and self.audio.is_playing():
                if self.audio.pause():
                    self.paused = True
                    self.update_playback_buttons()

    def startup_scan(self, _dt):
        if ANDROID_AVAILABLE:
            permissions = []
            for name in ("READ_MEDIA_AUDIO", "READ_EXTERNAL_STORAGE",
                         "POST_NOTIFICATIONS"):
                try:
                    permissions.append(getattr(Permission, name))
                except Exception:
                    pass
            try:
                if permissions:
                    request_permissions(permissions, self.permission_callback)
                else:
                    self.scan_music()
            except Exception as exc:

class TunovaMusicPlayer(App):
    def build(self):
        self.title = "TUNOVA MUSIC PLAYER"
        self.songs = []
        self.audio = HybridAudioEngine()
        self.audio.set_media_action_callback(self.handle_media_action)

        self.current_index = -1
        self.favorites = []
        self.recent = []
        self.playlists = {}
        self.paused = False
        self.shuffle = False
        self.repeat = False
        self.scanning = False
        self.is_seeking = False
        self.last_error = ""
        self.pending_delete_path = ""

        # Recording service state
        self.recording_active = False
        self.recording_started_at = 0.0
        self.recording_elapsed_before_pause = 0.0
        self.recording_paused = False
        self.recording_path = ""
        self.recording_rate = 48000
        self._recording_permission_pending = False

        self.load_data()

        self.manager = ScreenManager()
        self.library = LibraryScreen(name="library")
        self.player = PlayerScreen(name="player")

        self.manager.add_widget(self.library)
        self.manager.add_widget(self.player)
        self.player.update_recording_ui(False)

        # Receive Android deletion approval results
        if JNIUS_AVAILABLE and ANDROID_AVAILABLE:
            from android import activity
            activity.bind(
                on_activity_result=self.on_activity_result
            )

        Clock.schedule_interval(self.update_playback, .3)
        Clock.schedule_once(self.startup_scan, 1)

        return self.manager

    # Android notification/lock-screen event callback
    def handle_media_action(self, action):
        action = str(action).lower()
        print("TUNOVA MEDIA ACTION:", action)

        if action in ("next", "skip_next"):
            self.next_song()

        elif action in ("previous", "prev", "skip_previous"):
            self.previous_song()

        elif action in ("play_pause", "toggle"):
            self.toggle_playback()

        elif action in ("resume", "play"):
            if self.audio.loaded and not self.audio.is_playing():
                if self.audio.resume(self.audio.get_position()):
                    self.paused = False
                    self.update_playback_buttons()

        elif action == "pause":
            if self.audio.loaded and self.audio.is_playing():
                if self.audio.pause():
                    self.paused = True
                    self.update_playback_buttons()

    def startup_scan(self, _dt):
        if ANDROID_AVAILABLE:
            permissions = []

            for name in (
                "READ_MEDIA_AUDIO",
                "READ_EXTERNAL_STORAGE",
                "POST_NOTIFICATIONS"
            ):
                try:
                    permissions.append(getattr(Permission, name))
                except Exception:
                    pass

            try:
                if permissions:
                    request_permissions(
                        permissions,
                        self.permission_callback
                    )
                else:
                    self.scan_music()

            except Exception as exc:
                print("Permission request error:", exc)
                self.scan_music()

        else:
            self.scan_music()

    def permission_callback(self, _permissions, _results):
        Clock.schedule_once(
            lambda _dt: self.scan_music(), .4
        )

    # Handle Android's deletion approval result
    def on_activity_result(self, request_code, result_code, intent):
        if request_code == 7412:
            path = self.pending_delete_path

            if result_code == -1:
                Clock.schedule_once(
                    lambda _dt: self.scan_music(), .5
                )
                self.show_recording_message(
                    "Deletion request approved."
                )
            else:
                self.show_recording_message(
                    "Deletion cancelled."
                )

            self.pending_delete_path = ""

    # --------------------------------------------------------
    # MICROPHONE RECORDING
    # --------------------------------------------------------
    def start_recording(self, *_):
        """Request microphone permission, then start the Android service."""
        if self.recording_active:
            self.player.update_recording_ui(True, self.recording_elapsed_text())
            return

        if not ANDROID_AVAILABLE or not JNIUS_AVAILABLE:
            self.show_recording_message(
                "Recording is available in the Android APK, not desktop mode."
            )
            return

        if self._recording_permission_pending:
            return

        try:
            microphone_permission = getattr(Permission, "RECORD_AUDIO")
            self._recording_permission_pending = True
            request_permissions(
                [microphone_permission], self.recording_permission_callback
            )
        except Exception as exc:
            self._recording_permission_pending = False
            self.show_recording_message(
                "Could not request microphone permission: " + str(exc)
            )

    def recording_permission_callback(self, permissions, results):
        self._recording_permission_pending = False
        granted = bool(results) and all(bool(value) for value in results)
        if not granted:
            Clock.schedule_once(
                lambda _dt: self.show_recording_message(
                    "Microphone permission was not granted. Allow it in Android app settings."
                ), 0
            )
            return
        Clock.schedule_once(lambda _dt: self._start_recording_service(), 0)

    def _start_recording_service(self):
        try:
            filename = "Tunova_Recording_" + time.strftime("%Y%m%d_%H%M%S") + ".wav"
            # Java service publishes this file through Android MediaStore in Music/Tunova Recordings.
            path = os.path.join(STORAGE, "Music", "Tunova Recordings", filename)

            RecordingService = autoclass(
                "org.fabtech.tunova.TunovaRecordingService"
            )
            PythonActivity = autoclass("org.kivy.android.PythonActivity")
            activity = PythonActivity.mActivity

            # This Java method starts a microphone foreground service.
            RecordingService.startRecording(activity, path, self.recording_rate)

            self.recording_path = path
            self.recording_started_at = time.monotonic()
            self.recording_elapsed_before_pause = 0.0
            self.recording_paused = False
            self.recording_active = True
            self.player.update_recording_ui(True, "00:00")
            self.show_recording_message(
                "Recording started. It should continue when you leave Tunova or lock the screen."
            )
            print("TUNOVA RECORDING STARTED:", path)
        except Exception as exc:
            self.recording_active = False
            self.recording_path = ""
            self.player.update_recording_ui(False)
            self.show_recording_message(
                "Could not start recording. Check that TunovaRecordingService.java "
                "is included in the APK and microphone permission is allowed.\n" + str(exc)
            )
            print("TUNOVA RECORDING START ERROR:", exc)

    def stop_recording(self, *_):
        if not self.recording_active:
            self.player.update_recording_ui(False)
            return
        try:
            RecordingService = autoclass(
                "org.fabtech.tunova.TunovaRecordingService"
            )
            PythonActivity = autoclass("org.kivy.android.PythonActivity")
            RecordingService.stopRecording(PythonActivity.mActivity)
            saved_path = self.recording_path
            self.recording_active = False
            self.recording_started_at = 0.0
            self.recording_elapsed_before_pause = 0.0
            self.recording_paused = False
            self.recording_path = ""
            self.player.update_recording_ui(False)
            self.show_recording_message(
                "Recording stopped. WAV file saved in Music/Tunova Recordings:\n"
                + saved_path
            )
            print("TUNOVA RECORDING STOPPED:", saved_path)
            # Refresh the library after the recorder has finished closing the WAV file.
            Clock.schedule_once(lambda _dt: self.scan_music(), 1.0)
        except Exception as exc:
            self.show_recording_message(
                "Could not stop recording from Tunova: " + str(exc)
            )
            print("TUNOVA RECORDING STOP ERROR:", exc)

    def toggle_recording_pause(self, *_):
        if not self.recording_active:
            return
        try:
            RecordingService = autoclass("org.fabtech.tunova.TunovaRecordingService")
            PythonActivity = autoclass("org.kivy.android.PythonActivity")
            activity = PythonActivity.mActivity
            if self.recording_paused:
                RecordingService.resumeRecording(activity)
                self.recording_started_at = time.monotonic()
                self.recording_paused = False
            else:
                RecordingService.pauseRecording(activity)
                self.recording_elapsed_before_pause += max(0.0, time.monotonic() - self.recording_started_at)
                self.recording_started_at = 0.0
                self.recording_paused = True
            self.player.update_recording_ui(True, self.recording_elapsed_text(), self.recording_paused)
        except Exception as exc:
            self.show_recording_message("Could not change recording state: " + str(exc))

    def confirm_delete_song(self, song):
        content = BoxLayout(orientation="vertical", padding=dp(12), spacing=dp(9))
        popup = Popup(title="Delete permanently?", content=content, size_hint=(.88, None), height=dp(205))
        content.add_widget(Label(text="Delete this file from your phone?\n" + os.path.basename(song.get("path", "")), color=WHITE, halign="center"))
        buttons = BoxLayout(size_hint_y=None, height=dp(44), spacing=dp(8))
        buttons.add_widget(make_button("CANCEL", lambda *_: popup.dismiss(), 42, CARD, 10))
        buttons.add_widget(make_button("DELETE", lambda *_: (popup.dismiss(), self.delete_song_file(song)), 42, (0.62, .08, .18, 1), 10))
        content.add_widget(buttons)
        popup.open()

    
def delete_song_file(self, song):
    path = song.get("path", "")
    if not path or not os.path.exists(path):
        self.show_recording_message("Song file was not found.")
        return

    if (self.audio.loaded and
            0 <= self.current_index < len(self.songs) and
            self.songs[self.current_index].get("path") == path):
        self.stop_music()

    try:
        if JNIUS_AVAILABLE and ANDROID_AVAILABLE:
            Activity = autoclass("org.kivy.android.PythonActivity")
            FileManager = autoclass(
                "org.fabtech.tunova.TunovaFileManager"
            )

            result = FileManager.deleteFile(
                Activity.mActivity, path
            )

            self.library.status.text = str(result)

            # Android may require the user to approve deletion.
            # Do not remove the song from the list until approval.
        else:
            os.remove(path)
            self.scan_music()
            self.show_recording_message("Song deleted successfully.")

    except Exception as exc:
        self.show_recording_message(
            "Could not delete file:\n" + str(exc)
        )


    def recording_elapsed_text(self):
        if not self.recording_active:
            return "00:00"
        elapsed = self.recording_elapsed_before_pause
        if not self.recording_paused and self.recording_started_at:
            elapsed += max(0.0, time.monotonic() - self.recording_started_at)
        seconds = max(0, int(elapsed))
        return f"{seconds // 60:02d}:{seconds % 60:02d}"

    def show_recording_message(self, message):
        def show(_dt):
            try:
                content = BoxLayout(
                    orientation="vertical", padding=dp(10), spacing=dp(8)
                )
                popup = Popup(
                    title="Tunova Recording", content=content,
                    size_hint=(.9, None), height=dp(220)
                )
                content.add_widget(Label(
                    text=message, color=WHITE, halign="center",
                    valign="middle"
                ))
                content.add_widget(make_button(
                    "OK", lambda *_: popup.dismiss(), 40, PURPLE, 10
                ))
                popup.open()
            except Exception as exc:
                print("Recording message:", message, exc)
        Clock.schedule_once(show, 0)

    def load_data(self):
        self.data_file = os.path.join(self.user_data_dir, "tunova_data.json")
        try:
            with open(self.data_file, "r", encoding="utf-8") as file:
                data = json.load(file)
            self.favorites = data.get("favorites", [])
            self.recent = data.get("recent", [])
            self.playlists = data.get("playlists", {})
        except Exception:
            self.favorites, self.recent, self.playlists = [], [], {}

    def save_data(self):
        data = {
            "favorites": self.favorites,
            "recent": self.recent[-100:],
            "playlists": self.playlists
        }
        try:
            os.makedirs(self.user_data_dir, exist_ok=True)
            temp = self.data_file + ".tmp"
            with open(temp, "w", encoding="utf-8") as file:
                json.dump(data, file, indent=2)
            os.replace(temp, self.data_file)
        except Exception as exc:
            print("Save data error:", exc)

    def scan_music(self):
        if self.scanning:
            return
        self.scanning = True
        self.library.status.text = "Searching for music..."
        threading.Thread(target=self._scan_worker, daemon=True).start()

    def _scan_worker(self):
        found = []
        error_message = None
        scanned_paths = set()

        # Scan the phone's shared storage for ordinary music files.
        if os.path.isdir(STORAGE):
            try:
                for root, dirs, files in os.walk(STORAGE):
                    dirs[:] = [d for d in dirs
                               if d != "Android" and not d.startswith(".")]
                    for filename in files:
                        if filename.lower().endswith(FORMATS):
                            path = os.path.join(root, filename)
                            if path in scanned_paths:
                                continue
                            scanned_paths.add(path)
                            try:
                                found.append(self.read_metadata(path))
                            except Exception as exc:
                                print("Skipping file:", path, exc)
            except Exception as exc:
                error_message = "Music scan failed: " + str(exc)
        else:
            error_message = "Phone storage is unavailable. Check storage permission."

        # Recordings are currently written to Tunova's private app folder,
        # which is outside /storage/emulated/0 and was therefore missed above.
        recordings_dir = os.path.join(self.user_data_dir, "recordings")
        if os.path.isdir(recordings_dir):
            try:
                for root, _dirs, files in os.walk(recordings_dir):
                    for filename in files:
                        if filename.lower().endswith(FORMATS):
                            path = os.path.join(root, filename)
                            if path in scanned_paths:
                                continue
                            scanned_paths.add(path)
                            try:
                                found.append(self.read_metadata(path))
                            except Exception as exc:
                                print("Skipping Tunova recording:", path, exc)
            except Exception as exc:
                print("Tunova recordings scan error:", exc)
        found.sort(key=lambda item: item["title"].lower())
        Clock.schedule_once(
            lambda _dt: self._scan_finished(found, error_message), 0
        )

    def _scan_finished(self, found, error_message):
        self.songs = found
        valid = {song["path"] for song in found}
        self.favorites = [p for p in self.favorites if p in valid]
        self.recent = [p for p in self.recent if p in valid]
        for name in list(self.playlists):
            self.playlists[name] = [p for p in self.playlists[name] if p in valid]
        self.save_data()
        self.scanning = False
        self.library.status.text = error_message or f"{len(found)} songs found on this phone"
        self.library.refresh_list()

    def read_metadata(self, path):
        title = os.path.splitext(os.path.basename(path))[0]
        artist, album, duration, cover = "Unknown Artist", "Unknown Album", 0.0, None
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
                    title = get_tag("title", "TIT2", "\xa9nam") or title
                    artist = get_tag("artist", "TPE1", "\xa9ART") or artist
                    album = get_tag("album", "TALB", "\xa9alb") or album
                    try:
                        duration = float(audio.info.length or 0)
                    except Exception:
                        duration = 0.0
                    cover = self.extract_cover(path, audio)
            except Exception as exc:
                print("Metadata read error:", exc)
        return {
            "title": title, "artist": artist, "album": album,
            "duration": duration, "cover": cover, "path": path
        }

    def extract_cover(self, path, audio):
        try:
            tags = audio.tags
            if not tags:
                return None
            pictures = tags.getall("APIC") if hasattr(tags, "getall") else []
            if not pictures and hasattr(tags, "pictures"):
                pictures = tags.pictures
            if not pictures:
                try:
                    pictures = tags.get("covr", [])
                except Exception:
                    pictures = []
            if not pictures:
                return None
            picture = pictures[0]
            data = getattr(picture, "data", picture)
            if not isinstance(data, bytes):
                data = bytes(data)
            folder = os.path.join(self.user_data_dir, "covers")
            os.makedirs(folder, exist_ok=True)
            filename = hashlib.md5(path.encode("utf-8")).hexdigest() + ".jpg"
            cover_path = os.path.join(folder, filename)
            if not os.path.isfile(cover_path):
                with open(cover_path, "wb") as file:
                    file.write(data)
            return cover_path
        except Exception as exc:
            print("Artwork extraction error:", exc)
            return None

    def play_song(self, index):
        if not self.songs:
            self.library.status.text = "No songs found. Check storage permission."
            return
        index %= len(self.songs)
        song = self.songs[index]
        if not os.path.isfile(song["path"]):
            self.library.status.text = "This audio file cannot be found."
            return

        self.audio.stop()
        self.library.status.text = "Opening: " + song["title"]
        metadata = {
            "title": song.get("title", "Unknown Title"),
            "artist": song.get("artist", "Unknown Artist"),
            "album": song.get("album", "Tunova"),
            "cover": song.get("cover") or ""
        }
        if not self.audio.load_and_play(song["path"], metadata):
            self.last_error = (
                str(getattr(self.audio, "last_error", "Playback failed."))
                + "\nFile: " + song["path"]
            )
            self.library.status.text = "Playback failed. Check this audio file."
            print("TUNOVA PLAYBACK FAILURE:", self.last_error)
            return

        self.current_index = index
        self.paused = False
        path = song["path"]
        self.recent = [p for p in self.recent if p != path]
        self.recent.append(path)
        self.recent = self.recent[-100:]
        self.save_data()
        self.player.update_song(song)
        self.manager.current = "player"
        self.library.status.text = "Now playing: " + song["title"]
        self.update_playback_buttons()
        self.library.refresh_list()

    def toggle_playback(self):
        try:
            if not self.audio.loaded:
                if self.current_index >= 0:
                    self.play_song(self.current_index)
                elif self.songs:
                    self.play_song(0)
                else:
                    self.library.status.text = "Choose a song first."
                return

            if self.audio.is_playing():
                if self.audio.pause():
                    self.paused = True
            else:
                position = self.audio.get_position()
                if self.audio.resume(position):
                    self.paused = False
            self.update_playback_buttons()
        except Exception as exc:
            print("TUNOVA PLAYBACK CONTROL ERROR:", exc)
            self.library.status.text = "Playback control failed. Try again."

    def update_playback_buttons(self):
        text = "PLAY" if self.paused or not self.audio.is_playing() else "PAUSE"
        self.player.play_button.text = text
        self.library.mini_play.text = text

    def seek_song(self, position):
        if self.audio.loaded:
            self.audio.seek(position)

    def update_playback(self, _dt):
        if self.recording_active:
            self.player.update_recording_ui(True, self.recording_elapsed_text())

        if not self.audio.loaded or self.current_index < 0:
            return
        actual_playing = self.audio.is_playing()
        self.paused = not actual_playing
        self.update_playback_buttons()
        duration = self.audio.get_duration()
        position = self.audio.get_position()
        if duration > 0:
            self.player.update_progress(position, duration)
            if actual_playing and position >= duration - .45:
                self.next_song()
        self.library.update_mini_player()

    def next_song(self):
        if not self.songs:
            return
        if self.repeat and self.current_index >= 0:
            self.play_song(self.current_index)
        elif self.shuffle and len(self.songs) > 1:
            choices = [i for i in range(len(self.songs)) if i != self.current_index]
            self.play_song(random.choice(choices))
        else:
            self.play_song((self.current_index + 1) % len(self.songs))

    def previous_song(self):
        if not self.songs:
            return
        if self.audio.loaded and self.audio.get_position() > 3:
            self.seek_song(0)
        else:
            self.play_song((self.current_index - 1) % len(self.songs))

    def stop_music(self):
        self.audio.stop()
        self.paused = False
        self.current_index = -1
        self.update_playback_buttons()
        self.library.update_mini_player()

        def on_stop(self):
        try:
            self.audio.stop()
            self.audio.shutdown()
        except Exception:
            pass

    def on_activity_result(self, request_code, result_code, intent):
        if request_code == 7412:
            if result_code == -1:
                Clock.schedule_once(
                    lambda dt: self.scan_music(), 0.5
                )
                self.show_recording_message(
                    "Song deleted successfully."
                )
            else:
                self.show_recording_message(
                    "Deletion cancelled."
                )

            self.pending_delete_path = ""


if __name__ == "__main__":
    TunovaMusicPlayer().run()
