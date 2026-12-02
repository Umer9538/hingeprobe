# hingeprobe report: `dev.hingeprobe.subject_app`

> **Evidence, not a verdict.** Google has not published how it will judge Tier 3. This report is evidence from running Google's published test steps on an emulator. It is not a verdict and cannot tell you whether Google Play will accept the app.

**Result:** 8 fail, 42 pass, 0 cannot-judge across 22 steps (11 exercised, 0 blocked by the app, 11 not exercised). Exit code 1.

## Results by Google Tier 3 test ID

| Test ID | Result | Per check (pass / fail / cannot-judge) | Steps not exercised |
|---|---|---|---|
| `T-Config_Orientation`<br>Fills the display or window in every orientation and fold state (no letterbox) | pass | letterbox: pass (5 / 0 / 0)<br>orientation lock: pass (5 / 0 / 0) | 2 |
| `T-Config_State`<br>Keeps state (typed text, scroll position) and the process across rotate / fold / unfold | **FAIL** | state continuity: **FAIL** (0 / 4 / 0)<br>process: pass (4 / 0 / 0) | 4 |
| `T-Config_Combinations`<br>Same checks across combinations (rotate then fold, resize then rotate) | **FAIL** | letterbox: pass (2 / 0 / 0)<br>orientation lock: pass (2 / 0 / 0)<br>state continuity: **FAIL** (0 / 2 / 0)<br>process: pass (2 / 0 / 0) | 4 |
| `T-Multi-Window_Functionality`<br>Works in split-screen and freeform windows at several sizes | **FAIL** | letterbox: pass (4 / 0 / 0)<br>orientation lock: pass (4 / 0 / 0)<br>state continuity: **FAIL** (1 / 2 / 0)<br>process: pass (3 / 0 / 0) | 3 |
| `X-Density_Change`<br>hingeprobe extra, not a Google test ID: display density change | not exercised | letterbox: cannot-judge (0 / 0 / 0)<br>orientation lock: cannot-judge (0 / 0 / 0)<br>state continuity: cannot-judge (0 / 0 / 0)<br>process: cannot-judge (0 / 0 / 0) | 2 |

A test ID is `pass` only when every check listed for it passed on at least one step and none failed. `cannot-judge` means at least one of its checks had nothing to look at.

### Failures

- step `01-rotate-to-landscape-unfolded`, state continuity: state lost: typed text and scroll position
- step `02-rotate-back-to-portrait-unfolded`, state continuity: state lost: typed text and scroll position
- step `04-rotate-to-landscape-folded`, state continuity: state lost: typed text and scroll position
- step `05-rotate-back-to-portrait-folded`, state continuity: state lost: typed text and scroll position
- step `09-combination-rotate-then-fold`, state continuity: state lost: typed text and scroll position
- step `12-combination-rotate-after-unfolding`, state continuity: state lost: scroll position
- step `15-enter-split-screen-app-gets-one-half`, state continuity: state lost: scroll position
- step `18-freeform-resize-to-a-wide-window`, state continuity: state lost: typed text and scroll position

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
- targetSdkVersion 36, read with aapt2

## Steps

