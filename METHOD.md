# Method

This file says exactly what hingeprobe does to the device, what each check
looks at, and where each check is known to be wrong. Read it before you trust
a result in either direction.

Everything below was observed on one setup: Android Emulator 36.5.10, system
image `android-37.0/google_apis_playstore_ps16k/arm64-v8a` (Android 17, API
37), device profile `pixel_9_pro_fold`, on an Apple-silicon Mac. Other images
and real devices may print different `dumpsys` text. The parsers are tested
only against output recorded from that setup (`tests/fixtures/`).

## 1. What is run on the device

hingeprobe sends adb commands only. It installs nothing besides your APK and
puts no test code inside the app.

Setup: `input keyevent KEYCODE_WAKEUP`, `wm dismiss-keyguard`,
`svc power stayon true`, `logcat -c`, optional `am compat enable|disable`,
then `am force-stop` and `am start -W -n <activity> --windowingMode 1`.

Seeding (once after launch, and again after any step that lost state):

1. `uiautomator dump --windows`, find the first enabled node whose class ends
   in `EditText` and that belongs to the app's package.
2. `input tap` its centre, `input text hp48213`, and if `dumpsys input_method`
   says `mInputShown=true`, `input keyevent KEYCODE_BACK` to hide the keyboard.
3. Dump again and confirm the token can be read back. If not, text continuity
   is `cannot-judge` for the whole run.
4. Find the largest `scrollable="true"` node that has labelled children,
   remember the labels now visible (the "top" set), then `input swipe` upward
   inside it up to five times until none of the top labels is visible. The
   labels visible now are the "anchors".

The transition matrix (22 steps including the launch):

| Steps | Command | Verified by |
|---|---|---|
| Rotate to 90 / 0 / 270 | `wm user-rotation lock <n>` | `mCurrentRotation` in `dumpsys window displays` |
| Fold, unfold | `adb emu fold`, `adb emu unfold` (falls back to `cmd device_state state <id>`) | `cmd device_state print-state` equals CLOSED / OPENED **and** the display's natural size changed |
| Half-open | `adb emu posture 2` | device state HALF_OPENED |
| Density change (extra) | `wm density <+15%>`, `wm density reset` | density in `dumpsys window displays` |
| Split-screen | `dumpsys activity service SystemUIService WMShell splitscreen moveToSideStage <task> 1` | Activity windowing mode `multi-window` and bounds under 90% of the display |
| Freeform | `settings put global enable_freeform_support 1`, restart with `am start --windowingMode 5` | windowing mode `freeform` |
| Freeform resize | `am task resize <task> l t r b` | task bounds in `am stack list` |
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

After every command the tool polls display size, rotation, device state, app
bounds, Activity state and pid until two reads 0.7 s apart agree (12 s limit),
then waits `--settle` seconds (default 1.5).

**Sleep on fold.** On this emulator, `adb emu fold` puts the device to sleep
or shows the lock screen. A closed real foldable does the same by default. The
tool then sends `KEYCODE_WAKEUP` and `wm dismiss-keyguard` and notes it in the
step. So every fold step also puts the app through stop and start. That is
harsher than a fold with "continue using apps on fold" switched on.

At the end the tool stops the app, resets density, rotation, device-state
override and compat overrides, and puts back the three settings it changed
(`accelerometer_rotation`, `user_rotation`, `enable_freeform_support`).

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
  against a real ANR, only crashes were recorded).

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
  width): the system gave the app the full area, but nothing shows that the
  app is using it.
- False positives: none known for the bounds check. An app that is legitimately
  not resizable (a game) is still reported as letterboxed.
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
  fixed and the manifest declares none.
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
- Typed text: pass if the token is anywhere in the app's nodes; fail if an
  editable field is present without it; `cannot-judge` if neither.
- Scroll: pass if any anchor label is still visible; fail if none is and a
  label that had been scrolled out is visible again; `cannot-judge` otherwise.
- After a fail the tool types and scrolls again so the next step is judged on
  its own.
- `cannot-judge` whenever the app shows no editable field or no scrollable
  list with readable children to `uiautomator`. A Flutter app with semantics
  disabled, a canvas or game UI, or a screen with no input lands here. The
  tool never guesses.
- False positives: an app that clears a search box on purpose when the layout
  changes; a list that re-sorts or refreshes from the network between steps;
  a field that rejects the token (number-only inputs, input masks).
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
- Limits: only reads the base APK (not app bundles or split APKs); resource
  references (`@bool/...`) are not resolved; `minAspectRatio` read through the
  built-in parser relies on the attribute name being in the string pool.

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
