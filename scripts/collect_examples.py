#!/usr/bin/env python3
"""Copy finished runs into examples/.

    python3 scripts/collect_examples.py <runs-dir>
    python3 scripts/collect_examples.py <runs-dir> --recheck <name>
    python3 scripts/collect_examples.py --physical <run-dir> <folder under examples/>

<runs-dir> holds <subject>/run1 and <subject>/run2 as written by
`hingeprobe run -o`. With --recheck, <subject>/run1 is copied to
examples/<subject>/<name>/ instead (reports and stdout only) and the
existing run1 and run2 are left alone; this is for running a subject again
with a later version of the tool. For run1 the reports, the state extracts and the
screenshots (written again at half size) are copied; for run2 only the
reports. UI dumps and logcat files are left out to keep the repository small. The two lines of stdout.txt that
print absolute output paths are dropped, and the directory part of the APK
path in the logged `adb install` command is removed; nothing else is changed.
"""

import os
import re
import shutil
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(ROOT, "src"))
from hingeprobe import image  # noqa: E402


def copy_stdout(src, dst):
    with open(src, encoding="utf-8") as f:
        lines = [l for l in f if not l.strip().startswith(("report:", "json:"))]
    with open(dst, "w", encoding="utf-8") as f:
        f.writelines(lines)


def halve(src, dst):
    """Write the screenshot at half its size (every second pixel)."""
    img = image.read_png(src)
    rows = []
    for row in img.rows[::2]:
        buf = bytearray(len(row[0::6]) * 3)
        buf[0::3], buf[1::3], buf[2::3] = row[0::6], row[1::6], row[2::6]
        rows.append(bytes(buf))
    image.write_png(image.Image(len(rows[0]) // 3, len(rows), rows), dst)


def copy_physical(src, dest):
    """Reports of a run on a physical device: report.json and report.md
    only, with the adb serial replaced by the word PHYSICAL-DEVICE. No
    screenshots, UI dumps or state files: on a personal phone they can show
    other apps and their data."""
    import json
    with open(os.path.join(src, "report.json"), encoding="utf-8") as f:
        text = f.read()
    serial = json.loads(text)["device"]["serial"]
    dst = os.path.join(ROOT, "examples", dest)
    os.makedirs(dst, exist_ok=True)
    for name in ("report.json", "report.md"):
        with open(os.path.join(src, name), encoding="utf-8") as f:
            body = f.read()
        if serial not in body:
            raise SystemExit("serial not found in %s; nothing was written" % name)
        with open(os.path.join(dst, name), "w", encoding="utf-8") as f:
            f.write(body.replace(serial, "PHYSICAL-DEVICE"))
    print("copied", dest)


def main():
    if sys.argv[1] == "--physical":
        return copy_physical(sys.argv[2], sys.argv[3])
    runs = sys.argv[1]
    recheck = sys.argv[3] if len(sys.argv) > 3 and sys.argv[2] == "--recheck" else None
    for subject in sorted(os.listdir(runs)):
        for run in ("run1", "run2"):
            src = os.path.join(runs, subject, run)
            if not os.path.exists(os.path.join(src, "report.json")):
                continue
            if recheck and run != "run1":
                continue
            dst = os.path.join(ROOT, "examples", subject, recheck or run)
            if os.path.isdir(dst):
                shutil.rmtree(dst)
            os.makedirs(dst)
            shutil.copy(os.path.join(src, "report.md"), os.path.join(dst, "report.md"))
            # The runs were made before the tool stopped logging the full APK
            # path in command_log; cut the directory off here, as the tool now does.
            with open(os.path.join(src, "report.json"), encoding="utf-8") as f:
                text = f.read()
            text = re.sub(r'(install -r -t (?:-g )?)/[^"]*/([^/"]+\.apk")', r"\1\2", text)
            with open(os.path.join(dst, "report.json"), "w", encoding="utf-8") as f:
                f.write(text)
            if os.path.exists(os.path.join(src, "stdout.txt")):
                copy_stdout(os.path.join(src, "stdout.txt"), os.path.join(dst, "stdout.txt"))
            if run != "run1" or recheck:
                continue
            steps = os.path.join(src, "steps")
            for step in sorted(os.listdir(steps)):
                for name in ("after_screenshot.png", "after_state.txt"):
                    p = os.path.join(steps, step, name)
                    if os.path.exists(p):
                        os.makedirs(os.path.join(dst, "steps", step), exist_ok=True)
                        out = os.path.join(dst, "steps", step, name)
                        if name.endswith(".png"):
                            halve(p, out)
                        else:
                            shutil.copy(p, out)
            print("copied", subject)


if __name__ == "__main__":
    main()
