# hingeprobe report: `dev.hingeprobe.subject_app`

> **Evidence, not a verdict.** Google has not published how it will judge Tier 3. This report is evidence from running Google's published test steps on an emulator. It is not a verdict and cannot tell you whether Google Play will accept the app.

**Result:** 6 fail, 72 pass, 19 cannot-judge across 22 steps (20 exercised, 1 blocked by the app, 1 not exercised). Exit code 1.

## Results by Google Tier 3 test ID

| Test ID | Result | Per check (pass / fail / cannot-judge) | Steps not exercised |
|---|---|---|---|
| `T-Config_Orientation`<br>Fills the display or window in every orientation and fold state (no letterbox) | **FAIL** | letterbox: **FAIL** (4 / 1 / 0)<br>orientation lock: **FAIL** (4 / 1 / 1) | 1 |
| `T-Config_State`<br>Keeps state (typed text, scroll position) and the process across rotate / fold / unfold | cannot-judge | state continuity: cannot-judge (0 / 0 / 6)<br>process: pass (7 / 0 / 0) | 1 |
| `T-Config_Combinations`<br>Same checks across combinations (rotate then fold, resize then rotate) | **FAIL** | letterbox: **FAIL** (4 / 2 / 0)<br>orientation lock: **FAIL** (4 / 2 / 0)<br>state continuity: cannot-judge (0 / 0 / 6)<br>process: pass (6 / 0 / 0) | 0 |
| `T-Multi-Window_Functionality`<br>Works in split-screen and freeform windows at several sizes | cannot-judge | letterbox: pass (7 / 0 / 0)<br>orientation lock: pass (7 / 0 / 0)<br>state continuity: cannot-judge (0 / 0 / 6)<br>process: pass (6 / 0 / 0) | 0 |
| `X-Density_Change`<br>hingeprobe extra, not a Google test ID: display density change | cannot-judge | letterbox: pass (2 / 0 / 0)<br>orientation lock: pass (2 / 0 / 0)<br>state continuity: cannot-judge (0 / 0 / 2)<br>process: pass (2 / 0 / 0) | 0 |

A test ID is `pass` only when every check listed for it passed on at least one step and none failed. `cannot-judge` means at least one of its checks had nothing to look at.

### Failures

- step `01-rotate-to-landscape-unfolded`, letterbox: pillarboxed (bars left/right): app bounds 1557x2076 inside 2152x2076 (system reason: FIXED_ORIENTATION)
- step `01-rotate-to-landscape-unfolded`, orientation lock: display is 2152x2076 but the app stays 1557x2076 and requests SCREEN_ORIENTATION_PORTRAIT set at runtime, not in the manifest
- step `09-combination-rotate-then-fold`, letterbox: pillarboxed (bars left/right): app bounds 1557x2076 inside 2152x2076 (system reason: FIXED_ORIENTATION)
- step `09-combination-rotate-then-fold`, orientation lock: display is 2152x2076 but the app stays 1557x2076 and requests SCREEN_ORIENTATION_PORTRAIT set at runtime, not in the manifest
- step `12-combination-rotate-after-unfolding`, letterbox: pillarboxed (bars left/right): app bounds 1557x2076 inside 2152x2076 (system reason: FIXED_ORIENTATION)
- step `12-combination-rotate-after-unfolding`, orientation lock: display is 2152x2076 but the app stays 1557x2076 and requests SCREEN_ORIENTATION_PORTRAIT set at runtime, not in the manifest

### Worth a look (not counted as failures)

- ran with app-compat change UNIVERSAL_RESIZABLE_BY_DEFAULT disabled for this app; results describe that configuration
- step 04-rotate-to-landscape-folded: the display did not rotate; the app requests SCREEN_ORIENTATION_PORTRAIT
- orientation: app requests SCREEN_ORIENTATION_PORTRAIT set at runtime, not in the manifest; no visible effect in this state, the app fills its area (steps 0, 2, 3, 6, 7, 8, 10, 11, 13, 14, 15, 16, 17, 18, 19, 20, 21)
- the device slept or locked in steps 3, 10 and was woken before observing, so the app also went through stop/start there
- static: runtime orientation request SCREEN_ORIENTATION_PORTRAIT is not in the manifest (set in code); a manifest-only check would not see it

## CANNOT JUDGE

This tool did **not** check the following. A clean report says nothing about them.

- **Camera preview orientation and proportions** (`T-Camera_Preview`): needs a real camera feed and a person (or a vision model) looking at the picture.
- **Media projection / screen sharing** (`T-Media_Projection`): not driven by this tool.
- **External keyboard, mouse and trackpad** (`T-Keyboard_Input`, `T-Mouse_Trackpad_Basic`): adb key events do not behave like attached input hardware.
- **Stylus input** (`T-Stylus_Basic`, `T-Stylus_Text_Input`): no stylus events are sent.
- **Whether the app keeps updating when not focused, and releases / regains camera and microphone** (`T-Multi-Window_Focus`, `T-Multi-Window_Resources`): the tool records the lifecycle state while another app has focus, but cannot see app content updating.
- **Real hinge hardware and manufacturer behaviour**: an emulator has no hinge sensor noise, no Samsung / OEM window policies, one density per image.
- **Media playback position and soft-keyboard state** (`T-Config_State`): only typed text and list scroll position are checked.
- **Layout overflow, clipped or overlapping content** (`T-Config_Orientation`): needs visual review; the screenshots are saved for that.
- **Screens other than the launch screen**: the tool does not navigate; it tests the screen the app opens on.