| # | Step | Tests | Transition | Device after | App bounds | Process | Recreated | Letterbox | Orientation lock | State continuity |
|---|---|---|---|---|---|---|---|---|---|---|
| 0 | Launch (baseline) | Config_Orientation | verified | DEFAULT, 1080x2400, rot 0 | 1080x2400 fullscreen | - | - | pass | pass | - |
| 1 | Rotate to landscape (unfolded) | Config_Orientation, Config_State | verified | DEFAULT, 2400x1080, rot 1 | 2400x1080 fullscreen | pass | no | pass | pass | **FAIL** |
| 2 | Rotate back to portrait (unfolded) | Config_Orientation, Config_State | verified | DEFAULT, 1080x2400, rot 0 | 1080x2400 fullscreen | pass | no | pass | pass | **FAIL** |
| 3 | Fold | Config_Orientation, Config_State | not exercised | DEFAULT, 1080x2400, rot 0 | 1080x2400 fullscreen | - | - | - | - | - |
| 4 | Rotate to landscape (folded) | Config_Orientation, Config_State | verified | DEFAULT, 2400x1080, rot 1 | 2400x1080 fullscreen | pass | no | pass | pass | **FAIL** |
| 5 | Rotate back to portrait (folded) | Config_Orientation, Config_State | verified | DEFAULT, 1080x2400, rot 0 | 1080x2400 fullscreen | pass | no | pass | pass | **FAIL** |
| 6 | Unfold | Config_Orientation, Config_State | not exercised | DEFAULT, 1080x2400, rot 0 | 1080x2400 fullscreen | - | - | - | - | - |
| 7 | Half-open (tabletop posture) | Config_State | not exercised | DEFAULT, 1080x2400, rot 0 | 1080x2400 fullscreen | - | - | - | - | - |
| 8 | Fully open again | Config_State | not exercised | DEFAULT, 1080x2400, rot 0 | 1080x2400 fullscreen | - | - | - | - | - |
| 9 | Combination: rotate, then fold | Config_Combinations | verified | DEFAULT, 2400x1080, rot 3 | 2400x1080 fullscreen | pass | no | pass | pass | **FAIL** |
| 10 | Combination: fold while rotated | Config_Combinations | not exercised | DEFAULT, 2400x1080, rot 3 | 2400x1080 fullscreen | - | - | - | - | - |
| 11 | Combination: unfold while rotated | Config_Combinations | not exercised | DEFAULT, 2400x1080, rot 3 | 2400x1080 fullscreen | - | - | - | - | - |
| 12 | Combination: rotate after unfolding | Config_Combinations | verified | DEFAULT, 1080x2400, rot 0 | 1080x2400 fullscreen | pass | no | pass | pass | **FAIL** |
| 13 | Extra: display density change | X-Density_Change | not exercised | ?, ?, rot None | ?  | - | - | - | - | - |
| 14 | Extra: display density reset | X-Density_Change | not exercised | ?, ?, rot None | ?  | - | - | - | - | - |
| 15 | Enter split-screen (app gets one half) | Multi-Window_Functionality | verified | DEFAULT, 1080x2400, rot 0 | 1080x1187 multi-window | pass | no | pass | pass | **FAIL** |
| 16 | Relaunch in a freeform window | Multi-Window_Functionality | verified | DEFAULT, 1080x2400, rot 0 | 577x1080 freeform | - | - | pass | pass | - |
| 17 | Freeform: resize to a narrow window | Multi-Window_Functionality | not exercised | DEFAULT, 1080x2400, rot 0 | 577x1680 freeform | - | - | - | - | - |
| 18 | Freeform: resize to a wide window | Multi-Window_Functionality | verified | DEFAULT, 1080x2400, rot 0 | 972x1080 freeform | pass | no | pass | pass | **FAIL** |
| 19 | Combination: resize, then rotate | Multi-Window_Functionality, Config_Combinations | not exercised | DEFAULT, 1080x2400, rot 0 | 972x1080 freeform | - | - | - | - | - |
| 20 | Combination: rotate back (freeform) | Multi-Window_Functionality, Config_Combinations | not exercised | DEFAULT, 1080x2400, rot 0 | 972x1080 freeform | - | - | - | - | - |
| 21 | Freeform: second app takes focus | Multi-Window_Functionality, Multi-Window_Focus | verified | DEFAULT, 1080x2400, rot 0 | 972x1080 freeform | pass | no | pass | pass | pass |

## Device and tools

