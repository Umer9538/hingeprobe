# Example runs

Real runs of hingeprobe on 2 December 2026. Nothing here is edited by hand. `scripts/collect_examples.py`
copied the files in and made two mechanical changes: screenshots are halved, and the directory part of the APK
path in the logged `adb install` command is cut off (the tool itself now logs only the file name).

Two versions of the tool made these runs; each `report.json` says which (`tool.version`):

- Folders `A_` to `S_`, `run1` and `run2`: version 0.1.0, the first commit. They are kept as they were made.
- `A_flutter_default/recheck_0.2.0` and `D_flutter_state_lost/recheck_0.2.0`: the same two APKs run once more
  with version 0.2.0, reports only. For A every check on every step gives the same result as in `run1`. For D
  two results differ, both the letterbox check (steps 1 and 12): `cannot-judge` in `run1` because the
  screenshot counted as nearly blank, `pass` now (see the last rule in the next paragraph).
- Folders `T1_` to `T5_`: third-party apps, version 0.2.0, see [Third-party apps](#third-party-apps).
- `P_pixel8_android17`: subjects C and D on a physical phone, version 0.2.0, see
  [Physical phone](#physical-phone-pixel-8-android-17).

Version 0.2.0 differs from 0.1.0 in what it reports for a display-cutout inset, for a window whose task bounds
are missing, for typed text found outside a text field, for a fold or density step that changed nothing, for
a window step where the app is not on screen, for a lock on an Activity other than the launcher, and for a
nearly blank screenshot of an app whose UI tree has labelled elements (METHOD.md has the rules). A scan of the 0.1.0 reports found none of these cases in them except possibly the third (no
`DISPLAY_CUTOUT` reason, task bounds present for every window, no fold or density step with the same state
before and after, the Activity resumed in every exercised window step, the Activity on top always the
launcher). The third cannot be read from a report. The last one applies to D only (steps 1 and 12 in its 0.1.0
reports), and that is the difference the D re-run shows. So the 0.1.0 results were not regenerated; A and D
were run again, B, C, E, E2, F and S were not.

Setup for every run: Android Emulator 36.5.10, AVD from the `pixel_9_pro_fold` profile with image
`android-37.0/google_apis_playstore_ps16k/arm64-v8a` (Android 17, API 37), `-no-window -gpu swiftshader_indirect`,
3 GB guest RAM, on a MacBook Pro M1 (macOS 27.3, 16 GB). Inner display 2076x2152, cover display 1080x2424, both
390 dpi. The 0.2.0 runs (the two `recheck_0.2.0` folders and T1 to T5) used the same AVD started with
`-no-window -no-audio -no-boot-anim` and no `-gpu` option.

Folders `A_` to `S_` are the test subjects (sources and build commands in
[`../testapps/`](../testapps/README.md)), `T1_` to `T5_` the third-party apps. Each has:

- `run1/report.json`, `run1/report.md`: the reports.
- `run1/steps/<step>/after_screenshot.png`: screenshot after the step. The tool saves it at a quarter of the
  display size; `scripts/collect_examples.py` halved it again for this repository (about 270 px wide).
- `run1/steps/<step>/after_state.txt`: what the device reported (display, fold state, pid, task, window, the
  app's `ActivityRecord` from `dumpsys activity`).
- `run1/stdout.txt`: what the command printed.
- `run2/`: the same subject run a second time; reports and `stdout.txt` only.

The reports also link to `after_ui.xml` and `logcat_filtered.txt` for each step. Those files are written on every
run but are **not committed** here, to keep the repository small. The links to them in the committed reports
are therefore dead.

Command used (the compat row adds `--compat-disable UNIVERSAL_RESIZABLE_BY_DEFAULT`):

```bash
hingeprobe run <apk> -s emulator-5554 -o <dir> -q
```

## Expected and observed

`python3 scripts/check_expectations.py` re-checks every line below against the committed JSON, and the unit
tests run it.

<!-- expectations:start -->
- Pixel 8 (Android 17, version 0.2.0, `--allow-physical --skip density`), subject C: 11 steps exercised and 11 not (6 fold or posture steps: the phone has no fold states; 2 skipped; the narrow freeform resize: the window stayed wider than asked; 2 rotations in freeform: the display did not turn). No check fails, and state continuity passes on all 9 steps where it is judged: holds
- Pixel 8, subject D: the same 11 steps exercised. State continuity fails on the 8 steps that change the app's size (1, 2, 4, 5, 9, 12, 15, 18) and passes when a second app takes focus (21); nothing else fails. On steps 12 and 15 the fail rests on the scroll position alone: the token typed again after step 9 could not be read back, so the text part is cannot-judge there: holds
- A, run once more with version 0.2.0 (`recheck_0.2.0/`): every check on every step gives the same result as in run 1: holds
- D, run once more with version 0.2.0 (`recheck_0.2.0/`): every check on every step gives the same result as in run 1, except the letterbox check on steps 1 and 12: `cannot-judge` ("almost one flat colour") in run 1, `pass` now: holds
- A (clean app): no check fails: run 1 holds, run 2 holds
- A: state continuity is cannot-judge on every step (no text field, no list): run 1 holds, run 2 holds
- A: every one of the 22 steps was exercised: run 1 holds, run 2 holds
- B: the runtime lock is seen (requestedOrientation PORTRAIT) and reported as not in the manifest: run 1 holds, run 2 holds
- B: the rotation on the folded cover display (step 4) is blocked by the app: run 1 holds, run 2 holds
- B: on this Android 17 image the lock causes no fail (the inner display ignores it): run 1 holds, run 2 holds
- B with UNIVERSAL_RESIZABLE_BY_DEFAULT disabled: letterbox and orientation-lock fail on every fullscreen step where the inner display is in landscape, and on no other step: run 1 holds, run 2 holds
- B (compat): the screenshot scan independently finds side bars in each of those steps: run 1 holds, run 2 holds
- C: no check fails: run 1 holds, run 2 holds
- C: state continuity passes on every step where it applies: run 1 holds, run 2 holds
- D: state continuity fails on exactly the steps where the app's bounds or density changed, and passes on the others: run 1 holds, run 2 holds
- D: nothing else fails (process, letterbox, orientation lock): run 1 holds, run 2 holds
- E (default React Native app): the Activity is recreated on the density change and on the density reset, and on no other step: run 1 holds, run 2 holds
- E: the static check notes that configChanges lacks density: run 1 holds, run 2 holds
- E2: typed text and scroll position are lost on both density steps, where the Activity is recreated: run 1 holds, run 2 holds
- E2: state is kept on every rotate, fold, unfold, split-screen and resize step: run 1 holds, run 2 holds
- F: the app never reported a drawn frame on this emulator; the tool says so and fails nothing: run 1 holds, run 2 holds
- S: the static check lists screenOrientation, resizeableActivity and maxAspectRatio: run 1 holds, run 2 holds
- S: on the inner display the restrictions have no effect; on the folded cover display the app is letterboxed (reported, not counted as a fail without --strict): run 1 holds, run 2 holds
- S with --strict: the same cover-display letterbox is counted as a fail on every folded step, and the blocked rotation as an orientation-lock fail: run 1 holds, run 2 holds
- T1 (Fossify Notes): all 22 steps were exercised, no check failed, and the same process was alive after every step: run 1 holds, run 2 holds
- T1: the app's bounds equal the display or its window on every step (letterbox check passes on all 22): run 1 holds, run 2 holds
- T2 (Unitto): all 22 steps were exercised, no check failed, and the same process was alive after every step: run 1 holds, run 2 holds
- T2: the app's bounds equal the display or its window on every step (letterbox check passes on all 22): run 1 holds, run 2 holds
- T3 (Obtainium): all 22 steps were exercised, no check failed, and the same process was alive after every step: run 1 holds, run 2 holds
- T3: the app's bounds equal the display or its window on every step (letterbox check passes on all 22): run 1 holds, run 2 holds
- T4 (LocalSend): all 22 steps were exercised, no check failed, and the same process was alive after every step: run 1 holds, run 2 holds
- T4: the app's bounds equal the display or its window on every step (letterbox check passes on all 22): run 1 holds, run 2 holds
- T5 (Markor): all 22 steps were exercised, no check failed, and the same process was alive after every step: run 1 holds, run 2 holds
- T5: the app's bounds equal the display or its window on every step (letterbox check passes on all 22): run 1 holds, run 2 holds
- T1: in steps 3, 5, 9 and 10 the screenshot of the white note page counts as "nearly blank" in the bar scan; the letterbox check still passes there because the UI tree has labelled elements of the app: run 1 holds, run 2 holds
- T1: the typed token was read back from the note field (found by its resource id) after every step where state continuity was judged: run 1 holds, run 2 holds
- T2: the token could not be read back from the calculator field, so state continuity is cannot-judge on every step (the screenshots show the digits kept; the tool cannot see that): run 1 holds, run 2 holds
- T3: no text field or list was exposed on the first screen (the app's welcome dialog is open), so state continuity is cannot-judge on every step: run 1 holds, run 2 holds
- T3: installed with -g, no other app's window had focus after launch: run 1 holds, run 2 holds
- T4: state continuity is cannot-judge on every step; on most steps `uiautomator dump` itself failed ("could not get idle state": the first screen has an animation that never stops): run 1 holds, run 2 holds
- T5: state continuity is cannot-judge on every step (the first screen is the app's introduction pages): run 1 holds, run 2 holds
<!-- expectations:end -->

## Third-party apps

Five open-source Android apps that were not written for this tool. Each APK is the release build the project
itself publishes on GitHub, downloaded on 2 December 2026. The SHA-256 below was computed after the download and
is the same value GitHub shows for the release asset; each `report.json` records it too (`app.apk.sha256`).
The APKs are not in this repository.

| | App | Version | UI toolkit | APK (from the project's GitHub releases) | SHA-256 |
|---|---|---|---|---|---|
| T1 | Fossify Notes | 1.7.0 | Android Views | [`notes-13-foss-release.apk`](https://github.com/FossifyOrg/Notes/releases/download/1.7.0/notes-13-foss-release.apk) | `5a56e0e39cc488e1f3b947d3801006d3b7450ec73c67f03195c64c5fd3b6bced` |
| T2 | Unitto | 76 | Jetpack Compose | [`androidApp-release.apk`](https://github.com/sadellie/unitto/releases/download/76/androidApp-release.apk) | `704cbe156d602cb01663242c0b25052910342ee00796de5893a9ee19c28569bd` |
| T3 | Obtainium | 1.7.5 | Flutter | [`app-arm64-v8a-release.apk`](https://github.com/ImranR98/Obtainium/releases/download/v1.7.5/app-arm64-v8a-release.apk) | `dd80da62348d5ad57a8d53ef4247f90d4f58c396a4ab797218ca3eb6d3b96918` |
| T4 | LocalSend | 1.19.0 | Flutter | [`LocalSend-1.19.0-android-arm64v8.apk`](https://github.com/localsend/localsend/releases/download/v1.19.0/LocalSend-1.19.0-android-arm64v8.apk) | `bdc69f794ef493dbcf437f2ba8d959ece1712eff50f3f6274970f11c5bdb1bce` |
| T5 | Markor | 2026.10.0 | Android Views | [`net.gsantner.markor-v164-2026.10.0-flavorDefault-release.apk`](https://github.com/gsantner/markor/releases/download/v2026.10.0/net.gsantner.markor-v164-2026.10.0-flavorDefault-release.apk) | `c105bf5cc9530f7486b984323a185c17086b459a56ec936a5990ceb8da3d8440` |

The UI toolkit column is read from the APK's file list and the UI tree (a `libflutter.so`; a tree of
`android.view.View` nodes without resource ids for Compose; nodes with resource ids for Views). It was not
checked against the projects' source.

Command: `hingeprobe run <apk> -s emulator-5554 -o <dir> -q`, twice per app, a fresh install each time (the
tool uninstalls the app at the end of a run). The apps were chosen before any of them was run; none was
dropped.

What the tool reported and what the screenshots of run 1 show, compared by hand:

| | Tool | Screenshots | Agreement |
|---|---|---|---|
| T1 | every check passes; typed text found again on all 20 judged steps | the note text is on screen after every step; the app fills the display, the split half and each freeform size | agrees. In a first pair of runs the letterbox check said `cannot-judge` in steps 3, 5, 9 and 10 (white page, "nearly blank"); the rule was changed and the app run twice again, and these are the committed runs |
| T2 | letterbox, lock and process pass; state `cannot-judge` (token not readable from the field) | the digits `48 213` stay in the calculator field after every step; the app fills every size | agrees where the tool gave a verdict; the tool gave none for state although it is visibly kept |
| T3 | letterbox, lock and process pass; state `cannot-judge` (no field or list exposed) | the app's own welcome dialog is open over an app list in every step; the app fills every size | agrees; nothing behind the dialog was tested |
| T4 | letterbox, lock and process pass; state `cannot-judge` (`uiautomator dump` fails: "could not get idle state") | a screen with a navigation rail (or bottom bar when narrow), an animated logo and no input; fills every size | agrees |
| T5 | letterbox, lock and process pass; in the 16 fullscreen steps the summary adds that the window is kept out of the display cutout, and the report lists that under "Worth a look"; state `cannot-judge` | the app's introduction pages, with Android's "Viewing full screen" hint over them in the fullscreen steps, and a black strip at the cutout edge of the display (136 px of 2152 when unfolded and upright) | agrees on bounds, and the strip is reported as what it is. The hint covers part of the app and the tool does not notice it |

Things these five runs do not show: a failing check on a third-party app (none failed, so the fail paths are
still only shown by subjects written for this tool); the scroll check on a third-party app; any app with a
portrait lock or a letterbox; anything past the first screen.

An earlier try of T3 with version 0.1.0 behaviour (install without `-g`) had the system's notification
permission dialog over the app in all 22 steps, and five freeform steps were not exercised. That run is not
committed; it is why `-g` is now the default. An earlier try of T4 took about 20 minutes because each
`uiautomator dump` waited for an idle screen that never came; the committed runs still took 10 and 12 minutes.

The runs of T2 to T5 were made while the last changes of 0.2.0 were still being written; the two T1 runs and
the A and D re-runs were made with the final code. What differs between the code that made T2 to T5 and the
final code does not touch what those eight reports contain: the "display cutout" line under "Worth a look"
(added before both T5 runs; no other run has a cutout case), the nearly-blank rule (none of the eight has a
nearly blank screenshot), another try after a retyped token is not read back (in none of the eight was a token
ever read back), a line for runs entirely below 600dp (none), and error messages of `hingeprobe render` and
`hingeprobe manifest`.

One run of T1 was thrown away and is not counted above: it was made right after the emulator booted on a
heavily loaded host, Android showed "System UI isn't responding" over the app for the whole run, and the tool
did not notice (it answered `cannot-judge` for state on every step). A system dialog over the app is one of
the known gaps in METHOD.md.

## Physical phone (Pixel 8, Android 17)

`P_pixel8_android17/C_flutter_state_kept` and `P_pixel8_android17/D_flutter_state_lost`: one run each of
subjects C and D on a Pixel 8 (Android 17, 1080x2400, 420 dpi, sw411dp) over wireless adb, made by the
repository owner with version 0.2.0 (commit `5020d46`):

```bash
hingeprobe run subject_c.apk -s <serial> --allow-physical --skip density -o <dir>
```

Only `report.json` and `report.md` are committed, and `scripts/collect_examples.py --physical` replaced the adb
serial in them by the word `PHYSICAL-DEVICE`. Screenshots, UI dumps and state files are left out on purpose:
from the split-screen step on, the screenshots show another app that was open on the phone next to the test
app. The evidence links in the two reports are therefore dead. The screenshots were looked at before leaving
them out.

What the reports say, and how it compares with the screenshots:

- **11 of 22 steps exercised, in both runs.** Not exercised: the six fold and posture steps (the phone
  reports one device state, `DEFAULT`); the two density steps (skipped on the command line); the narrow
  freeform resize; the two rotations in freeform. This count is right for a phone that does not fold.
- **Narrow freeform resize (step 17).** The tool asked for a window 432 px wide and the system made it 577 px
  wide and as tall as asked. The step is "not exercised" because the bounds are not the ones asked for. A
  resize did happen, so this is the tool being strict, and the checks did not run on that size.
- **Rotation in freeform (steps 19, 20).** `wm user-rotation lock 1` did not turn the display while the
  freeform window was in front. The app asks for no fixed orientation, so the step is "not exercised", not
  "blocked by app". Why the display stayed is not known.
- **Freeform itself (step 16)** worked on this phone, unlike on the Pixel 4a: the Activity was resumed and
  visible in a 577x1080 window, and the screenshot shows it.
- **C: 0 fail, 50 pass.** Text and list position are where they were in every screenshot. Agrees.
- **D: 8 fail, all state continuity** (steps 1, 2, 4, 5, 9, 12, 15, 18), pass in step 21 where nothing is
  resized. The screenshots show the empty field and the list back at the top in those steps. Agrees.
- **A gap in D, steps 12 and 15:** after step 9 (rotation to 270) the tool typed the token again and could not
  read it back, for a reason that was not found. Version 0.2.0 as run then did not try again, so in steps 12
  and 15 the text half of the check was `cannot-judge` and the fail rests on the scroll position alone. The
  verdict is still right. The tool now types again on the next step; that change is unit-tested only.
- **Display size.** Every step ran at sw411dp. Google's Tier 3 page tests at 600dp and above, so a `pass` for
  `T-Config_Orientation` in these two reports says nothing about a large screen. The two reports do not say
  this themselves; the tool now adds that line under "Worth a look" (a unit test computes it from these
  reports).
- The runs took 11 and 18 minutes.
- Afterwards, as reported by the owner: display size, density and rotation settings at their starting values,
  test app uninstalled by the tool.

## Runs that are not committed

These were done on 2 December 2026 during a review of version 0.1.0. They left no report here, so take them as
the reviewer's notes, not as data you can check.

- **Package name as target.** `hingeprobe run com.google.android.deskclock` (the preinstalled Clock app) ran
  to the end: 22 steps exercised, 0 fail. In the folded landscape step it reported a "letterbox" with app
  bounds equal to the display (reason `DISPLAY_CUTOUT`); that wrong wording is fixed, and the recorded
  ActivityRecord is now a test fixture (`tests/fixtures/device/activity_clock_folded_landscape_cutout.txt`).
- **Ctrl-C and `kill`.** SIGINT while folded and rotated (step 4), SIGTERM with a density override and a compat
  override active (step 14), and two SIGINTs 0.4 s apart during a freeform resize after split-screen (step 18,
  with the 0.2.0 restore code). After each one: density override gone, fold state OPENED, rotation mode free at
  0, `accelerometer_rotation`, `user_rotation`, `enable_freeform_support` and `stay_on_while_plugged_in` at
  their old values, no compat override left for the package, split-screen not active, launcher in front. Exit
  code 2, no report written.
- **`--skip`.** `--skip rotate --skip density --skip tabletop` on subject C: the eight rotate steps, both
  density steps and the half-open step were skipped, the fold steps whose id contains "rotated" were not, and
  "Fully open again" was correctly "not exercised" because the device was already open.
- **`hingeprobe render`** printed the same text as the `report.md` of that run. **`hingeprobe manifest`** was
  run on the five third-party APKs with aapt2, and on one with the built-in reader.
- **`--no-grant --keep-installed`** on Obtainium with every transition skipped: the install command had no
  `-g`, the launch step and the report said that `GrantPermissionsActivity` of the permission controller had
  focus instead of the app, and the app was still installed afterwards.
- **Pixel 4a, Android 13, `--allow-physical --skip density`**, subjects C and D, version 0.1.0, run by the
  repository owner. State continuity behaved as on the emulator (C passed, D failed on rotation and
  split-screen). Wrong results: a letterbox fail for C in split-screen, a "letterbox" note in every landscape
  step, and a freeform step counted as exercised although the app was not on screen. All three are fixed and
  three ActivityRecords from that run are test fixtures (`activity_api33_*`). The phone was not available
  again, so version 0.2.0 has not been run on Android 13 and these three fixes are verified by unit tests only.

## Notes on individual runs

- **E2 run 1** took 4 hours of wall-clock time (`duration_seconds` 14633) because the host Mac went to sleep
  several times while it ran. Its check results are the same as run 2 (253 s). Treat its timing as meaningless.
- **S (strict) run 2** has no `stdout.txt`: a mistake in the batch script overwrote it after the run. The
  reports are intact.
- **C run 2**: in the fold-while-rotated step the display kept rotation 270 instead of resetting to 0 as in
  run 1 (see METHOD.md, "Rotation across a fold"). All check results are the same; the device states of steps
  10 to 12 are not.
- Runs of A to S were made in this order: run 1 of A, B, B (compat), C, D, E, E2, F, S, S (strict), then run 2 of the
  same, then E and E2 run 1 again after the screenshot bar threshold was raised from 6% to 12% (the first E
  run 1 had been made with 6%). Every committed run uses the committed code.
- B (compat), step 1: the screenshot shows Android's "See and do more" dialog over the pillarboxed app.

## Things these runs do not show

- The subjects were written by the tool's author to trigger specific findings. They show that each check can
  fire and that a clean app stays clean. They are not a measure of how often real apps fail.
- F did not draw. The cause was found later with the app's Dart VM service: the isolate's root library is
  the Flutter tool's `flutter_test_listener/listener.dart` and the extension `ext.flutter.integrationTest` is
  registered, so this debug APK is an integration-test build. It waits for a test host and never calls
  `runApp`. It says nothing about the emulator or about the headroom app itself.
- "Same in both runs" compares the status of every check on every step. It does not compare timings, pids or
  screenshots.
- Two runs is a small sample for flakiness. A result that is the same twice can still be flaky at a lower rate.
- One emulator image, one device profile, one host.
