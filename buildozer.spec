
[app]

title = Tunova Music Player
package.name = tunova
package.domain = org.fabtech

source.dir = .
source.include_exts = py,png,jpg,jpeg,kv,atlas,json

version = 1.0.0

requirements = python3,kivy,pyjnius,mutagen

orientation = portrait
fullscreen = 0

# Background music playback service
services = musicservice:services/music_service.py:foreground:sticky:foregroundServiceType=mediaPlayback

# Android build settings
android.api = 35
android.minapi = 24
android.archs = arm64-v8a
android.accept_sdk_license = True

# Include native Java source files
android.add_src = android_src

p4a.branch = develop

# Recording service and music notification receiver
p4a.extra_args = --extra-manifest-application-xml='<service android:name="org.fabtech.tunova.TunovaRecordingService" android:enabled="true" android:exported="false" android:foregroundServiceType="microphone" /><receiver android:name="org.fabtech.tunova.MediaActionReceiver" android:enabled="true" android:exported="false"><intent-filter><action android:name="org.fabtech.tunova.PLAY" /><action android:name="org.fabtech.tunova.PAUSE" /><action android:name="org.fabtech.tunova.NEXT" /><action android:name="org.fabtech.tunova.PREVIOUS" /></intent-filter></receiver>'

# Android permissions
android.permissions = INTERNET,READ_EXTERNAL_STORAGE,WRITE_EXTERNAL_STORAGE,READ_MEDIA_AUDIO,POST_NOTIFICATIONS,FOREGROUND_SERVICE,FOREGROUND_SERVICE_MEDIA_PLAYBACK,FOREGROUND_SERVICE_MICROPHONE,RECORD_AUDIO

# Private application storage
android.private_storage = True


[buildozer]

log_level = 2
warn_on_root = 1