- hingeprobe 0.2.0, Python 3.9.6, Darwin 27.3.0 arm64
- adb 37.0.0-14910828, emulator 36.5.10.0, aapt2 from build-tools 37.0.0
- device `PHYSICAL-DEVICE`: Pixel 8, Android 17 (API 37), google/shiba/shiba:17/CP3A.261005.005/16271449:user/release-keys
- **physical device** (run with --allow-physical)
- device states: 0=DEFAULT
- APK `subject_d.apk`, 16667158 bytes, sha256 `d5360502865292581b9a95de1c26831cabf1619337ae7351ac6d4160b8ab4fb3`
- activity `dev.hingeprobe.subject_app/.MainActivity`, version 1.0.0
- run started 2026-12-02T15:20:17Z, took 1068.8 s

## Step details

### 0. Launch (baseline)

- tests: `T-Config_Orientation`
- expected transition: app is running in the foreground
- command: `adb -s PHYSICAL-DEVICE shell am force-stop dev.hingeprobe.subject_app`
- command: `adb -s PHYSICAL-DEVICE shell am start -W -n dev.hingeprobe.subject_app/.MainActivity --windowingMode 1`
- transition: **exercised**
- device check: activity state is RESUMED, pid 22367
- seeding: text typed `hp48213` and read it back; scroll scrolled the list
- letterbox: pass, app bounds 1080x2400 fill the display
- orientation lock: pass, no orientation lock: app follows the display
- evidence: [screenshot](steps/00-launch/after_screenshot.png), [state](steps/00-launch/after_state.txt), [ui](steps/00-launch/after_ui.xml)

### 1. Rotate to landscape (unfolded)

- tests: `T-Config_Orientation`, `T-Config_State`
- expected transition: display rotation 90
- command: `adb -s PHYSICAL-DEVICE shell wm user-rotation lock 1`
- transition: **exercised**
- device check: display rotation 0 -> 1, wanted 1
- process: pass, same process (pid 22367), no crash or ANR logged
- activity recreated: pass, Activity was not recreated (same ActivityRecord, no create/relaunch events)
- letterbox: pass, app bounds 2400x1080 fill the display
- orientation lock: pass, no orientation lock: app follows the display
- state continuity: **FAIL**, state lost: typed text and scroll position
  - typed text: fail (typed text is gone; the field now reads ''); scroll: fail (list is back at the top)
- note: typed the token again for the next step
- note: scrolled the list again for the next step
- evidence: [logcat](steps/01-rotate-to-landscape-unfolded/logcat_filtered.txt), [screenshot](steps/01-rotate-to-landscape-unfolded/after_screenshot.png), [state](steps/01-rotate-to-landscape-unfolded/after_state.txt), [ui](steps/01-rotate-to-landscape-unfolded/after_ui.xml)

### 2. Rotate back to portrait (unfolded)

- tests: `T-Config_Orientation`, `T-Config_State`
- expected transition: display rotation 0
- command: `adb -s PHYSICAL-DEVICE shell wm user-rotation lock 0`
- transition: **exercised**
- device check: display rotation 1 -> 0, wanted 0
- process: pass, same process (pid 22367), no crash or ANR logged
- activity recreated: pass, Activity was not recreated (same ActivityRecord, no create/relaunch events)
- letterbox: pass, app bounds 1080x2400 fill the display
- orientation lock: pass, no orientation lock: app follows the display
- state continuity: **FAIL**, state lost: typed text and scroll position
  - typed text: fail (typed text is gone; the field now reads ''); scroll: fail (list is back at the top)
- note: typed the token again for the next step
- note: scrolled the list again for the next step
- evidence: [logcat](steps/02-rotate-back-to-portrait-unfolded/logcat_filtered.txt), [screenshot](steps/02-rotate-back-to-portrait-unfolded/after_screenshot.png), [state](steps/02-rotate-back-to-portrait-unfolded/after_state.txt), [ui](steps/02-rotate-back-to-portrait-unfolded/after_ui.xml)

### 3. Fold

- tests: `T-Config_Orientation`, `T-Config_State`
- expected transition: device state CLOSED, outer display
- transition: **not-exercised** (transition did not happen: this device has no CLOSED device state (states: DEFAULT))
- device check: this device has no CLOSED device state (states: DEFAULT)
- evidence: [logcat](steps/03-fold/logcat_filtered.txt), [screenshot](steps/03-fold/after_screenshot.png), [state](steps/03-fold/after_state.txt), [ui](steps/03-fold/after_ui.xml)

