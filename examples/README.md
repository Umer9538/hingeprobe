# Example runs

Real runs of hingeprobe 0.1.0 on 2 December 2026. Nothing here is edited by hand. `scripts/collect_examples.py`
copied the files in and made two mechanical changes: screenshots are halved, and the directory part of the APK
path in the logged `adb install` command is cut off (the tool itself now logs only the file name).

Setup for every run: Android Emulator 36.5.10, AVD from the `pixel_9_pro_fold` profile with image
`android-37.0/google_apis_playstore_ps16k/arm64-v8a` (Android 17, API 37), `-no-window -gpu swiftshader_indirect`,
3 GB guest RAM, on a MacBook Pro M1 (macOS 27.3, 16 GB). Inner display 2076x2152, cover display 1080x2424, both
390 dpi.

Each folder is one test subject (sources and build commands in [`../testapps/`](../testapps/README.md)):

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
<!-- expectations:end -->

## Notes on individual runs

- **E2 run 1** took 4 hours of wall-clock time (`duration_seconds` 14633) because the host Mac went to sleep
  several times while it ran. Its check results are the same as run 2 (253 s). Treat its timing as meaningless.
- **S (strict) run 2** has no `stdout.txt`: a mistake in the batch script overwrote it after the run. The
  reports are intact.
- **C run 2**: in the fold-while-rotated step the display kept rotation 270 instead of resetting to 0 as in
  run 1 (see METHOD.md, "Rotation across a fold"). All check results are the same; the device states of steps
  10 to 12 are not.
- Runs were made in this order: run 1 of A, B, B (compat), C, D, E, E2, F, S, S (strict), then run 2 of the
  same, then E and E2 run 1 again after the screenshot bar threshold was raised from 6% to 12% (the first E
  run 1 had been made with 6%). Every committed run uses the committed code.
- B (compat), step 1: the screenshot shows Android's "See and do more" dialog over the pillarboxed app.

## Things these runs do not show

- The subjects were written by the tool's author to trigger specific findings. They show that each check can
  fire and that a clean app stays clean. They are not a measure of how often real apps fail.
- F is the only app not written for this tool, and it did not draw on this emulator, so there is no result for
  a real third-party app that works. That is a gap.
- "Same in both runs" compares the status of every check on every step. It does not compare timings, pids or
  screenshots.
- Two runs is a small sample for flakiness. A result that is the same twice can still be flaky at a lower rate.
- One emulator image, one device profile, one host.