Observation for `T-Multi-Window_Focus` (not a judgement): with `com.android.settings/.Settings` focused in a second freeform window, this app's Activity state was `RESUMED`, visible=True.

## Static cross-check (manifest)

pass: manifest declares no orientation, resizability or aspect-ratio restriction
- MainActivity handles all of orientation, screenSize, smallestScreenSize, screenLayout, density itself (no recreation on fold/rotate/resize)
- runtime orientation request SCREEN_ORIENTATION_PORTRAIT is not in the manifest (set in code); a manifest-only check would not see it
- targetSdkVersion 36, read with aapt2

## Steps

| # | Step | Tests | Transition | Device after | App bounds | Process | Recreated | Letterbox | Orientation lock | State continuity |
|---|---|---|---|---|---|---|---|---|---|---|
| 0 | Launch (baseline) | Config_Orientation | verified | OPENED, 2076x2152, rot 0 | 2076x2152 fullscreen | - | - | pass | pass | - |
| 1 | Rotate to landscape (unfolded) | Config_Orientation, Config_State | verified | OPENED, 2152x2076, rot 1 | 1557x2076 fullscreen | pass | no | **FAIL** | **FAIL** | cannot-judge |
| 2 | Rotate back to portrait (unfolded) | Config_Orientation, Config_State | verified | OPENED, 2076x2152, rot 0 | 2076x2152 fullscreen | pass | no | pass | pass | cannot-judge |
| 3 | Fold | Config_Orientation, Config_State | verified | CLOSED, 1080x2424, rot 0 | 1080x2424 fullscreen | pass | no | pass | pass | cannot-judge |
| 4 | Rotate to landscape (folded) | Config_Orientation, Config_State | **blocked by app** | CLOSED, 1080x2424, rot 0 | 1080x2424 fullscreen | pass | - | - | cannot-judge | - |
| 5 | Rotate back to portrait (folded) | Config_Orientation, Config_State | not exercised | CLOSED, 1080x2424, rot 0 | 1080x2424 fullscreen | - | - | - | - | - |
| 6 | Unfold | Config_Orientation, Config_State | verified | OPENED, 2076x2152, rot 0 | 2076x2152 fullscreen | pass | no | pass | pass | cannot-judge |
| 7 | Half-open (tabletop posture) | Config_State | verified | HALF_OPENED, 2076x2152, rot 0 | 2076x2152 fullscreen | pass | no | pass | pass | cannot-judge |
| 8 | Fully open again | Config_State | verified | OPENED, 2076x2152, rot 0 | 2076x2152 fullscreen | pass | no | pass | pass | cannot-judge |
| 9 | Combination: rotate, then fold | Config_Combinations | verified | OPENED, 2152x2076, rot 3 | 1557x2076 fullscreen | pass | no | **FAIL** | **FAIL** | cannot-judge |
| 10 | Combination: fold while rotated | Config_Combinations | verified | CLOSED, 1080x2424, rot 0 | 1080x2424 fullscreen | pass | no | pass | pass | cannot-judge |
| 11 | Combination: unfold while rotated | Config_Combinations | verified | OPENED, 2076x2152, rot 0 | 2076x2152 fullscreen | pass | no | pass | pass | cannot-judge |
| 12 | Combination: rotate after unfolding | Config_Combinations | verified | OPENED, 2152x2076, rot 1 | 1557x2076 fullscreen | pass | no | **FAIL** | **FAIL** | cannot-judge |
| 13 | Extra: display density change | X-Density_Change | verified | OPENED, 2076x2152, rot 0 | 2076x2152 fullscreen | pass | no | pass | pass | cannot-judge |
| 14 | Extra: display density reset | X-Density_Change | verified | OPENED, 2076x2152, rot 0 | 2076x2152 fullscreen | pass | no | pass | pass | cannot-judge |
| 15 | Enter split-screen (app gets one half) | Multi-Window_Functionality | verified | OPENED, 2076x2152, rot 0 | 1028x2152 multi-window | pass | no | pass | pass | cannot-judge |
| 16 | Relaunch in a freeform window | Multi-Window_Functionality | verified | OPENED, 2076x2152, rot 0 | 1004x1784 freeform | - | - | pass | pass | - |
| 17 | Freeform: resize to a narrow window | Multi-Window_Functionality | verified | OPENED, 2076x2152, rot 0 | 831x1506 freeform | pass | no | pass | pass | cannot-judge |
| 18 | Freeform: resize to a wide window | Multi-Window_Functionality | verified | OPENED, 2076x2152, rot 0 | 1869x968 freeform | pass | no | pass | pass | cannot-judge |
| 19 | Combination: resize, then rotate | Multi-Window_Functionality, Config_Combinations | verified | OPENED, 2152x2076, rot 1 | 1869x968 freeform | pass | no | pass | pass | cannot-judge |
| 20 | Combination: rotate back (freeform) | Multi-Window_Functionality, Config_Combinations | verified | OPENED, 2076x2152, rot 0 | 1869x968 freeform | pass | no | pass | pass | cannot-judge |
| 21 | Freeform: second app takes focus | Multi-Window_Functionality, Multi-Window_Focus | verified | OPENED, 2076x2152, rot 0 | 1869x968 freeform | pass | no | pass | pass | cannot-judge |

