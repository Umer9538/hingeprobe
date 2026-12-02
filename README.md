# hingeprobe

hingeprobe installs your Android app on a foldable emulator, then folds, unfolds, rotates and resizes the
device with `adb` and writes down what the app did. It needs no test code inside the app and nothing in it
depends on the framework, so the same command takes a Flutter, React Native or native APK.

It gives you **evidence, not a verdict**. Google has not published how it will judge its foldable rule, so
no tool can tell you "you will pass".

- Python 3.9+, standard library only. Needs the Android SDK (`adb`, an emulator).
- Output: `report.json` (schema in [`schema/`](schema/report.schema.json)), `report.md`, and a folder of
  evidence per step (screenshot, UI tree, `dumpsys` extracts, logcat).
- Exit code 1 when any check fails, so it can gate CI.

Status: version 0.2.0, 2 December 2026. All emulator runs are from **one** setup (Android Emulator 36.5.10,
Android 17 image, `pixel_9_pro_fold` profile, Apple-silicon Mac). On physical devices there are two runs of two
test apps each, both on slab phones, where the fold steps cannot run:

- Version 0.2.0 on a Pixel 8 (Android 17). Reports are in
  [`examples/P_pixel8_android17`](examples/P_pixel8_android17); no wrong verdict was found in them.
- Version 0.1.0 on a Pixel 4a (Android 13). That run gave three wrong results (a letterbox fail for a correct
  split-screen half, a cutout inset called a letterbox, a freeform window counted although it was never
  shown). They are fixed, but the fixes are checked by unit tests only: the phone was not available again, so
  0.2.0 has not run on Android 13.