### 4. Rotate to landscape (folded)

- tests: `T-Config_Orientation`, `T-Config_State`
- expected transition: display rotation 90
- command: `adb -s PHYSICAL-DEVICE shell wm user-rotation lock 1`
- transition: **exercised**
- device check: display rotation 0 -> 1, wanted 1
- process: pass, same process (pid 22367), no crash or ANR logged
- activity recreated: pass, Activity was not recreated (same ActivityRecord, no create/relaunch events)
- letterbox: pass, app bounds 2400x1080 fill the display
- orientation lock: pass, no orientation lock: app follows the display
- state continuity: **FAIL**, state lost: typed text and scroll position
  - typed text: fail (typed text is gone; the field now reads ''); scroll: fail (list is back at the top)
- note: typed the token again for the next step
- note: scrolled the list again for the next step
- evidence: [logcat](steps/04-rotate-to-landscape-folded/logcat_filtered.txt), [screenshot](steps/04-rotate-to-landscape-folded/after_screenshot.png), [state](steps/04-rotate-to-landscape-folded/after_state.txt), [ui](steps/04-rotate-to-landscape-folded/after_ui.xml)

### 5. Rotate back to portrait (folded)

- tests: `T-Config_Orientation`, `T-Config_State`
- expected transition: display rotation 0
- command: `adb -s PHYSICAL-DEVICE shell wm user-rotation lock 0`
- transition: **exercised**
- device check: display rotation 1 -> 0, wanted 0
- process: pass, same process (pid 22367), no crash or ANR logged
- activity recreated: pass, Activity was not recreated (same ActivityRecord, no create/relaunch events)
- letterbox: pass, app bounds 1080x2400 fill the display
- orientation lock: pass, no orientation lock: app follows the display
- state continuity: **FAIL**, state lost: typed text and scroll position
  - typed text: fail (typed text is gone; the field now reads ''); scroll: fail (list is back at the top)
- note: typed the token again for the next step
- note: scrolled the list again for the next step
- evidence: [logcat](steps/05-rotate-back-to-portrait-folded/logcat_filtered.txt), [screenshot](steps/05-rotate-back-to-portrait-folded/after_screenshot.png), [state](steps/05-rotate-back-to-portrait-folded/after_state.txt), [ui](steps/05-rotate-back-to-portrait-folded/after_ui.xml)

### 6. Unfold

- tests: `T-Config_Orientation`, `T-Config_State`
- expected transition: device state OPENED, inner display
- transition: **not-exercised** (transition did not happen: this device has no OPENED device state (states: DEFAULT))
- device check: this device has no OPENED device state (states: DEFAULT)
- evidence: [logcat](steps/06-unfold/logcat_filtered.txt), [screenshot](steps/06-unfold/after_screenshot.png), [state](steps/06-unfold/after_state.txt), [ui](steps/06-unfold/after_ui.xml)

### 7. Half-open (tabletop posture)

- tests: `T-Config_State`
- expected transition: device state HALF_OPENED
- transition: **not-exercised** (transition did not happen: this device has no HALF_OPENED device state (states: DEFAULT))
- device check: this device has no HALF_OPENED device state (states: DEFAULT)
- evidence: [logcat](steps/07-half-open-tabletop-posture/logcat_filtered.txt), [screenshot](steps/07-half-open-tabletop-posture/after_screenshot.png), [state](steps/07-half-open-tabletop-posture/after_state.txt), [ui](steps/07-half-open-tabletop-posture/after_ui.xml)

### 8. Fully open again

- tests: `T-Config_State`
- expected transition: device state OPENED
- transition: **not-exercised** (transition did not happen: this device has no OPENED device state (states: DEFAULT))
- device check: this device has no OPENED device state (states: DEFAULT)
- evidence: [logcat](steps/08-fully-open-again/logcat_filtered.txt), [screenshot](steps/08-fully-open-again/after_screenshot.png), [state](steps/08-fully-open-again/after_state.txt), [ui](steps/08-fully-open-again/after_ui.xml)