## Device and tools

- hingeprobe 0.1.0, Python 3.14.7, Darwin 27.3.0 arm64
- adb 37.0.0-14910828, emulator 36.5.10.0, aapt2 from build-tools 37.0.0
- device `emulator-5554`: sdk_gphone16k_arm64, Android 17 (API 37), google/sdk_gphone16k_arm64/emu64a16k:17/CP21.260330.005/15181570:user/dev-keys
- AVD `adaptcheck_fold`, device profile `pixel_9_pro_fold`, image `system-images/android-37.0/google_apis_playstore_ps16k/arm64-v8a`
- device states: 0=CLOSED, 1=HALF_OPENED, 2=OPENED, 3=REAR_DISPLAY_MODE
- APK `subject_b.apk`, 15487486 bytes, sha256 `ae877e27c32c25c5e58a13b11d0b7225ddb9663c12e790044b6835798b8d5224`
- activity `dev.hingeprobe.subject_app/.MainActivity`, version 1.0.0
- run started 2026-12-02T01:32:41Z, took 204.8 s

## Step details

### 0. Launch (baseline)

- tests: `T-Config_Orientation`
- expected transition: app is running in the foreground
- command: `adb -s emulator-5554 shell am force-stop dev.hingeprobe.subject_app`
- command: `adb -s emulator-5554 shell am start -W -n dev.hingeprobe.subject_app/.MainActivity --windowingMode 1`
- transition: **exercised**
- device check: activity state is RESUMED, pid 14213
- seeding: text not possible (no editable text field is exposed through accessibility (uiautomator saw 13 nodes)); scroll not possible (no scrollable container with readable items is exposed through accessibility)
- letterbox: pass, app bounds 2076x2152 fill the display
- orientation lock: pass, app requests SCREEN_ORIENTATION_PORTRAIT set at runtime, not in the manifest; no visible effect in this state, the app fills its area
- evidence: [screenshot](steps/00-launch/after_screenshot.png), [state](steps/00-launch/after_state.txt), [ui](steps/00-launch/after_ui.xml)

### 1. Rotate to landscape (unfolded)

- tests: `T-Config_Orientation`, `T-Config_State`
- expected transition: display rotation 90
- command: `adb -s emulator-5554 shell wm user-rotation lock 1`
- transition: **exercised**
- device check: display rotation 0 -> 1, wanted 1
- process: pass, same process (pid 14213), no crash or ANR logged
- activity recreated: pass, Activity was not recreated (same ActivityRecord, no create/relaunch events)
- letterbox: **FAIL**, pillarboxed (bars left/right): app bounds 1557x2076 inside 2152x2076 (system reason: FIXED_ORIENTATION)
- orientation lock: **FAIL**, display is 2152x2076 but the app stays 1557x2076 and requests SCREEN_ORIENTATION_PORTRAIT set at runtime, not in the manifest
- state continuity: cannot-judge, no accessible text field or list to seed, so state cannot be checked
  - typed text: cannot-judge (no editable text field is exposed through accessibility (uiautomator saw 13 nodes)); scroll: cannot-judge (no scrollable container with readable items is exposed through accessibility)
- evidence: [logcat](steps/01-rotate-to-landscape-unfolded/logcat_filtered.txt), [screenshot](steps/01-rotate-to-landscape-unfolded/after_screenshot.png), [state](steps/01-rotate-to-landscape-unfolded/after_state.txt), [ui](steps/01-rotate-to-landscape-unfolded/after_ui.xml)

### 2. Rotate back to portrait (unfolded)

- tests: `T-Config_Orientation`, `T-Config_State`
- expected transition: display rotation 0
- command: `adb -s emulator-5554 shell wm user-rotation lock 0`
- transition: **exercised**
- device check: display rotation 1 -> 0, wanted 0
- process: pass, same process (pid 14213), no crash or ANR logged
- activity recreated: pass, Activity was not recreated (same ActivityRecord, no create/relaunch events)
- letterbox: pass, app bounds 2076x2152 fill the display
- orientation lock: pass, app requests SCREEN_ORIENTATION_PORTRAIT set at runtime, not in the manifest; no visible effect in this state, the app fills its area
- state continuity: cannot-judge, no accessible text field or list to seed, so state cannot be checked
  - typed text: cannot-judge (no editable text field is exposed through accessibility (uiautomator saw 13 nodes)); scroll: cannot-judge (no scrollable container with readable items is exposed through accessibility)
