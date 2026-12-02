# Method

This file says exactly what hingeprobe does to the device, what each check
looks at, and where each check is known to be wrong. Read it before you trust
a result in either direction.

Unless a line says otherwise, everything below was observed on one setup:
Android Emulator 36.5.10, system image
`android-37.0/google_apis_playstore_ps16k/arm64-v8a` (Android 17, API 37),
device profile `pixel_9_pro_fold`, on an Apple-silicon Mac. Other images and
real devices may print different `dumpsys` text. The parsers are tested
against output recorded from that setup, plus three `ActivityRecord` dumps
from one run on a Pixel 4a with Android 13 (`tests/fixtures/`,
`activity_api33_*`). That phone run showed two differences from Android 17
which are handled now: a `}` after the class name in `ActivityRecord{...}`,
and a task that `am stack list` did not report while in split-screen. Those
fixes have not been run on Android 13 since. Version 0.2.0 was run on a
Pixel 8 with Android 17 (`examples/P_pixel8_android17`); nothing in its
`dumpsys` text was parsed wrongly.

## 1. What is run on the device

hingeprobe sends adb commands only. It installs nothing besides your APK and
puts no test code inside the app.

Install: `adb install -r -t -g <apk>`. `-g` grants the runtime permissions
the manifest declares, so that the system's permission dialog does not cover
the app (one of the third-party apps in `examples/` asks for notification
permission at first start; without `-g` the dialog was in every screenshot).
`--no-grant` leaves `-g` out. If another app's Activity is focused right
after launch anyway, the launch step says so.

Setup: `input keyevent KEYCODE_WAKEUP`, `wm dismiss-keyguard`,
`svc power stayon true`, `logcat -c`, optional `am compat enable|disable`,
then `am force-stop` and `am start -W -n <activity> --windowingMode 1`.

Seeding (once after launch, and again after any step that lost state):

1. `uiautomator dump --windows`, find the first enabled node whose class ends
   in `EditText` and that belongs to the app's package.
2. `input tap` its centre, `input text hp48213`, and if `dumpsys input_method`
   says `mInputShown=true`, `input keyevent KEYCODE_BACK` to hide the keyboard.
3. Dump again and confirm the token can be read back from a text field (the
   same string in a label or list row does not count). If not, text
   continuity is `cannot-judge` for the whole run. The field's resource id,
   when it has one, and the number of text fields on screen are remembered.
4. Find the largest `scrollable="true"` node that has labelled children,
   remember the labels now visible (the "top" set), then `input swipe` upward
   inside it up to five times until none of the top labels is visible. The
   labels visible now are the "anchors".

The transition matrix (22 steps including the launch):

| Steps | Command | Verified by |
|---|---|---|
| Rotate to 90 / 0 / 270 | `wm user-rotation lock <n>` | `mCurrentRotation` in `dumpsys window displays` |
| Fold, unfold | `adb emu fold`, `adb emu unfold` (falls back to `cmd device_state state <id>`) | `cmd device_state print-state` equals CLOSED / OPENED, it was a different state before, **and** the display's natural size changed |
| Half-open | `adb emu posture 2` | device state HALF_OPENED, and it was a different state before |
| Density change (extra) | `wm density <+15%>`, `wm density reset` | density in `dumpsys window displays` is the wanted one and differs from before |
| Split-screen | `dumpsys activity service SystemUIService WMShell splitscreen moveToSideStage <task> 1` | Activity windowing mode `multi-window`, bounds under 90% of the display, Activity on screen |
| Freeform | `settings put global enable_freeform_support 1`, restart with `am start --windowingMode 5` | windowing mode `freeform` and the Activity on screen (resumed, or paused and visible) |
| Freeform resize | `am task resize <task> l t r b` | task bounds in `am stack list`, Activity on screen |
| Second app | `am start -n com.android.settings/.Settings --windowingMode 5` | Settings is the resumed activity and the app is still visible |