### 9. Combination: rotate, then fold

- tests: `T-Config_Combinations`
- expected transition: display rotation 270
- command: `adb -s PHYSICAL-DEVICE shell wm user-rotation lock 3`
- transition: **exercised**
- device check: display rotation 0 -> 3, wanted 3
- process: pass, same process (pid 22367), no crash or ANR logged
- activity recreated: pass, Activity was not recreated (same ActivityRecord, no create/relaunch events)
- letterbox: pass, app bounds 2400x1080 fill the display
- orientation lock: pass, no orientation lock: app follows the display
- state continuity: **FAIL**, state lost: typed text and scroll position
  - typed text: fail (typed text is gone; the field now reads ''); scroll: fail (list is back at the top)
- note: typed the token again for the next step
- note: scrolled the list again for the next step
- evidence: [logcat](steps/09-combination-rotate-then-fold/logcat_filtered.txt), [screenshot](steps/09-combination-rotate-then-fold/after_screenshot.png), [state](steps/09-combination-rotate-then-fold/after_state.txt), [ui](steps/09-combination-rotate-then-fold/after_ui.xml)

### 10. Combination: fold while rotated

- tests: `T-Config_Combinations`
- expected transition: device state CLOSED
- transition: **not-exercised** (transition did not happen: this device has no CLOSED device state (states: DEFAULT))
- device check: this device has no CLOSED device state (states: DEFAULT)
- evidence: [logcat](steps/10-combination-fold-while-rotated/logcat_filtered.txt), [screenshot](steps/10-combination-fold-while-rotated/after_screenshot.png), [state](steps/10-combination-fold-while-rotated/after_state.txt), [ui](steps/10-combination-fold-while-rotated/after_ui.xml)

### 11. Combination: unfold while rotated

- tests: `T-Config_Combinations`
- expected transition: device state OPENED
- transition: **not-exercised** (transition did not happen: this device has no OPENED device state (states: DEFAULT))
- device check: this device has no OPENED device state (states: DEFAULT)
- evidence: [logcat](steps/11-combination-unfold-while-rotated/logcat_filtered.txt), [screenshot](steps/11-combination-unfold-while-rotated/after_screenshot.png), [state](steps/11-combination-unfold-while-rotated/after_state.txt), [ui](steps/11-combination-unfold-while-rotated/after_ui.xml)

### 12. Combination: rotate after unfolding

- tests: `T-Config_Combinations`
- expected transition: display rotates (to 90 if it is upright, otherwise back to 0)
- command: `adb -s PHYSICAL-DEVICE shell wm user-rotation lock 0`
- transition: **exercised**
- device check: display rotation 3 -> 0, wanted 0
- process: pass, same process (pid 22367), no crash or ANR logged
- activity recreated: pass, Activity was not recreated (same ActivityRecord, no create/relaunch events)
- letterbox: pass, app bounds 1080x2400 fill the display
- orientation lock: pass, no orientation lock: app follows the display
- state continuity: **FAIL**, state lost: scroll position
  - typed text: cannot-judge (typed a token but could not read it back from a text field (the field may filter its input, or not expose its text to accessibility)); scroll: fail (list is back at the top)
- note: scrolled the list again for the next step
- evidence: [logcat](steps/12-combination-rotate-after-unfolding/logcat_filtered.txt), [screenshot](steps/12-combination-rotate-after-unfolding/after_screenshot.png), [state](steps/12-combination-rotate-after-unfolding/after_state.txt), [ui](steps/12-combination-rotate-after-unfolding/after_ui.xml)

### 13. Extra: display density change

- tests: `X-Density_Change`
- expected transition: display density +15%
- transition: **not-exercised** (skipped by --skip)

### 14. Extra: display density reset