See
[What this cannot tell you](#what-this-cannot-tell-you).

## Why

> "Starting April 2027, apps on Google Play will need to meet at least Tier 3 of the Android adaptive app
> quality guidelines for foldables. Apps that do not meet this quality bar will no longer be able to publish
> or update on Google Play, and may have reduced visibility on the store."
>
> [Android Developers Blog, 18 November 2026](https://developer.android.com/blog/posts/google-play-adaptive-quality-standards)

The [Tier 3 checklist](https://developer.android.com/docs/quality-guidelines/adaptive-app-quality/tier-3) lists
tests by ID, for example `T-Config_Orientation` (no letterboxing in any orientation or fold state) and
`T-Config_State` (typed text and scroll position survive rotation and folding). The blog post does not say how
Google will check these: no lint rule, pre-launch report or Play Console check is named. hingeprobe runs the
steps of those tests that can be driven from `adb` and reports what it saw, keyed to the same IDs.

## 60-second quickstart

You need a running foldable emulator (any AVD made from a foldable device profile, for example Pixel 9 Pro
Fold) and an APK.

```bash
git clone https://github.com/Umer9538/hingeprobe && cd hingeprobe
python3 -m pip install .             # no dependencies; checked with Python 3.9.6 in a venv
adb devices                          # note the emulator serial
hingeprobe run path/to/app-release.apk --serial emulator-5554 --out hingeprobe-out
open hingeprobe-out/report.md
```

`pipx install .` should work the same way but was not tried. The package is not on PyPI.

A run took 3 to 12 minutes for the apps in `examples/` on an idle host (up to 18 on a loaded one or over wireless adb). You can also pass the package name of an app that is already installed
(`hingeprobe run com.example.app`); the manifest check is then skipped, and the report cannot say whether an
orientation lock comes from the manifest or from code.

What the run leaves behind:

- The APK is installed with `adb install -r -t -g`. `-g` grants the runtime permissions it declares, so that no
  permission dialog covers the app; `--no-grant` turns that off.
- If the app was not on the device before, it is **uninstalled** at the end. `--keep-installed` leaves it. An
  app that was already installed is replaced by your APK and stays.
- Rotation, fold state, density, the compat overrides and four settings are put back at the end, also after
  Ctrl-C, `kill` or a closed terminal, and the tool then checks them and prints a warning if something is
  still different. After a hard kill (`kill -9`) they stay changed; `adb shell wm density reset`,
  `adb shell wm user-rotation free` and `adb emu unfold` undo the visible ones.

hingeprobe **refuses to run on a physical device** unless you pass `--allow-physical`, because of those
changes. `--allow-physical` has been used on two phones (version 0.2.0 on a Pixel 8 with Android 17, version
0.1.0 on a Pixel 4a with Android 13), each time with `--skip density`. After both, display size, density and
the rotation settings were back at their old values, and on the Pixel 8 the tool uninstalled the test app. On a
phone the app is tested next to whatever else is on it: in split-screen and freeform the screenshots of the
Pixel 8 run show another app of the owner beside the test app, which is why those screenshots are not in this
repository. Do not publish the evidence folder of a run on a personal device without looking at it.

Other commands and flags:

```bash
hingeprobe manifest app.apk          # only read the manifest (no device needed)
hingeprobe render report.json        # print the Markdown report again from the JSON
hingeprobe run app.apk --strict      # also fail on a letterbox or lock that only shows on the folded cover screen
hingeprobe run app.apk --compat-disable UNIVERSAL_RESIZABLE_BY_DEFAULT
                                     # see the behaviour from before Android 16 made large screens ignore locks
hingeprobe run app.apk --skip density --skip split      # leave steps out, by kind or by a piece of the step id
hingeprobe run app.apk --keep-installed                 # do not uninstall the app at the end
hingeprobe run app.apk --no-grant    # install without -g (permission dialogs may then cover the app)
hingeprobe run app.apk --keep-raw    # also keep full dumpsys and logcat output
```

Exit codes: `0` no check failed, `1` at least one check failed, `2` the tool could not run (no emulator,
physical device refused, install failed, app did not start).

## What it does

1. Installs the APK and starts the launcher Activity.
2. Types a short token into the first text field it can find and scrolls the first list, if the app shows any
   to the accessibility tree.
3. Runs 22 steps (the launch plus 21 transitions): rotate to landscape and back while unfolded; fold; rotate
   while folded; unfold; half-open (tabletop); the combinations Google names (rotate then fold, unfold while
   rotated, then rotate again; resize then rotate); a display density change and reset; split-screen with the
   app in one half; a freeform window at two sizes; a second app taking focus.
4. After every command it asks the device whether the change really happened (display size, rotation, fold
   state, window bounds). If it did not, the step is marked **not exercised** and nothing is concluded from it.
5. After every step that did happen, it runs the checks below and saves the evidence.

## What each check means

Each check answers `pass`, `fail` or `cannot-judge`. `cannot-judge` means the tool did not have what it needed;
it never guesses. [`METHOD.md`](METHOD.md) has the exact rules and the known wrong answers for each.

| Check | Question | Where the answer comes from |
|---|---|---|
| Process | Is it still the same process, with no crash or ANR? | `pidof`, logcat |
| Activity recreated | Was the Activity destroyed and created again? (Reported, never a fail: Android allows it.) | `dumpsys activity`, event log |
| Letterbox | Does the app fill the display or window it was given? | app bounds against task bounds in `dumpsys`, plus a screenshot scan for uniform bars |
| Orientation lock | Did the display turn while the app stayed put? Is the lock set in code rather than in the manifest? | `requestedOrientation` at runtime, display rotation, app bounds |
| State continuity | Are the typed token and the scroll position still there? | `uiautomator dump` |
| Static cross-check | What does the manifest declare (orientation, resizability, aspect ratio, configChanges)? | `aapt2`, or a built-in binary XML reader |

The orientation check reads the value in force while the app runs. That is how it sees a lock set from code:
in test subject B, Flutter's `SystemChrome.setPreferredOrientations([portraitUp])` leaves the manifest clean
and still shows up as `requestedOrientation=SCREEN_ORIENTATION_PORTRAIT`. Any code path that ends in
`Activity.setRequestedOrientation` should look the same; only the Flutter one was tested.

## Results from real runs

Rows A to S: apps built for this repository (sources in [`testapps/`](testapps/)) and one existing Flutter
app, run with version 0.1.0. Rows T1 to T5: five open-source apps that were not written for this tool, release
APKs downloaded from each project's GitHub releases, run with version 0.2.0 (names, versions, URLs and SHA-256
in [`examples/README.md`](examples/README.md#third-party-apps)). Each configuration was run twice. Committed
under [`examples/`](examples/): both JSON reports, both Markdown reports, and the screenshots and device-state
extracts of run 1. The APKs are not committed. The table is generated from the JSON files by
`python3 scripts/results_table.py`, and a unit test fails if the README and the data disagree.

<!-- results:start -->
| Subject | App | Run 1 | Run 2 | Test IDs failed (run 1) | Steps exercised / blocked / not exercised (run 1) | Same check results in both runs? |
|---|---|---|---|---|---|---|
| [A](examples/A_flutter_default/run1/report.md) | Default `flutter create` counter app (Flutter 3.47.6, release, targetSdk 36) | 0 fail / 85 pass / 20 cannot-judge, exit 0 | 0 fail / 85 pass / 20 cannot-judge, exit 0 | none | 22 / 0 / 0 | yes |
| [B](examples/B_flutter_runtime_portrait_lock/run1/report.md) | A plus `SystemChrome.setPreferredOrientations([portraitUp])` | 0 fail / 78 pass / 19 cannot-judge, exit 0 | 0 fail / 78 pass / 19 cannot-judge, exit 0 | none | 20 / 1 / 1 | yes |
| [B (compat)](examples/B_compat_pre_api36_behaviour/run1/report.md) | Same APK as B, run with `--compat-disable UNIVERSAL_RESIZABLE_BY_DEFAULT` | 6 fail / 72 pass / 19 cannot-judge, exit 1 | 6 fail / 72 pass / 19 cannot-judge, exit 1 | `T-Config_Orientation`, `T-Config_Combinations` | 20 / 1 / 1 | yes |
| [C](examples/C_flutter_state_kept/run1/report.md) | Flutter TextField + ListView, state held in one State object | 0 fail / 105 pass / 0 cannot-judge, exit 0 | 0 fail / 105 pass / 0 cannot-judge, exit 0 | none | 22 / 0 / 0 | yes, but the device ended in a different state in `10-combination-fold-while-rotated`, `11-combination-unfold-while-rotated`, `12-combination-rotate-after-unfolding` |
| [D](examples/D_flutter_state_lost/run1/report.md) | C with the page keyed on `MediaQuery.sizeOf` (state thrown away on every size change) | 15 fail / 88 pass / 2 cannot-judge, exit 1 | 15 fail / 88 pass / 2 cannot-judge, exit 1 | `T-Config_State`, `T-Config_Combinations`, `T-Multi-Window_Functionality`, `X-Density_Change` | 22 / 0 / 0 | yes |
| [E](examples/E_react_native_default/run1/report.md) | Default React Native 0.88.1 app (`@react-native-community/cli init`, release) | 0 fail / 86 pass / 19 cannot-judge, exit 0 | 0 fail / 86 pass / 19 cannot-judge, exit 0 | none | 22 / 0 / 0 | yes |
| [E2](examples/E2_react_native_text_and_list/run1/report.md) | E with `App.tsx` replaced by a `TextInput` + `FlatList` held in React state (`testapps/react_native_variant/App.tsx`) | 2 fail / 101 pass / 2 cannot-judge, exit 1 | 2 fail / 101 pass / 2 cannot-judge, exit 1 | `X-Density_Change` | 22 / 0 / 0 | yes |
| [F](examples/F_headroom_example/run1/report.md) | `headroom` example app of another project of the same author, debug APK built 4 Oct 2026. It turned out to be an integration-test build that waits for the Flutter test host and never starts its UI | 0 fail / 63 pass / 42 cannot-judge, exit 0 | 0 fail / 63 pass / 42 cannot-judge, exit 0 | none | 22 / 0 / 0 | yes |
| [S](examples/S_flutter_manifest_restrictions/run1/report.md) | A with `screenOrientation=portrait`, `resizeableActivity=false`, `maxAspectRatio=1.8` in the manifest | 0 fail / 75 pass / 22 cannot-judge, exit 0 | 0 fail / 75 pass / 22 cannot-judge, exit 0 | none | 20 / 1 / 1 | yes |
| [S (strict)](examples/S_strict/run1/report.md) | Same APK as S, run with `--strict` | 3 fail / 75 pass / 19 cannot-judge, exit 1 | 3 fail / 75 pass / 19 cannot-judge, exit 1 | `T-Config_Orientation`, `T-Config_Combinations` | 20 / 1 / 1 | yes |
| [T1](examples/T1_fossify_notes/run1/report.md) | Fossify Notes 1.7.0 (`org.fossify.notes`), Android Views, targetSdk 36; third-party release APK | 0 fail / 93 pass / 12 cannot-judge, exit 0 | 0 fail / 93 pass / 12 cannot-judge, exit 0 | none | 22 / 0 / 0 | yes |
| [T2](examples/T2_unitto/run1/report.md) | Unitto 76 (`com.sadellie.unitto`), Jetpack Compose, targetSdk 36; third-party release APK | 0 fail / 70 pass / 35 cannot-judge, exit 0 | 0 fail / 70 pass / 35 cannot-judge, exit 0 | none | 22 / 0 / 0 | yes |
| [T3](examples/T3_obtainium/run1/report.md) | Obtainium 1.7.5 (`dev.imranr.obtainium`), Flutter, targetSdk 36; third-party release APK | 0 fail / 85 pass / 20 cannot-judge, exit 0 | 0 fail / 85 pass / 20 cannot-judge, exit 0 | none | 22 / 0 / 0 | yes |
| [T4](examples/T4_localsend/run1/report.md) | LocalSend 1.19.0 (`org.localsend.localsend_app`), Flutter, targetSdk 37; third-party release APK | 0 fail / 85 pass / 20 cannot-judge, exit 0 | 0 fail / 85 pass / 20 cannot-judge, exit 0 | none | 22 / 0 / 0 | yes |
| [T5](examples/T5_markor/run1/report.md) | Markor 2026.10.0 (`net.gsantner.markor`), Android Views, targetSdk 35; third-party release APK | 0 fail / 74 pass / 31 cannot-judge, exit 0 | 0 fail / 74 pass / 31 cannot-judge, exit 0 | none | 22 / 0 / 0 | yes |
<!-- results:end -->

What the runs show. Each line is a claim that `scripts/check_expectations.py` re-checks against the committed
JSON for both runs ("holds" or "DOES NOT HOLD" is its output, not hand-written):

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

Read these with the caveats in [`examples/README.md`](examples/README.md): subjects A to S were written to
trigger these findings, and two runs is a small sample.

About the third-party rows. They say what was observed for one version of each app on this one emulator image.
They are not statements about whether an app meets Google's rule.

- No check failed on any of the five. The run 1 screenshots of all five were looked at by hand, step by step;
  no step was found where a check answered `pass` or `fail` against what the picture shows.
- Fossify Notes changed one rule. Its white page with one line of text counts as "(almost) one flat colour"
  in the screenshot scan, and the letterbox check first answered `cannot-judge` in four steps where the app
  fills the display and is drawn correctly. Now a nearly blank picture is only held against an app when the UI
  tree shows no labelled element of it. Fossify Notes and subject D were run again with that rule; the four
  steps (and two of D) are `pass`, nothing else changed.
- Only one of the five (Fossify Notes, whose first screen is a text field) gave the state check something to
  look at. For the other four it answered `cannot-judge` on every step: a calculator field whose text is not
  readable through accessibility, a welcome dialog, a screen with no input whose animation keeps `uiautomator`
  from taking a dump, an introduction pager. So for
  third-party apps the typed-text check has been seen to pass on one app and has never been seen to fail; the scroll
  check has not been exercised at all. The fail path is shown only by subjects D and E2, which were built to
  fail.
- For Unitto the screenshots show the typed digits still there after every step while the tool says
  `cannot-judge`. That is the tool not seeing something, not a wrong verdict.
- Markor is the one app where the first version would have been wrong: the system flags its bounds as
  letterboxed with reason `DISPLAY_CUTOUT` on every fullscreen step, although the bounds are the whole
  display. Version 0.1.0 counted that flag as a letterbox (seen in the phone run and with the preinstalled
  Clock app; for Markor it is read from the code, 0.1.0 was not run on it). Version 0.2.0 reports the bounds
  as filling and lists the cutout strip under "Worth a look".
- These runs changed the tool: the first try of Obtainium had Android's notification-permission dialog on top
  of the app for the whole run (hence `adb install -g`), and LocalSend's endless animation made every
  `uiautomator dump` time out (the tool now gives up sooner and says why).
- F did not draw because of how that APK was built, not because of the emulator: it is an integration-test
  build whose Dart entry point is the Flutter tool's test listener, and it waits for a test host that is not
  there. It stays in the examples as a recorded case of "the app never drew".

Two things these runs turned up that are worth knowing on their own, both on this one emulator image only:

- **A Flutter portrait lock set in code did not letterbox on the unfolded display.** The app targets API 36 and
  Android 17 ignores its orientation request on the large inner display, so it rotates and fills the screen.
  The lock still applies on the folded cover display. With the compat change switched off (older behaviour),
  the same APK is pillarboxed to 1557x2076 inside 2152x2076.
- **The default React Native 0.88.1 app is recreated when display density changes, and loses its JS state.**
  Its manifest does not list `density` in `configChanges`. Rotate, fold, unfold, split-screen and freeform
  resize did not recreate it and kept the typed text and scroll position. Folding did not change density here
  because both displays of this AVD are 390 dpi; we did not check whether real foldables report different
  densities on their two displays. Changing "Display size" in system settings is a density change on any device.

## What this cannot tell you

- **Whether Google Play will accept your app.** The enforcement method is unpublished. This tool runs the
  published test steps it can automate and shows you the outcome.
- **Anything about camera preview, media projection, external keyboard, mouse, trackpad or stylus**
  (`T-Camera_Preview`, `T-Media_Projection`, `T-Keyboard_Input`, `T-Mouse_Trackpad_Basic`, `T-Stylus_*`).
- **Whether the app keeps updating when it is not focused**, or releases the camera and microphone
  (`T-Multi-Window_Focus`, `T-Multi-Window_Resources`). The lifecycle state is recorded, nothing more.
- **Layout quality.** Overflow, clipped text and stretched phone layouts are not detected. The screenshots are
  saved so a person can look.
- **Screens other than the first one.** The tool does not navigate.
- **State other than typed text and scroll position**: media playback position, selection, navigation stack.
- **Apps that expose nothing to accessibility, or never stop animating.** If `uiautomator` sees no text field
  and no list, or cannot take a dump because the screen never goes idle, state continuity is `cannot-judge`.
  That was the outcome for four of the five third-party apps tried.
- **Anything behind a dialog.** An app's own first-run dialog, or a system overlay such as Android's "Viewing
  full screen" hint, stays where it is; the tool does not dismiss anything. A permission dialog is avoided by
  installing with `-g`, and a foreign Activity on top after launch is reported, but an overlay that is not an
  Activity is not detected.
- **Real foldables.** An emulator has no real hinge, no Samsung or other OEM window policies, and this image
  has the same density on both displays. Both phone runs were on slab phones, where the six fold and posture
  steps are "not exercised" and every display is under 600dp, below where Tier 3 is tested.
- **Other Android versions.** The committed runs are all on Android 17 (API 37), emulator and Pixel 8. On Android 16 and later the
  system ignores orientation locks on large displays for apps that target API 36 or higher, so a lock that
  letterboxes on Android 15 can look fine here. `--compat-disable UNIVERSAL_RESIZABLE_BY_DEFAULT` approximates
  the older behaviour on a new image; an older foldable image would be the real test and was not tried. The
  Android 13 phone run found two places where `dumpsys` prints something else than on Android 17 (fixed); there
  may be more.
- **Split-screen with a second app, and desktop windowing.** No working `adb` command was found for either on
  the tested image. Split-screen is entered with one app only.
- **Paths in the tool that were never run on a device:** the `cmd device_state` fallback for folding; an ANR;
  an app in size-compatibility mode; a failed restore (the warning that something is still changed is only
  unit-tested); SIGHUP; the second try after a retyped token could not be read back, and the report line that
  says every step ran below 600dp (both were added after the Pixel 8 run showed the need, and are unit-tested
  against its reports). A device without fold states has now been run (the two phones); an emulator without
  them has not.
- **Paths that were run, but left no report in this repository** (see
  [`examples/README.md`](examples/README.md), "Runs that are not committed"): a package name as target (the
  preinstalled Clock app, complete run); Ctrl-C and `kill` in the middle of a run; `--skip`; `--no-grant` and
  `--keep-installed`; version 0.1.0 with `--allow-physical` on a Pixel 4a (Android 13).
- **Linux, Windows, x86 emulators, physical foldables, CI runners.** Not run. The GitHub Actions file in
  `examples/` is an untested starting point.

A report with zero fails means "none of these specific checks failed on this emulator". It does not mean the
app is adaptive.

## Use in CI

[`examples/github-action.yml`](examples/github-action.yml) starts an emulator with a foldable profile, runs
`hingeprobe run`, fails the job on exit code 1 and uploads the report. It has **not** been run on GitHub-hosted
runners by the author.

## Prior art and how this differs

Checked on 2 December 2026. Corrections are welcome.

- [readytoship](https://github.com/msr2604/readytoship) reads a built `.aab`, `.apk` or `.ipa` and flags
  manifest-level problems, including orientation and resizability locks, with CI exit codes and SARIF. It is
  the right tool for a static gate. By its own description it never runs the app. hingeprobe is the opposite
  half: it runs the app and does not try to be a static linter.
- [app-store-compliance](https://github.com/mjmirza/app-store-compliance) is a widely used playbook and agent
  skill of store rejection patterns. Its Tier 3 rule cites the same test IDs and states that it is a manual
  check.
- [Patrol](https://github.com/leancodepl/patrol) added `setFoldPosture` for Flutter integration tests
  ([PR #3336](https://github.com/leancodepl/patrol/pull/3336)). You write the tests and assertions yourself,
  inside the app project. That gives far better control than a black-box tool when you can afford it.
- [Maestro](https://github.com/mobile-dev-inc/maestro) has `setOrientation`; fold support is being discussed
  in [issue #3617](https://github.com/mobile-dev-inc/maestro/issues/3617) and
  [PR #3621](https://github.com/mobile-dev-inc/maestro/pull/3621).
- [pee-diary's `e2e/fold/run.sh`](https://github.com/rodrigobarona/pee-diary/blob/main/e2e/fold/run.sh) is a
  script for one app that already combines `wm size`, `adb emu fold/unfold/rotate` and freeform resize with
  Maestro flows. hingeprobe uses the same kind of commands; the recipe is not new.
- Google's own tools: the [emulator fold, posture and rotate commands](https://android-developers.googleblog.com/2026/08/emulator-adaptive.html)
  that this tool calls; the Espresso Device API and Compose test helpers, which work inside a Gradle project's
  own tests; the Jetpack Compose adaptive skill, which helps migrate Compose apps; and the Play Console
  pre-launch report, which does not mention foldables or Tier 3.

What hingeprobe adds to these: one command that takes an arbitrary APK, drives the transitions, verifies from
the device that each one happened, applies fixed checks, and reports per Google test ID with the evidence
attached and an explicit list of what it could not judge. We found no maintained tool that does this for an
arbitrary Flutter or React Native APK. We may have missed one; the search behind this list is two days old and
this area is moving quickly. Nothing here is hard to copy.

## Tests

```bash
python3 -m unittest
```

The unit tests need no device. They run every parser and check against output recorded from the real emulator
runs ([`tests/fixtures/`](tests/fixtures/README.md)), validate the example reports against the JSON schema, and
check that the README table matches the committed data.

## Licence

MIT. Copyright (c) 2026 Muhammad Umer.