- evidence: [logcat](steps/02-rotate-back-to-portrait-unfolded/logcat_filtered.txt), [screenshot](steps/02-rotate-back-to-portrait-unfolded/after_screenshot.png), [state](steps/02-rotate-back-to-portrait-unfolded/after_state.txt), [ui](steps/02-rotate-back-to-portrait-unfolded/after_ui.xml)

### 3. Fold

- tests: `T-Config_Orientation`, `T-Config_State`
- expected transition: device state CLOSED, outer display
- command: `adb -s emulator-5554 emu fold`
- transition: **exercised**
- device check: device state is CLOSED, wanted CLOSED; display natural size (2076, 2152) -> (1080, 2424)
- process: pass, same process (pid 14213), no crash or ANR logged
- activity recreated: pass, Activity was not recreated (same ActivityRecord, no create/relaunch events)
- letterbox: pass, app bounds 1080x2424 fill the display
- orientation lock: pass, app requests SCREEN_ORIENTATION_PORTRAIT set at runtime, not in the manifest; no visible effect in this state, the app fills its area
- state continuity: cannot-judge, no accessible text field or list to seed, so state cannot be checked
  - typed text: cannot-judge (no editable text field is exposed through accessibility (uiautomator saw 13 nodes)); scroll: cannot-judge (no scrollable container with readable items is exposed through accessibility)
- note: device was awake with the lock screen showing after the transition; sent KEYCODE_WAKEUP and `wm dismiss-keyguard` before observing the app
- evidence: [logcat](steps/03-fold/logcat_filtered.txt), [screenshot](steps/03-fold/after_screenshot.png), [state](steps/03-fold/after_state.txt), [ui](steps/03-fold/after_ui.xml)

### 4. Rotate to landscape (folded)

- tests: `T-Config_Orientation`, `T-Config_State`
- expected transition: display rotation 90
- command: `adb -s emulator-5554 shell wm user-rotation lock 1`
- transition: **blocked-by-app** (the display did not rotate; the app requests SCREEN_ORIENTATION_PORTRAIT)
- device check: display rotation 0 -> 0, wanted 1
- process: pass, same process (pid 14213), no crash or ANR logged
- orientation lock: cannot-judge, display did not rotate while the app requests SCREEN_ORIENTATION_PORTRAIT set at runtime, not in the manifest; this display is sw443dp, below the 600dp where Tier 3 is tested and where Android still honours these restrictions, so it is reported but not counted as a fail (use --strict to count it)
- evidence: [logcat](steps/04-rotate-to-landscape-folded/logcat_filtered.txt), [screenshot](steps/04-rotate-to-landscape-folded/after_screenshot.png), [state](steps/04-rotate-to-landscape-folded/after_state.txt), [ui](steps/04-rotate-to-landscape-folded/after_ui.xml)

### 5. Rotate back to portrait (folded)

- tests: `T-Config_Orientation`, `T-Config_State`
- expected transition: display rotation 0
- command: `adb -s emulator-5554 shell wm user-rotation lock 0`
- transition: **not-exercised** (transition did not happen: display was already at rotation 0 before the command, so no rotation happened)
- device check: display was already at rotation 0 before the command, so no rotation happened
- evidence: [logcat](steps/05-rotate-back-to-portrait-folded/logcat_filtered.txt), [screenshot](steps/05-rotate-back-to-portrait-folded/after_screenshot.png), [state](steps/05-rotate-back-to-portrait-folded/after_state.txt), [ui](steps/05-rotate-back-to-portrait-folded/after_ui.xml)

### 6. Unfold

- tests: `T-Config_Orientation`, `T-Config_State`
- expected transition: device state OPENED, inner display
- command: `adb -s emulator-5554 emu unfold`
- transition: **exercised**
- device check: device state is OPENED, wanted OPENED; display natural size (1080, 2424) -> (2076, 2152)
- process: pass, same process (pid 14213), no crash or ANR logged
- activity recreated: pass, Activity was not recreated (same ActivityRecord, no create/relaunch events)
- letterbox: pass, app bounds 2076x2152 fill the display
- orientation lock: pass, app requests SCREEN_ORIENTATION_PORTRAIT set at runtime, not in the manifest; no visible effect in this state, the app fills its area
- state continuity: cannot-judge, no accessible text field or list to seed, so state cannot be checked
  - typed text: cannot-judge (no editable text field is exposed through accessibility (uiautomator saw 13 nodes)); scroll: cannot-judge (no scrollable container with readable items is exposed through accessibility)
- evidence: [logcat](steps/06-unfold/logcat_filtered.txt), [screenshot](steps/06-unfold/after_screenshot.png), [state](steps/06-unfold/after_state.txt), [ui](steps/06-unfold/after_ui.xml)

### 7. Half-open (tabletop posture)