Order: rotate unfolded, fold, rotate folded, unfold, half-open, open, then the
combinations (rotate to 270, fold while rotated, unfold, rotate again), density,
split-screen, freeform, resize, resize-then-rotate, second app.

**Rotation across a fold.** On this image, folding or unfolding normally
resets the display rotation to 0 (`mUserRotation` goes back to `ROTATION_0`).
The "rotate after unfolding" step therefore turns to 90 when the display is
upright and back to 0 otherwise, so that it always is a real rotation. In 2 of the
19 fold-while-rotated steps recorded with apps that have no orientation lock
(one of them is run 2 of subject C in `examples/`) the rotation survived the
fold instead. The cause was not found. The oracles judge
whatever state the device ended up in, and the report shows it, but a result
on steps 10 to 12 can differ between runs for that reason.

Launch waits up to 30 s for the Activity to be `RESUMED` with
`reportedDrawn=true`. If the app never reports a drawn frame the run goes on,
the launch step carries a note, and the letterbox check answers `cannot-judge`
for as long as `reportedDrawn=false`. (This happened with one real app, see
`examples/F_headroom_example`.)

If the device does not report the new state, the step is marked
**not exercised** and no oracle runs for it. The same happens when the device
was already in the wanted state, so the command changed nothing (for example
"rotate back to portrait" right after a rotation that the app blocked). A rotation that the display
refuses while the app asks for a fixed orientation is marked **blocked by
app** (see 2d).

**Phones.** A device with a single device state has no fold or posture
steps (six "not exercised"). On the Pixel 8 two more things kept steps from
being exercised: `am task resize` to 432 px width gave a 577 px wide window
(the bounds must match what was asked within 4 px, so the step does not
count although the window did change size), and `wm user-rotation lock 1` did
not turn the display while a freeform window was in front. When no exercised
step ran on a display of 600dp or more, the report says so under "Worth a
look".

**Freeform on a phone.** On the Pixel 4a (Android 13) `am start
--windowingMode 5` produced an ActivityRecord in mode `freeform` that was
stopped and never shown. The first version of the tool called that step
verified. Now the Activity must be on screen; if it is not, the step is not
exercised and the app is started again in fullscreen. In the two phone runs
the system left the app in different states afterwards (stopped in one,
back in fullscreen in the other); why they differed was not found.

After every command the tool polls display size, rotation, device state, app
bounds, Activity state and pid until two reads 0.7 s apart agree (12 s limit),
then waits `--settle` seconds (default 1.5).

**Sleep on fold.** On this emulator, `adb emu fold` puts the device to sleep
or shows the lock screen. A closed real foldable does the same by default. The
tool then sends `KEYCODE_WAKEUP` and `wm dismiss-keyguard` and notes it in the
step. So every fold step also puts the app through stop and start. That is
harsher than a fold with "continue using apps on fold" switched on.

At the end the tool stops the app, resets density, rotation, device-state
override and compat overrides, goes back to the fold state it found, and
puts back the four settings it changed (`accelerometer_rotation`,
`user_rotation`, `enable_freeform_support`, `stay_on_while_plugged_in`). It
then reads density override, fold state, rotation mode and those settings
again and prints a warning for anything that is not as it was found. The
same happens after Ctrl-C, `kill` (SIGTERM) or a closed terminal (SIGHUP); a
second signal during the restore is ignored. An APK that was not on the
device before the run is uninstalled (`--keep-installed` leaves it). An app
that was already installed is replaced by `install -r` and left in place.

## 2. The oracles

Each oracle returns `pass`, `fail` or `cannot-judge` plus the values it used.
Only `fail` changes the exit code.

### (a) Process

- Reads: `pidof <package>` before and after; logcat (`main,system,crash,events`
  since the step began) for `am_crash`, `am_anr`, `am_proc_died`,
  `am_proc_start`, `am_kill`, `FATAL EXCEPTION`, `ANR in <package>`.
- Fail: crash or ANR logged, pid changed, process gone.
- False positives: a process the system killed for memory while the step ran
  counts as a fail even though the app did nothing wrong. Multi-process apps:
  only the main process name is followed.
