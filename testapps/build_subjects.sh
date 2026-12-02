#!/bin/sh
# Builds the Flutter test subjects used in examples/. Needs Flutter on PATH.
# Usage: testapps/build_subjects.sh <output-dir>
set -e
OUT=${1:?usage: build_subjects.sh <output-dir>}
mkdir -p "$OUT"
OUT=$(cd "$OUT" && pwd)
cd "$(dirname "$0")/flutter_subjects"
MANIFEST=android/app/src/main/AndroidManifest.xml

build() {  # build <letter> <entrypoint>
  flutter build apk --release --target-platform android-arm64 -t "$2"
  cp build/app/outputs/flutter-apk/app-release.apk "$OUT/subject_$1.apk"
}

build a lib/main.dart      # A: untouched `flutter create` counter app
build b lib/main_b.dart    # B: A + SystemChrome.setPreferredOrientations([portraitUp])
build c lib/main_c.dart    # C: TextField + ListView, state kept
build d lib/main_d.dart    # D: same page keyed on window size, state lost on every size change

# S: A with manifest restrictions (portrait, not resizeable, maxAspectRatio 1.8)
cp "$MANIFEST" "$MANIFEST.orig"
trap 'mv "$MANIFEST.orig" "$MANIFEST"' EXIT
cp variants/AndroidManifest.restricted.xml "$MANIFEST"
build s lib/main.dart