- tests: `T-Config_State`
- expected transition: device state HALF_OPENED
- command: `adb -s emulator-5554 emu posture 2`
- transition: **exercised**
- device check: device state is HALF_OPENED, wanted HALF_OPENED; display natural size (2076, 2152) -> (2076, 2152)
- process: pass, same process (pid 14213), no crash or ANR logged
- activity recreated: pass, Activity was not recreated (same ActivityRecord, no create/relaunch events)
- letterbox: pass, app bounds 2076x2152 fill the display
- orientation lock: pass, app requests SCREEN_ORIENTATION_PORTRAIT set at runtime, not in the manifest; no visible effect in this state, the app fills its area
- state continuity: cannot-judge, no accessible text field or list to seed, so state cannot be checked
  - typed text: cannot-judge (no editable text field is exposed through accessibility (uiautomator saw 13 nodes)); scroll: cannot-judge (no scrollable container with readable items is exposed through accessibility)
- evidence: [logcat](steps/07-half-open-tabletop-posture/logcat_filtered.txt), [screenshot](steps/07-half-open-tabletop-posture/after_screenshot.png), [state](steps/07-half-open-tabletop-posture/after_state.txt), [ui](steps/07-half-open-tabletop-posture/after_ui.xml)

### 8. Fully open again

- tests: `T-Config_State`
- expected transition: device state OPENED
- command: `adb -s emulator-5554 emu unfold`
- transition: **exercised**
- device check: device state is OPENED, wanted OPENED; display natural size (2076, 2152) -> (2076, 2152)
- process: pass, same process (pid 14213), no crash or ANR logged
- activity recreated: pass, Activity was not recreated (same ActivityRecord, no create/relaunch events)
- letterbox: pass, app bounds 2076x2152 fill the display
- orientation lock: pass, app requests SCREEN_ORIENTATION_PORTRAIT set at runtime, not in the manifest; no visible effect in this state, the app fills its area
- state continuity: cannot-judge, no accessible text field or list to seed, so state cannot be checked
  - typed text: cannot-judge (no editable text field is exposed through accessibility (uiautomator saw 13 nodes)); scroll: cannot-judge (no scrollable container with readable items is exposed through accessibility)
- evidence: [logcat](steps/08-fully-open-again/logcat_filtered.txt), [screenshot](steps/08-fully-open-again/after_screenshot.png), [state](steps/08-fully-open-again/after_state.txt), [ui](steps/08-fully-open-again/after_ui.xml)

### 9. Combination: rotate, then fold

- tests: `T-Config_Combinations`
- expected transition: display rotation 270
- command: `adb -s emulator-5554 shell wm user-rotation lock 3`
- transition: **exercised**
- device check: display rotation 0 -> 3, wanted 3
- process: pass, same process (pid 14213), no crash or ANR logged
- activity recreated: pass, Activity was not recreated (same ActivityRecord, no create/relaunch events)
- letterbox: **FAIL**, pillarboxed (bars left/right): app bounds 1557x2076 inside 2152x2076 (system reason: FIXED_ORIENTATION)
- orientation lock: **FAIL**, display is 2152x2076 but the app stays 1557x2076 and requests SCREEN_ORIENTATION_PORTRAIT set at runtime, not in the manifest
- state continuity: cannot-judge, no accessible text field or list to seed, so state cannot be checked
  - typed text: cannot-judge (no editable text field is exposed through accessibility (uiautomator saw 13 nodes)); scroll: cannot-judge (no scrollable container with readable items is exposed through accessibility)
- evidence: [logcat](steps/09-combination-rotate-then-fold/logcat_filtered.txt), [screenshot](steps/09-combination-rotate-then-fold/after_screenshot.png), [state](steps/09-combination-rotate-then-fold/after_state.txt), [ui](steps/09-combination-rotate-then-fold/after_ui.xml)

### 10. Combination: fold while rotated

- tests: `T-Config_Combinations`
- expected transition: device state CLOSED
- command: `adb -s emulator-5554 emu fold`
- transition: **exercised**
- device check: device state is CLOSED, wanted CLOSED; display natural size (2076, 2152) -> (1080, 2424)
- process: pass, same process (pid 14213), no crash or ANR logged
- activity recreated: pass, Activity was not recreated (same ActivityRecord, no create/relaunch events)
- letterbox: pass, app bounds 1080x2424 fill the display
- orientation lock: pass, app requests SCREEN_ORIENTATION_PORTRAIT set at runtime, not in the manifest; no visible effect in this state, the app fills its area
- state continuity: cannot-judge, no accessible text field or list to seed, so state cannot be checked
  - typed text: cannot-judge (no editable text field is exposed through accessibility (uiautomator saw 13 nodes)); scroll: cannot-judge (no scrollable container with readable items is exposed through accessibility)
- note: device was awake with the lock screen showing after the transition; sent KEYCODE_WAKEUP and `wm dismiss-keyguard` before observing the app
- evidence: [logcat](steps/10-combination-fold-while-rotated/logcat_filtered.txt), [screenshot](steps/10-combination-fold-while-rotated/after_screenshot.png), [state](steps/10-combination-fold-while-rotated/after_state.txt), [ui](steps/10-combination-fold-while-rotated/after_ui.xml)