- False negatives: a crash in a second process; a crash whose log lines fell
  out of the logcat buffer; an ANR (the ANR patterns have **not** been checked
  against a real ANR, only crashes were recorded). If logcat returns no
  parsable line at all for a step, the result is still `pass` on the pid alone
  and the summary says that the log could not be checked.

### (b) Activity recreated

- Reads: the `ActivityRecord{id ...}` on top before and after, and event-log
  tags `wm_relaunch_activity`, `wm_relaunch_resume_activity`,
  `wm_on_create_called`, `wm_on_destroy_called`, matched by package or by
  ActivityRecord id.
- Never a fail. Recreation is normal Android behaviour; `pass` means "not
  recreated", `cannot-judge` means "recreated, look at state continuity".
- False negatives: apps with several Activities where a different one is
  recreated; event-log tags renamed in another Android release.

### (c) Letterbox / pillarbox

- Reads: Activity bounds (`mBounds` in `CurrentConfiguration`), the task bounds
  from `am stack list`, the main window frame from `dumpsys window windows`,
  the flags `areBoundsLetterboxed` and `mInSizeCompatModeForBounds`, and a
  screenshot.
- Fail: the system flags the bounds as letterboxed, or the Activity is smaller
  than its task by more than 2 px, or the window is smaller than the Activity.
- Display cutout: with `letterboxReason=DISPLAY_CUTOUT` and Activity bounds
  equal to the display, the system only keeps the window out of the camera
  cutout (seen in landscape on the folded cover display, on the Pixel 4a,
  and in every fullscreen step of third-party example T5 on the inner
  display). That is the app's cutout mode, so it is a `pass` with the reason
  named in the summary, and the steps are listed under "Worth a look". The
  first version reported it as a letterbox.
- In a window (split-screen, freeform) the app is compared with its task. If
  `am stack list` gives no bounds for that task the result is `cannot-judge`.
  The first version compared with the whole display instead, which made a
  correct split-screen half look letterboxed in the Pixel 4a run.
- Small displays: if the letterbox is on a fullscreen display under 600dp
  smallest width (the folded cover screen of the tested profile is sw443dp),
  the result is `cannot-judge` and listed under "Worth a look"; `--strict`
  makes it a fail. Reason: Google's Tier 3 page says to test on sw >= 600dp,
  and Android still honours `maxAspectRatio` and orientation requests below
  that. Whether Google will count the folded state is not published, so the
  default does not claim it.
- Screenshot check: the raw screenshot is shrunk to about 540 px. A side bar is
  a run of columns, from the edge inwards, where every pixel (ignoring the top
  and bottom 8%) has the same colour within 6/255. Matching bars of at least
  12% on both sides are reported. (At 6% the default React Native start
  screen, which has 8% page margins on the unfolded display, was flagged on
  every step; the system pillarbox in the test runs measured 13.8%. The
  threshold is a judgement call between those two observations.) The pixels never cause a fail on their own:
  if bounds say "fills" and the picture shows bars, the result is
  `cannot-judge`, because a plain centred design looks the same.
- `cannot-judge` also when the Activity has `reportedDrawn=false`, or when the
  screenshot is one flat colour or nearly so (side runs covering 90% of the
  width, or top and bottom runs covering 90% of the height) **and** the UI
  tree shows no labelled element of the app: the system gave the app the full
  area, but nothing shows that the app is using it.
- False positives: none known for the bounds check. An app that is legitimately
  not resizable (a game) is still reported as letterboxed.
- A screenshot that is almost one colour is only held against the app when
  the UI tree shows no labelled element of it (or there is no UI tree). The
  first rule looked at the picture alone and answered `cannot-judge` for a
  correctly drawn white note page (third-party example T1, 4 of 22 steps) and
  for subject D in 2 steps. Possible wrong `pass` from the new rule: an app
  whose views exist and are labelled but which paints nothing.
