# Test fixtures

Every file here is output that a real tool printed during this project's own
runs on 2 December 2026. None of it was written by hand.

Source: Android Emulator 36.5.10, image
`android-37.0/google_apis_playstore_ps16k/arm64-v8a` (Android 17),
profile `pixel_9_pro_fold`, adb 37.0.0, aapt2 from build-tools 37.0.0.

| Folder | What | How it was recorded |
|---|---|---|
| `device/` | `wm size`, `wm density`, `cmd device_state`, `dumpsys window displays`, `dumpsys window windows`, `dumpsys activity activities`, `am stack list`, `dumpsys SurfaceFlinger --display-id`, logcat | `hingeprobe run --keep-raw` writes these per step; a few were captured with the same adb commands by hand |
| `ui/` | `uiautomator dump` and `uiautomator dump --windows` XML | saved by the tool as step evidence |
| `screens/` | downscaled screenshots saved by the tool, and the first bytes of two raw `screencap` captures | step evidence; `head -c` |
| `manifest/` | `AndroidManifest.xml` as stored in the APK, and `aapt2 dump xmltree` text for the same APK | `unzip -p app.apk AndroidManifest.xml`, `aapt2 dump xmltree --file AndroidManifest.xml app.apk` |
| `host/` | `emulator -version` | as printed |

Which app each file shows:

- `*_c*`, `subject_c_*`: test subject C (text field and list, state kept).
- `subject_d_after_fold_state_lost.xml`: subject D after the fold step.
- `*_b_*`, `subject_b_*`: subject B (runtime portrait lock). The files named
  `*_compat` come from a run with `--compat-disable UNIVERSAL_RESIZABLE_BY_DEFAULT`,
  where the lock is honoured and the app is pillarboxed.
- `activity_keyguard_after_fold.txt`: right after `adb emu fold`, lock screen showing.
- `activity_freeform_second_app.txt`: Settings focused in a second freeform window.
- `logcat_am_crash.txt`: a crash triggered with `adb shell am crash dev.hingeprobe.subject_app`.
- `logcat_settings_density_recreate.txt`: the system Settings app being recreated
  after `wm density 448` (used for the Activity-recreation parser).
- `windows_dump_two_apps.xml`: subject C and Settings both on screen in freeform.

Three files are cut-outs of longer output, as the names say:
`input_method_hidden_lines600-660.txt` (lines 600-660 of a 950 kB
`dumpsys input_method`), `power_awake_first30.txt` (first 30 lines of
`dumpsys power`), and the two `screencap_*bytes.bin` files (the raw capture is
17.8 MB; the test adds a zero-filled pixel body of the right length).

Not covered by a recorded fixture, and therefore untested against real
output: an ANR in logcat, `mInSizeCompatModeForBounds=true`, a device without
fold states, and any Android version other than 17.