### 11. Combination: unfold while rotated

- tests: `T-Config_Combinations`
- expected transition: device state OPENED
- command: `adb -s emulator-5554 emu unfold`
- transition: **exercised**
- device check: device state is OPENED, wanted OPENED; display natural size (1080, 2424) -> (2076, 2152)
- process: pass, same process (pid 14213), no crash or ANR logged
- activity recreated: pass, Activity was not recreated (same ActivityRecord, no create/relaunch events)
- letterbox: pass, app bounds 2076x2152 fill the display
- orientation lock: pass, app requests SCREEN_ORIENTATION_PORTRAIT set at runtime, not in the manifest; no visible effect in this state, the app fills its area
- state continuity: cannot-judge, no accessible text field or list to seed, so state cannot be checked
  - typed text: cannot-judge (no editable text field is exposed through accessibility (uiautomator saw 13 nodes)); scroll: cannot-judge (no scrollable container with readable items is exposed through accessibility)
- evidence: [logcat](steps/11-combination-unfold-while-rotated/logcat_filtered.txt), [screenshot](steps/11-combination-unfold-while-rotated/after_screenshot.png), [state](steps/11-combination-unfold-while-rotated/after_state.txt), [ui](steps/11-combination-unfold-while-rotated/after_ui.xml)

### 12. Combination: rotate after unfolding

- tests: `T-Config_Combinations`
- expected transition: display rotates (to 90 if it is upright, otherwise back to 0)
- command: `adb -s emulator-5554 shell wm user-rotation lock 1`
- transition: **exercised**
- device check: display rotation 0 -> 1, wanted 1
- process: pass, same process (pid 14213), no crash or ANR logged
- activity recreated: pass, Activity was not recreated (same ActivityRecord, no create/relaunch events)
- letterbox: **FAIL**, pillarboxed (bars left/right): app bounds 1557x2076 inside 2152x2076 (system reason: FIXED_ORIENTATION)
- orientation lock: **FAIL**, display is 2152x2076 but the app stays 1557x2076 and requests SCREEN_ORIENTATION_PORTRAIT set at runtime, not in the manifest
- state continuity: cannot-judge, no accessible text field or list to seed, so state cannot be checked
  - typed text: cannot-judge (no editable text field is exposed through accessibility (uiautomator saw 13 nodes)); scroll: cannot-judge (no scrollable container with readable items is exposed through accessibility)
- evidence: [logcat](steps/12-combination-rotate-after-unfolding/logcat_filtered.txt), [screenshot](steps/12-combination-rotate-after-unfolding/after_screenshot.png), [state](steps/12-combination-rotate-after-unfolding/after_state.txt), [ui](steps/12-combination-rotate-after-unfolding/after_ui.xml)

### 13. Extra: display density change

- tests: `X-Density_Change`
- expected transition: display density +15%
- command: `adb -s emulator-5554 shell wm density 448`
- transition: **exercised**
- device check: display density is 448, wanted 448
- process: pass, same process (pid 14213), no crash or ANR logged
- activity recreated: pass, Activity was not recreated (same ActivityRecord, no create/relaunch events)
- letterbox: pass, app bounds 2076x2152 fill the display
- orientation lock: pass, app requests SCREEN_ORIENTATION_PORTRAIT set at runtime, not in the manifest; no visible effect in this state, the app fills its area
- state continuity: cannot-judge, no accessible text field or list to seed, so state cannot be checked
  - typed text: cannot-judge (no editable text field is exposed through accessibility (uiautomator saw 13 nodes)); scroll: cannot-judge (no scrollable container with readable items is exposed through accessibility)
- evidence: [logcat](steps/13-extra-display-density-change/logcat_filtered.txt), [screenshot](steps/13-extra-display-density-change/after_screenshot.png), [state](steps/13-extra-display-density-change/after_state.txt), [ui](steps/13-extra-display-density-change/after_ui.xml)

### 14. Extra: display density reset

- tests: `X-Density_Change`
- expected transition: display density back to default
- command: `adb -s emulator-5554 shell wm density reset`
- transition: **exercised**
- device check: display density is 390, wanted 390
- process: pass, same process (pid 14213), no crash or ANR logged
- activity recreated: pass, Activity was not recreated (same ActivityRecord, no create/relaunch events)
- letterbox: pass, app bounds 2076x2152 fill the display
- orientation lock: pass, app requests SCREEN_ORIENTATION_PORTRAIT set at runtime, not in the manifest; no visible effect in this state, the app fills its area
- state continuity: cannot-judge, no accessible text field or list to seed, so state cannot be checked
  - typed text: cannot-judge (no editable text field is exposed through accessibility (uiautomator saw 13 nodes)); scroll: cannot-judge (no scrollable container with readable items is exposed through accessibility)