- False negatives: an app that fills its window but draws its own content in a
  narrow column gets `cannot-judge` at best. Stretched or clipped layouts are
  not detected at all. The `mInSizeCompatModeForBounds` path has not been seen
  set to true in any recorded run.

### (d) Orientation lock at runtime

- Reads: `requestedOrientation` of the ActivityRecord (the value in force at
  runtime, which includes `Activity.setRequestedOrientation`, so Flutter's
  `SystemChrome.setPreferredOrientations` and Expo's `"orientation"` show up
  here), display rotation before and after, app bounds, and the manifest's
  `screenOrientation` when an APK was given.
- Fail: the display is landscape and the app's bounds are portrait (or the
  other way round), or the system gives `letterboxReason=FIXED_ORIENTATION`.
  A letterbox with `letterboxReason=ASPECT_RATIO` is left to check (c).
- Blocked rotation: if the display did not rotate and the app requests a fixed
  orientation, the step is "blocked by app". On a display under 600dp smallest
  width this is `cannot-judge` (Google tests Tier 3 at sw >= 600dp, and locking
  a phone-sized screen is allowed); with `--strict` it is a fail. On a larger
  display it is a fail.
- "Set at runtime, not in the manifest" is said when the runtime request is
  fixed and the manifest entry of the Activity that is on top (not of the
  launcher Activity, which can be a splash screen; an activity-alias is
  followed to its target) declares none. With a package-name target there is
  no manifest, and the report does not say where the lock comes from.
- False positives: "blocked by app" is inferred, not proven: the tool does not
  check that the display would have rotated without the app. A launcher or
  system policy that pins the outer display would look the same.
- False negatives: an app that locks orientation only on some screens (the
  tool stays on the launch screen); on Android 16+ the system ignores the lock
  on large displays for apps targeting API 36+, so nothing is visible there.
  Use `--compat-disable UNIVERSAL_RESIZABLE_BY_DEFAULT` to see the older
  behaviour.

### (e) State continuity

- Reads: the `uiautomator` tree after the step.
- Typed text: pass if the token is in a text field of the app. Fail if it is
  not and the field that was typed into is in the tree: the field with the
  remembered resource id, or, when fields have no ids (Flutter, React
  Native), at least as many fields as were on screen when the token was
  typed. `cannot-judge` if there is no field, the field with that id is
  missing, or fewer fields are in the tree than before (the typed one may be
  scrolled out or covered).
- Scroll: pass if any anchor label is still visible; fail if none is and a
  label that had been scrolled out is visible again; `cannot-judge` otherwise.
- After a fail the tool types and scrolls again so the next step is judged on
  its own. If the token typed again cannot be read back, the text half is
  `cannot-judge` on the next step and the tool types once more after it. (In
  the Pixel 8 run of subject D this happened after step 9, and the version
  used there did not try again, so steps 12 and 15 were judged on the scroll
  position alone.)
- `cannot-judge` whenever the app shows no editable field or no scrollable
  list with readable children to `uiautomator`. A Flutter app with semantics
  disabled, a canvas or game UI, or a screen with no input lands here. The
  tool never guesses.
- False positives: an app that clears a search box on purpose when the layout
  changes; a list that re-sorts or refreshes from the network between steps.
- No verdict where one was possible by eye: a field that filters the token
  (number-only inputs, input masks) or does not expose its text to
  accessibility. Both happened with the calculator field of Unitto: the
  screenshots show the digits kept on every step, the tool says
  `cannot-judge`.
- False negatives: a list that jumps a little but stays in the scrolled area
  still passes ("rough" position only); state that is not text or scroll
  (selection, playback position, form validation, navigation stack) is not
  looked at; only the first field and the largest list on the launch screen
  are used.

### (f) Static cross-check

- Reads the manifest with `aapt2 dump xmltree` from the SDK build-tools, or
  with the built-in binary XML reader when aapt2 is missing. Both give the same
  result on the four test manifests (`tests/test_manifest.py`).
- Reports `screenOrientation`, `resizeableActivity`, `minAspectRatio`,
  `maxAspectRatio`, `configChanges`, `targetSdkVersion`, and says when a
  runtime orientation request is not in the manifest.