- tests: `X-Density_Change`
- expected transition: display density back to default
- transition: **not-exercised** (skipped by --skip)

### 15. Enter split-screen (app gets one half)

- tests: `T-Multi-Window_Functionality`
- expected transition: app in a multi-window task smaller than the display
- command: `adb -s PHYSICAL-DEVICE shell dumpsys activity service SystemUIService WMShell splitscreen moveToSideStage 51344 1`
- transition: **exercised**
- device check: windowing mode is multi-window, bounds (0, 1213, 1080, 2400)
- process: pass, same process (pid 22367), no crash or ANR logged
- activity recreated: pass, Activity was not recreated (same ActivityRecord, no create/relaunch events)
- letterbox: pass, app bounds 1080x1187 fill the window
- orientation lock: pass, no orientation lock: app follows the display
- state continuity: **FAIL**, state lost: scroll position
  - typed text: cannot-judge (typed a token but could not read it back from a text field (the field may filter its input, or not expose its text to accessibility)); scroll: fail (list is back at the top)
- note: scrolled the list again for the next step
- evidence: [logcat](steps/15-enter-split-screen-app-gets-one-half/logcat_filtered.txt), [screenshot](steps/15-enter-split-screen-app-gets-one-half/after_screenshot.png), [state](steps/15-enter-split-screen-app-gets-one-half/after_state.txt), [ui](steps/15-enter-split-screen-app-gets-one-half/after_ui.xml)

### 16. Relaunch in a freeform window

- tests: `T-Multi-Window_Functionality`
- expected transition: app in a freeform window
- command: `adb -s PHYSICAL-DEVICE shell settings put global enable_freeform_support 1`
- command: `adb -s PHYSICAL-DEVICE shell am force-stop dev.hingeprobe.subject_app`
- command: `adb -s PHYSICAL-DEVICE shell am start -W -n dev.hingeprobe.subject_app/.MainActivity --windowingMode 5`
- transition: **exercised**
- device check: windowing mode is freeform, bounds (276, 694, 853, 1774), Activity state RESUMED, visible=True
- letterbox: pass, app bounds 577x1080 fill the window
- orientation lock: pass, no orientation lock: app follows the display
- note: the app was restarted for this step, so process, recreation and state continuity are not judged here
- evidence: [logcat](steps/16-relaunch-in-a-freeform-window/logcat_filtered.txt), [screenshot](steps/16-relaunch-in-a-freeform-window/after_screenshot.png), [state](steps/16-relaunch-in-a-freeform-window/after_state.txt), [ui](steps/16-relaunch-in-a-freeform-window/after_ui.xml)

### 17. Freeform: resize to a narrow window

- tests: `T-Multi-Window_Functionality`
- expected transition: task bounds 40% x 70% of the display
- command: `adb -s PHYSICAL-DEVICE shell am task resize 51345 54 240 486 1920`
- transition: **not-exercised** (transition did not happen: task bounds are (54, 240, 631, 1920), wanted (54, 240, 486, 1920))
- device check: task bounds are (54, 240, 631, 1920), wanted (54, 240, 486, 1920)
- evidence: [logcat](steps/17-freeform-resize-to-a-narrow-window/logcat_filtered.txt), [screenshot](steps/17-freeform-resize-to-a-narrow-window/after_screenshot.png), [state](steps/17-freeform-resize-to-a-narrow-window/after_state.txt), [ui](steps/17-freeform-resize-to-a-narrow-window/after_ui.xml)

### 18. Freeform: resize to a wide window

- tests: `T-Multi-Window_Functionality`
- expected transition: task bounds 90% x 45% of the display
- command: `adb -s PHYSICAL-DEVICE shell am task resize 51345 54 240 1026 1320`
- transition: **exercised**
- device check: task bounds are (54, 240, 1026, 1320), wanted (54, 240, 1026, 1320)
- process: pass, same process (pid 29350), no crash or ANR logged
- activity recreated: pass, Activity was not recreated (same ActivityRecord, no create/relaunch events)
- letterbox: pass, app bounds 972x1080 fill the window
- orientation lock: pass, no orientation lock: app follows the display
- state continuity: **FAIL**, state lost: typed text and scroll position
  - typed text: fail (typed text is gone; the field now reads ''); scroll: fail (list is back at the top)