- evidence: [logcat](steps/14-extra-display-density-reset/logcat_filtered.txt), [screenshot](steps/14-extra-display-density-reset/after_screenshot.png), [state](steps/14-extra-display-density-reset/after_state.txt), [ui](steps/14-extra-display-density-reset/after_ui.xml)

### 15. Enter split-screen (app gets one half)

- tests: `T-Multi-Window_Functionality`
- expected transition: app in a multi-window task smaller than the display
- command: `adb -s emulator-5554 shell dumpsys activity service SystemUIService WMShell splitscreen moveToSideStage 109 1`
- transition: **exercised**
- device check: windowing mode is multi-window, bounds (1048, 0, 2076, 2152)
- process: pass, same process (pid 14213), no crash or ANR logged
- activity recreated: pass, Activity was not recreated (same ActivityRecord, no create/relaunch events)
- letterbox: pass, app bounds 1028x2152 fill the window
- orientation lock: pass, app requests SCREEN_ORIENTATION_PORTRAIT set at runtime, not in the manifest; no visible effect in this state, the app fills its area
- state continuity: cannot-judge, no accessible text field or list to seed, so state cannot be checked
  - typed text: cannot-judge (no editable text field is exposed through accessibility (uiautomator saw 13 nodes)); scroll: cannot-judge (no scrollable container with readable items is exposed through accessibility)
- evidence: [logcat](steps/15-enter-split-screen-app-gets-one-half/logcat_filtered.txt), [screenshot](steps/15-enter-split-screen-app-gets-one-half/after_screenshot.png), [state](steps/15-enter-split-screen-app-gets-one-half/after_state.txt), [ui](steps/15-enter-split-screen-app-gets-one-half/after_ui.xml)

### 16. Relaunch in a freeform window

- tests: `T-Multi-Window_Functionality`
- expected transition: app in a freeform window
- command: `adb -s emulator-5554 shell settings put global enable_freeform_support 1`
- command: `adb -s emulator-5554 shell am force-stop dev.hingeprobe.subject_app`
- command: `adb -s emulator-5554 shell am start -W -n dev.hingeprobe.subject_app/.MainActivity --windowingMode 5`
- transition: **exercised**
- device check: windowing mode is freeform, bounds (536, 213, 1540, 1997)
- letterbox: pass, app bounds 1004x1784 fill the window
- orientation lock: pass, app requests SCREEN_ORIENTATION_PORTRAIT set at runtime, not in the manifest; no visible effect in this state, the app fills its area
- note: the app was restarted for this step, so process, recreation and state continuity are not judged here
- evidence: [logcat](steps/16-relaunch-in-a-freeform-window/logcat_filtered.txt), [screenshot](steps/16-relaunch-in-a-freeform-window/after_screenshot.png), [state](steps/16-relaunch-in-a-freeform-window/after_state.txt), [ui](steps/16-relaunch-in-a-freeform-window/after_ui.xml)

### 17. Freeform: resize to a narrow window

- tests: `T-Multi-Window_Functionality`
- expected transition: task bounds 40% x 70% of the display
- command: `adb -s emulator-5554 shell am task resize 110 103 215 934 1721`
- transition: **exercised**
- device check: task bounds are (103, 215, 934, 1721), wanted (103, 215, 934, 1721)
- process: pass, same process (pid 17373), no crash or ANR logged
- activity recreated: pass, Activity was not recreated (same ActivityRecord, no create/relaunch events)
- letterbox: pass, app bounds 831x1506 fill the window
- orientation lock: pass, app requests SCREEN_ORIENTATION_PORTRAIT set at runtime, not in the manifest; no visible effect in this state, the app fills its area
- state continuity: cannot-judge, no accessible text field or list to seed, so state cannot be checked
  - typed text: cannot-judge (no editable text field is exposed through accessibility (uiautomator saw 13 nodes)); scroll: cannot-judge (no scrollable container with readable items is exposed through accessibility)
- evidence: [logcat](steps/17-freeform-resize-to-a-narrow-window/logcat_filtered.txt), [screenshot](steps/17-freeform-resize-to-a-narrow-window/after_screenshot.png), [state](steps/17-freeform-resize-to-a-narrow-window/after_state.txt), [ui](steps/17-freeform-resize-to-a-narrow-window/after_ui.xml)

### 18. Freeform: resize to a wide window

- tests: `T-Multi-Window_Functionality`
- expected transition: task bounds 90% x 45% of the display
- command: `adb -s emulator-5554 shell am task resize 110 103 215 1972 1183`
- transition: **exercised**
- device check: task bounds are (103, 215, 1972, 1183), wanted (103, 215, 1972, 1183)
- process: pass, same process (pid 17373), no crash or ANR logged
- activity recreated: pass, Activity was not recreated (same ActivityRecord, no create/relaunch events)
- letterbox: pass, app bounds 1869x968 fill the window
- orientation lock: pass, app requests SCREEN_ORIENTATION_PORTRAIT set at runtime, not in the manifest; no visible effect in this state, the app fills its area
- state continuity: cannot-judge, no accessible text field or list to seed, so state cannot be checked
  - typed text: cannot-judge (no editable text field is exposed through accessibility (uiautomator saw 13 nodes)); scroll: cannot-judge (no scrollable container with readable items is exposed through accessibility)
