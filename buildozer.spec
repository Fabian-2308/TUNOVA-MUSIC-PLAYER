[app]

title = Tunova Music Player
package.name = tunova
package.domain = org.fabtech
android.add_src = android_src

android.extra_manifest_application_arguments = android_src/org/fabtech/tunova/extra_manifest_application_xml.xml
title = Tunova Music Player
package.name = tunova
package.domain = org.fabtech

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

android.permissions = INTERNET,READ_EXTERNAL_STORAGE,READ_MEDIA_AUDIO,POST_NOTIFICATIONS,FOREGROUND_SERVICE,FOREGROUND_SERVICE_MEDIA_PLAYBACK

android.private_storage = True

[buildozer]

log_level = 2
warn_on_root = 1