- note: typed the token again for the next step
- note: scrolled the list again for the next step
- evidence: [logcat](steps/18-freeform-resize-to-a-wide-window/logcat_filtered.txt), [screenshot](steps/18-freeform-resize-to-a-wide-window/after_screenshot.png), [state](steps/18-freeform-resize-to-a-wide-window/after_state.txt), [ui](steps/18-freeform-resize-to-a-wide-window/after_ui.xml)

### 19. Combination: resize, then rotate

- tests: `T-Multi-Window_Functionality`, `T-Config_Combinations`
- expected transition: display rotation 90
- command: `adb -s PHYSICAL-DEVICE shell wm user-rotation lock 1`
- transition: **not-exercised** (transition did not happen: display rotation 0 -> 0, wanted 1)
- device check: display rotation 0 -> 0, wanted 1
- evidence: [logcat](steps/19-combination-resize-then-rotate/logcat_filtered.txt), [screenshot](steps/19-combination-resize-then-rotate/after_screenshot.png), [state](steps/19-combination-resize-then-rotate/after_state.txt), [ui](steps/19-combination-resize-then-rotate/after_ui.xml)

### 20. Combination: rotate back (freeform)

- tests: `T-Multi-Window_Functionality`, `T-Config_Combinations`
- expected transition: display rotation 0
- command: `adb -s PHYSICAL-DEVICE shell wm user-rotation lock 0`
- transition: **not-exercised** (transition did not happen: display was already at rotation 0 before the command, so no rotation happened)
- device check: display was already at rotation 0 before the command, so no rotation happened
- evidence: [logcat](steps/20-combination-rotate-back-freeform/logcat_filtered.txt), [screenshot](steps/20-combination-rotate-back-freeform/after_screenshot.png), [state](steps/20-combination-rotate-back-freeform/after_state.txt), [ui](steps/20-combination-rotate-back-freeform/after_ui.xml)

### 21. Freeform: second app takes focus

- tests: `T-Multi-Window_Functionality`, `T-Multi-Window_Focus`
- expected transition: another app is focused in its own window; this app stays visible
- command: `adb -s PHYSICAL-DEVICE shell am start -n com.android.settings/.Settings --windowingMode 5`
- transition: **exercised**
- device check: focused app is com.android.settings/.Settings; this app is RESUMED, visible=True, mode freeform
- process: pass, same process (pid 29350), no crash or ANR logged
- activity recreated: pass, Activity was not recreated (same ActivityRecord, no create/relaunch events)
- letterbox: pass, app bounds 972x1080 fill the window
- orientation lock: pass, no orientation lock: app follows the display
- state continuity: pass, kept: typed text and scroll position
  - typed text: pass (typed text is still in a text field); scroll: pass (items seen before the step are still visible)
- evidence: [logcat](steps/21-freeform-second-app-takes-focus/logcat_filtered.txt), [screenshot](steps/21-freeform-second-app-takes-focus/after_screenshot.png), [state](steps/21-freeform-second-app-takes-focus/after_state.txt), [ui](steps/21-freeform-second-app-takes-focus/after_ui.xml)

## Policy text this report refers to

> Starting April 2027, apps on Google Play will need to meet at least Tier 3 of the Android adaptive app quality guidelines for foldables. Apps that do not meet this quality bar will no longer be able to publish or update on Google Play, and may have reduced visibility on the store.

Android Developers Blog, 18 Nov 2026, "Google Play adaptive quality standards" ([link](https://developer.android.com/blog/posts/google-play-adaptive-quality-standards)). Tier 3 checklist: https://developer.android.com/docs/quality-guidelines/adaptive-app-quality/tier-3
