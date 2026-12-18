[app]

title = Tunova Music Player
package.name = tunova
package.domain = org.fabtech

android.add_src = android_src
source.dir = .
source.include_exts = py,png,jpg,jpeg,kv,atlas,json

version = 1.0.0

requirements = python3,kivy,pyjnius,mutagen

orientation = portrait
fullscreen = 0

services = musicservice:services/music_service.py:foreground:sticky:foregroundServiceType=mediaPlayback

android.api = 35
android.minapi = 24
android.archs = arm64-v8a
android.accept_sdk_license = True
p4a.branch = develop
p4a.extra_args = --extra-manifest-application-xml='<receiver xmlns:android="http://schemas.android.com/apk/res/android" android:name="org.fabtech.tunova.MediaActionReceiver" android:enabled="true" android:exported="false"><intent-filter><action android:name="org.fabtech.tunova.PLAY" /><action android:name="org.fabtech.tunova.PAUSE" /><action android:name="org.fabtech.tunova.NEXT" /><action android:name="org.fabtech.tunova.PREVIOUS" /></intent-filter></receiver>'

android.permissions = INTERNET,READ_EXTERNAL_STORAGE,READ_MEDIA_AUDIO,POST_NOTIFICATIONS,FOREGROUND_SERVICE,FOREGROUND_SERVICE_MEDIA_PLAYBACK

android.private_storage = True

[buildozer]

log_level = 2
warn_on_root = 1
