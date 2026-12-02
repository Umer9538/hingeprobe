# Test subjects

These are the apps hingeprobe was run against for [`examples/`](../examples/). The APKs are not committed
(15 to 160 MB each); the sources and build commands are, and each example report records the SHA-256 of the
APK it ran.

## Flutter subjects (`flutter_subjects/`)

One project made with `flutter create --platforms android` (Flutter 3.47.6), with five build variants:

| Subject | Entry point | What it is | Why it exists |
|---|---|---|---|
| A | `lib/main.dart` | The untouched counter app from `flutter create` | Clean baseline: must produce no fail |
| B | `lib/main_b.dart` | A, plus `SystemChrome.setPreferredOrientations([DeviceOrientation.portraitUp])` | A lock set in Dart code, invisible in the manifest |
| C | `lib/main_c.dart` | A `TextField` above a 200-row `ListView`; controller and scroll position live in one `State` | State should survive every transition |
| D | `lib/main_d.dart` | C wrapped in `KeyedSubtree(key: ValueKey(MediaQuery.sizeOf(context)))` | A deliberate bug: every size change throws the state away |
| S | `lib/main.dart` + `variants/AndroidManifest.restricted.xml` | A with `screenOrientation="portrait"`, `resizeableActivity="false"`, `maxAspectRatio="1.8"` | Manifest-level restrictions for the static check |

Build all five (release, arm64 only):

```bash
testapps/build_subjects.sh /some/output/dir
```

## React Native subject (E)

The default app from the community CLI, unchanged, React Native 0.88.1. Its sources are not committed here
because they are exactly what the generator writes:

```bash
npx @react-native-community/cli@latest init RnSubject --skip-git-init --install-pods false --pm npm
cd RnSubject/android
./gradlew assembleRelease -PreactNativeArchitectures=arm64-v8a
# -> app/build/outputs/apk/release/app-release.apk
```

The template's manifest declares
`android:configChanges="keyboard|keyboardHidden|orientation|screenLayout|screenSize|smallestScreenSize|uiMode"`,
which has no `density`. That is the point of this subject: see the density step in its report.

**E2** is the same project with `App.tsx` replaced by
[`react_native_variant/App.tsx`](react_native_variant/App.tsx): a `TextInput` and a 200-row `FlatList` kept in
plain React state, so the state checks have something to look at. Copy the file over the generated `App.tsx`
and run the same `assembleRelease`.

## Existing app (F)

`headroom/flutter/headroom/example`, a debug APK built on 4 October 2026 with an older Flutter, taken as it was.
It was not written for this tool and was not rebuilt.