- evidence: [logcat](steps/18-freeform-resize-to-a-wide-window/logcat_filtered.txt), [screenshot](steps/18-freeform-resize-to-a-wide-window/after_screenshot.png), [state](steps/18-freeform-resize-to-a-wide-window/after_state.txt), [ui](steps/18-freeform-resize-to-a-wide-window/after_ui.xml)

### 19. Combination: resize, then rotate

- tests: `T-Multi-Window_Functionality`, `T-Config_Combinations`
- expected transition: display rotation 90
- command: `adb -s emulator-5554 shell wm user-rotation lock 1`
- transition: **exercised**
- device check: display rotation 0 -> 1, wanted 1
- process: pass, same process (pid 17373), no crash or ANR logged
- activity recreated: pass, Activity was not recreated (same ActivityRecord, no create/relaunch events)
- letterbox: pass, app bounds 1869x968 fill the window
- orientation lock: pass, app requests SCREEN_ORIENTATION_PORTRAIT set at runtime, not in the manifest; no visible effect in this state, the app fills its area
- state continuity: cannot-judge, no accessible text field or list to seed, so state cannot be checked
  - typed text: cannot-judge (no editable text field is exposed through accessibility (uiautomator saw 13 nodes)); scroll: cannot-judge (no scrollable container with readable items is exposed through accessibility)
- evidence: [logcat](steps/19-combination-resize-then-rotate/logcat_filtered.txt), [screenshot](steps/19-combination-resize-then-rotate/after_screenshot.png), [state](steps/19-combination-resize-then-rotate/after_state.txt), [ui](steps/19-combination-resize-then-rotate/after_ui.xml)

### 20. Combination: rotate back (freeform)

- tests: `T-Multi-Window_Functionality`, `T-Config_Combinations`
- expected transition: display rotation 0
- command: `adb -s emulator-5554 shell wm user-rotation lock 0`
- transition: **exercised**
- device check: display rotation 1 -> 0, wanted 0
- process: pass, same process (pid 17373), no crash or ANR logged
- activity recreated: pass, Activity was not recreated (same ActivityRecord, no create/relaunch events)
- letterbox: pass, app bounds 1869x968 fill the window
- orientation lock: pass, app requests SCREEN_ORIENTATION_PORTRAIT set at runtime, not in the manifest; no visible effect in this state, the app fills its area
- state continuity: cannot-judge, no accessible text field or list to seed, so state cannot be checked
  - typed text: cannot-judge (no editable text field is exposed through accessibility (uiautomator saw 13 nodes)); scroll: cannot-judge (no scrollable container with readable items is exposed through accessibility)
- evidence: [logcat](steps/20-combination-rotate-back-freeform/logcat_filtered.txt), [screenshot](steps/20-combination-rotate-back-freeform/after_screenshot.png), [state](steps/20-combination-rotate-back-freeform/after_state.txt), [ui](steps/20-combination-rotate-back-freeform/after_ui.xml)

### 21. Freeform: second app takes focus

- tests: `T-Multi-Window_Functionality`, `T-Multi-Window_Focus`
- expected transition: another app is focused in its own window; this app stays visible
- command: `adb -s emulator-5554 shell am start -n com.android.settings/.Settings --windowingMode 5`
- transition: **exercised**
- device check: focused app is com.android.settings/.Settings; this app is RESUMED, visible=True, mode freeform
- process: pass, same process (pid 17373), no crash or ANR logged
- activity recreated: pass, Activity was not recreated (same ActivityRecord, no create/relaunch events)
- letterbox: pass, app bounds 1869x968 fill the window
- orientation lock: pass, app requests SCREEN_ORIENTATION_PORTRAIT set at runtime, not in the manifest; no visible effect in this state, the app fills its area
- state continuity: cannot-judge, no accessible text field or list to seed, so state cannot be checked
  - typed text: cannot-judge (no editable text field is exposed through accessibility (uiautomator saw 13 nodes)); scroll: cannot-judge (no scrollable container with readable items is exposed through accessibility)
- evidence: [logcat](steps/21-freeform-second-app-takes-focus/logcat_filtered.txt), [screenshot](steps/21-freeform-second-app-takes-focus/after_screenshot.png), [state](steps/21-freeform-second-app-takes-focus/after_state.txt), [ui](steps/21-freeform-second-app-takes-focus/after_ui.xml)

## Policy text this report refers to

> Starting April 2027, apps on Google Play will need to meet at least Tier 3 of the Android adaptive app quality guidelines for foldables. Apps that do not meet this quality bar will no longer be able to publish or update on Google Play, and may have reduced visibility on the store.

Android Developers Blog, 18 Nov 2026, "Google Play adaptive quality standards" ([link](https://developer.android.com/blog/posts/google-play-adaptive-quality-standards)). Tier 3 checklist: https://developer.android.com/docs/quality-guidelines/adaptive-app-quality/tier-3