- Never a fail. A declared restriction gives `cannot-judge`, because whether
  it bites depends on `targetSdkVersion` and the OS, which the dynamic steps
  observe directly. For a static gate use a static tool (see README, prior art).
- A launcher `activity-alias` is followed to its target Activity, and one
  note is written per target (an app with twenty selectable launcher icons
  has twenty aliases of one Activity).
- Limits: only reads the base APK (not app bundles or split APKs); resource
  references (`@bool/...`) are not resolved; `minAspectRatio` read through the
  built-in parser relies on the attribute name being in the string pool. The
  `configChanges` note is about the launcher Activity; when that is a splash
  screen which starts another Activity, the note describes the splash screen.
  A restriction on any Activity is listed, also one the run never opens (a
  widget configuration screen, for example).

## 3. Roll-up to Google's test IDs

| Test ID | Steps | Oracles that can fail it |
|---|---|---|
| `T-Config_Orientation` | launch, rotate (both fold states), fold, unfold | letterbox, orientation lock |
| `T-Config_State` | rotate, fold, unfold, half-open, open | state continuity, process |
| `T-Config_Combinations` | rotate-then-fold steps, resize-then-rotate | all four |
| `T-Multi-Window_Functionality` | split-screen, freeform, resize, second app | all four |
| `X-Density_Change` (hingeprobe extra, not a Google ID) | density change and reset | all four |

Per test ID, each oracle in the right-hand column gets its own status over
the tagged steps: `fail` if it failed on any step, `pass` if it passed on at
least one, `cannot-judge` otherwise. The test ID is `fail` if any of them
failed, `pass` only if all of them passed, and `cannot-judge` if one of them
never had anything to look at. So a default counter app, which has no text
field, gets `cannot-judge` for `T-Config_State` even though its process
survived every step. The per-oracle counts are printed next to each result.

This mapping is the author's reading of the Tier 3 page. Google has not
published a test procedure in this detail, and has not said how Play will
judge Tier 3.

## 4. Known gaps in the matrix

- A system dialog over the app, such as "System UI isn't responding", is not
  detected either. It happened once on an overloaded host; that run answered
  `cannot-judge` for state on every step and was thrown away.
- Nothing on screen is dismissed. An app's own first-run dialog stays open for
  the whole run and only what is in front is tested (third-party example T3).
  A system overlay that is not an Activity, such as the "Viewing full screen"
  hint Android shows over an immersive app, is not detected at all (T5). A
  permission dialog is avoided by `install -g` and, when another app's
  Activity has focus after launch, the launch step and the report say so (seen
  once, in a run with `--no-grant` that is not committed).
- `uiautomator dump` needs an idle screen. An app with an animation that never
  ends makes every dump fail after several seconds (T4). After the first call
  in which all three attempts failed, later calls try once; the state check
  then answers `cannot-judge` and quotes what the device said.

- The first time an app is letterboxed, Android shows a "See and do more"
  education dialog over it. The tool does not dismiss it, so it is in the
  screenshot of that step (see `examples/B_compat_pre_api36_behaviour`, step 1).
  It could get in the way of the UI dump for an app that has text fields and
  is letterboxed; that combination was not among the test subjects.

- Split-screen is entered by moving the app's task to one half. The other half
  stays empty. No adb command was found on this image that puts a second app
  in the other half, or that leaves split-screen without restarting the app.
  Rotating while in this state made the system report bounds larger than the
  display, so that step was removed.
- Freeform needs a restart of the app (`am start --windowingMode 5` does not
  move a running task), so "fullscreen to freeform" is not a continuity test.
- Desktop windowing (`WMShell desktopmode`) is disabled on the tested image.
- Both displays of the tested AVD are 390 dpi, so folding does not change
  density. The density step uses `wm density` instead and is labelled as an
  extra.
- Rotation uses `wm user-rotation lock`, not the emulated sensor.
- Only the launch screen is tested.
