#!/usr/bin/env python3
"""Check every example run against what the subject was built to show.

    python3 scripts/check_expectations.py

Prints one line per claim and exits 1 if a claim does not hold in the
committed reports (examples/*/run*/report.json). The README's "what the
runs show" list is this output, so each sentence there can be re-checked.
"""

import json
import os
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
SIZE_CHANGING = ("rotate-to-landscape", "fold", "unfold", "rotate-back-to-portrait-unfolded",
                 "rotate-back-to-portrait-folded", "density", "split", "resize-to")


def load(d, run):
    p = os.path.join(ROOT, "examples", d, run, "report.json")
    if not os.path.exists(p):
        return None
    with open(p, encoding="utf-8") as f:
        return json.load(f)


def oracle(step, name):
    r = step["oracles"].get(name)
    return r["status"] if r else None


def steps_where(rep, name, status):
    return [s["index"] for s in rep["steps"] if oracle(s, name) == status]


def size_changed(step):
    a, b = step.get("observed_before") or {}, step.get("observed_after") or {}
    aa, ab = (a.get("activity") or {}), (b.get("activity") or {})
    return (aa.get("bounds"), aa.get("density")) != (ab.get("bounds"), ab.get("density"))


CHECKS = []


def claim(subject_dir, text):
    def deco(fn):
        CHECKS.append((subject_dir, text, fn))
        return fn
    return deco


@claim("A_flutter_default", "A (clean app): no check fails")
def _(r):
    return r["summary"]["oracle_results"]["fail"] == 0


@claim("A_flutter_default", "A: state continuity is cannot-judge on every step (no text field, no list)")
def _(r):
    return not steps_where(r, "state_continuity", "pass") and not steps_where(r, "state_continuity", "fail")


@claim("A_flutter_default", "A: every one of the 22 steps was exercised")
def _(r):
    return r["summary"]["steps_exercised"] == 22


@claim("B_flutter_runtime_portrait_lock", "B: the runtime lock is seen (requestedOrientation PORTRAIT) and reported as not in the manifest")
def _(r):
    return any("not in the manifest" in o for o in r["observations"]) and all(
        (s["observed_after"]["activity"] or {}).get("requested_orientation") == "SCREEN_ORIENTATION_PORTRAIT"
        for s in r["steps"])


@claim("B_flutter_runtime_portrait_lock", "B: the rotation on the folded cover display (step 4) is blocked by the app")
def _(r):
    return "04-rotate-to-landscape-folded" in [s["id"] for s in r["steps"] if s["status"] == "blocked-by-app"]


@claim("B_flutter_runtime_portrait_lock", "B: on this Android 17 image the lock causes no fail (the inner display ignores it)")
def _(r):
    return r["summary"]["oracle_results"]["fail"] == 0


def inner_landscape(step):
    a = step.get("observed_after") or {}
    act = a.get("activity") or {}
    size = a.get("display_size") or [0, 0]
    return ((a.get("device_state") or {}).get("name") in ("OPENED", "HALF_OPENED")
            and size[0] > size[1] and act.get("windowing_mode") == "fullscreen")


@claim("B_compat_pre_api36_behaviour", "B with UNIVERSAL_RESIZABLE_BY_DEFAULT disabled: letterbox and orientation-lock "
       "fail on every fullscreen step where the inner display is in landscape, and on no other step")
def _(r):
    want = [s["index"] for s in r["steps"] if s["status"] == "exercised" and inner_landscape(s)]
    return (len(want) >= 2 and steps_where(r, "letterbox", "fail") == want
            and steps_where(r, "orientation_lock", "fail") == want)


@claim("B_compat_pre_api36_behaviour", "B (compat): the screenshot scan independently finds side bars in each of those steps")
def _(r):
    idx = steps_where(r, "letterbox", "fail")
    return bool(idx) and all(
        r["steps"][i]["oracles"]["letterbox"]["evidence"]["screenshot_bars"]["pillarbox_suspected"] for i in idx)


@claim("C_flutter_state_kept", "C: no check fails")
def _(r):
    return r["summary"]["oracle_results"]["fail"] == 0


@claim("C_flutter_state_kept", "C: state continuity passes on every step where it applies")
def _(r):
    judged = [s for s in r["steps"] if "state_continuity" in s["oracles"]]
    return len(judged) >= 17 and all(oracle(s, "state_continuity") == "pass" for s in judged)


@claim("D_flutter_state_lost", "D: state continuity fails on exactly the steps where the app's bounds or density changed, and passes on the others")
def _(r):
    for s in r["steps"]:
        st = oracle(s, "state_continuity")
        if st is None:
            continue
        if st != ("fail" if size_changed(s) else "pass"):
            return False
    return len(steps_where(r, "state_continuity", "fail")) >= 10


@claim("D_flutter_state_lost", "D: nothing else fails (process, letterbox, orientation lock)")
def _(r):
    return not any(steps_where(r, n, "fail") for n in ("process", "letterbox", "orientation_lock"))


@claim("E_react_native_default", "E (default React Native app): the Activity is recreated on the density change and on the density reset, and on no other step")
def _(r):
    rec = [s["index"] for s in r["steps"]
           if (s["oracles"].get("recreation") or {}).get("evidence", {}).get("recreated")]
    return rec == [13, 14]


@claim("E_react_native_default", "E: the static check notes that configChanges lacks density")
def _(r):
    return any("density" in n for n in r["static_cross_check"]["evidence"]["notes"])


@claim("E2_react_native_text_and_list", "E2: typed text and scroll position are lost on both density steps, where the Activity is recreated")
def _(r):
    return steps_where(r, "state_continuity", "fail") == [13, 14]


@claim("E2_react_native_text_and_list", "E2: state is kept on every rotate, fold, unfold, split-screen and resize step")
def _(r):
    judged = [s for s in r["steps"] if "state_continuity" in s["oracles"] and s["index"] not in (13, 14)]
    return all(oracle(s, "state_continuity") == "pass" for s in judged[:-1])


@claim("F_headroom_example", "F: the app never reported a drawn frame on this emulator; the tool says so and fails nothing")
def _(r):
    return r["summary"]["oracle_results"]["fail"] == 0 and any("had not drawn a frame" in o for o in r["observations"])


@claim("S_flutter_manifest_restrictions", "S: the static check lists screenOrientation, resizeableActivity and maxAspectRatio")
def _(r):
    joined = " ".join(r["static_cross_check"]["evidence"]["restrictions"])
    return all(k in joined for k in ("screenOrientation=portrait", "resizeableActivity=false", "maxAspectRatio"))


@claim("S_flutter_manifest_restrictions", "S: on the inner display the restrictions have no effect; on the folded cover display the app is letterboxed (reported, not counted as a fail without --strict)")
def _(r):
    folded = [s for s in r["steps"] if s["status"] == "exercised"
              and (s["observed_after"]["device_state"] or {}).get("name") == "CLOSED"]
    opened = [s for s in r["steps"] if s["status"] == "exercised"
              and (s["observed_after"]["device_state"] or {}).get("name") == "OPENED"]
    return (folded and all("below the 600dp" in s["oracles"]["letterbox"]["summary"] for s in folded)
            and all(oracle(s, "letterbox") == "pass" for s in opened)
            and r["summary"]["oracle_results"]["fail"] == 0)


@claim("S_strict", "S with --strict: the same cover-display letterbox is counted as a fail on every folded step, "
       "and the blocked rotation as an orientation-lock fail")
def _(r):
    folded = [s for s in r["steps"] if s["status"] == "exercised"
              and (s["observed_after"]["device_state"] or {}).get("name") == "CLOSED"]
    blocked = [s for s in r["steps"] if s["status"] == "blocked-by-app"]
    return (folded and all(oracle(s, "letterbox") == "fail" for s in folded)
            and len(blocked) == 1 and oracle(blocked[0], "orientation_lock") == "fail"
            and r["summary"]["exit_code"] == 1)


# ---- third-party apps (release APKs from the projects' own GitHub releases) ----
# These lines say what was observed on this emulator image, nothing more.

def judged(r, name):
    return [s for s in r["steps"] if name in s["oracles"]]


def text_status(step):
    return step["oracles"]["state_continuity"]["evidence"].get("text_status")


THIRD_PARTY = ("T1_fossify_notes", "T2_unitto", "T3_obtainium", "T4_localsend", "T5_markor")

for _d, _name in zip(THIRD_PARTY, ("Fossify Notes", "Unitto", "Obtainium", "LocalSend", "Markor")):
    @claim(_d, "%s (%s): all 22 steps were exercised, no check failed, and the same process was alive after "
           "every step" % (_d.split("_")[0], _name))
    def _(r):
        return (r["summary"]["steps_exercised"] == 22 and r["summary"]["oracle_results"]["fail"] == 0
                and all(oracle(s, "process") == "pass" for s in judged(r, "process")))

    @claim(_d, "%s: the app's bounds equal the display or its window on every step (letterbox check passes "
           "on all 22)" % _d.split("_")[0])
    def _(r):
        return len(steps_where(r, "letterbox", "pass")) == 22


@claim("T1_fossify_notes", "T1: in steps 3, 5, 9 and 10 the screenshot of the white note page counts as "
       "\"nearly blank\" in the bar scan; the letterbox check still passes there because the UI tree has "
       "labelled elements of the app")
def _(r):
    for i in (3, 5, 9, 10):
        ev = r["steps"][i]["oracles"]["letterbox"]["evidence"]
        if not (ev["screenshot_bars"]["nearly_blank"] and ev["labelled_ui_nodes"] > 0
                and r["steps"][i]["oracles"]["letterbox"]["status"] == "pass"):
            return False
    return True


@claim("T1_fossify_notes", "T1: the typed token was read back from the note field (found by its resource id) "
       "after every step where state continuity was judged")
def _(r):
    seed = r["steps"][0]["seed"]
    j = judged(r, "state_continuity")
    return seed["text_ok"] and len(j) == 20 and all(text_status(s) == "pass" for s in j)


@claim("T2_unitto", "T2: the token could not be read back from the calculator field, so state continuity is "
       "cannot-judge on every step (the screenshots show the digits kept; the tool cannot see that)")
def _(r):
    seed = r["steps"][0]["seed"]
    return (not seed["text_ok"] and "could not read it back" in (seed["text_reason"] or "")
            and all(oracle(s, "state_continuity") == "cannot-judge" for s in judged(r, "state_continuity")))


@claim("T3_obtainium", "T3: no text field or list was exposed on the first screen (the app's welcome dialog "
       "is open), so state continuity is cannot-judge on every step")
def _(r):
    seed = r["steps"][0]["seed"]
    return (not seed["text_ok"] and not seed["scroll_ok"]
            and all(oracle(s, "state_continuity") == "cannot-judge" for s in judged(r, "state_continuity")))


@claim("T3_obtainium", "T3: installed with -g, no other app's window had focus after launch")
def _(r):
    return (r["options"].get("grant_permissions") is True
            and not any("another window is on top" in o for o in r["observations"]))


@claim("T4_localsend", "T4: state continuity is cannot-judge on every step; on most steps `uiautomator dump` "
       "itself failed (\"could not get idle state\": the first screen has an animation that never stops)")
def _(r):
    j = judged(r, "state_continuity")
    failed = [s for s in j if "uiautomator dump failed" in s["oracles"]["state_continuity"]["summary"]]
    return all(oracle(s, "state_continuity") == "cannot-judge" for s in j) and len(failed) > len(j) / 2


@claim("T5_markor", "T5: state continuity is cannot-judge on every step (the first screen is the app's "
       "introduction pages)")
def _(r):
    return all(oracle(s, "state_continuity") == "cannot-judge" for s in judged(r, "state_continuity"))


# Subjects that were run once more with a later version of the tool. The
# committed run1/run2 were made with 0.1.0 and are kept as they were.
# The last element lists the differences that are expected: (step index,
# check, status in run 1, status in the re-run).
RECHECKS = [("A_flutter_default", "A", "recheck_0.2.0", "0.2.0", []),
            ("D_flutter_state_lost", "D", "recheck_0.2.0", "0.2.0",
             [(1, "letterbox", "cannot-judge", "pass"), (12, "letterbox", "cannot-judge", "pass")])]


def status_differences(a, b):
    out = []
    for sa, sb in zip(a["steps"], b["steps"]):
        if sa["status"] != sb["status"]:
            out.append((sa["index"], "transition", sa["status"], sb["status"]))
        for name in sorted(set(sa["oracles"]) | set(sb["oracles"])):
            x, y = oracle(sa, name), oracle(sb, name)
            if x != y:
                out.append((sa["index"], name, x, y))
    return out


def signature(rep):
    return [(s["id"], s["status"], sorted((k, v["status"]) for k, v in s["oracles"].items()))
            for s in rep["steps"]]


# ---- one run each on a physical phone (Pixel 8, Android 17), made by the repository owner ----

def load_path(*parts):
    p = os.path.join(ROOT, "examples", *parts, "report.json")
    if not os.path.exists(p):
        return None
    with open(p, encoding="utf-8") as f:
        return json.load(f)


def reasons(r, word):
    return [s["index"] for s in r["steps"] if s["status"] == "not-exercised" and word in (s.get("reason") or "")]


def phone_common(r):
    """What both phone runs have in common: which steps could run at all."""
    return (r["device"]["is_emulator"] is False and r["device"]["model"] == "Pixel 8"
            and r["tool"]["version"] == "0.2.0" and r["options"]["allow_physical"] is True
            and r["summary"]["steps_exercised"] == 11 and r["summary"]["steps_not_exercised"] == 11
            and reasons(r, "device state") == [3, 6, 7, 8, 10, 11]      # no fold states on a slab phone
            and reasons(r, "skipped by --skip") == [13, 14]
            and reasons(r, "task bounds are") == [17]                   # window not resized to the wanted width
            and reasons(r, "rotation") == [19, 20]                      # display did not rotate in freeform
            and r["steps"][16]["status"] == "exercised"
            and r["steps"][16]["observed_after"]["activity"]["state"] == "RESUMED"
            and r["options"]["uninstalled_after_run"] is True)


PHYSICAL = [
    (("P_pixel8_android17", "C_flutter_state_kept"),
     "Pixel 8 (Android 17, version 0.2.0, `--allow-physical --skip density`), subject C: 11 steps exercised and "
     "11 not (6 fold or posture steps: the phone has no fold states; 2 skipped; the narrow freeform resize: the "
     "window stayed wider than asked; 2 rotations in freeform: the display did not turn). No check fails, and "
     "state continuity passes on all 9 steps where it is judged",
     lambda r: phone_common(r) and r["summary"]["oracle_results"] == {"pass": 50, "fail": 0, "cannot_judge": 0}
     and len(steps_where(r, "state_continuity", "pass")) == 9),
    (("P_pixel8_android17", "D_flutter_state_lost"),
     "Pixel 8, subject D: the same 11 steps exercised. State continuity fails on the 8 steps that change the "
     "app's size (1, 2, 4, 5, 9, 12, 15, 18) and passes when a second app takes focus (21); nothing else fails. "
     "On steps 12 and 15 the fail rests on the scroll position alone: the token typed again after step 9 could "
     "not be read back, so the text part is cannot-judge there",
     lambda r: phone_common(r) and steps_where(r, "state_continuity", "fail") == [1, 2, 4, 5, 9, 12, 15, 18]
     and steps_where(r, "state_continuity", "pass") == [21]
     and not any(steps_where(r, n, "fail") for n in ("process", "letterbox", "orientation_lock"))
     and [s["index"] for s in r["steps"] if "state_continuity" in s["oracles"]
          and s["oracles"]["state_continuity"]["evidence"]["text_status"] == "cannot-judge"] == [12, 15]),
]


def main():
    bad = 0
    for parts, text, fn in PHYSICAL:
        rep = load_path(*parts)
        if rep is None:
            continue
        try:
            ok = bool(fn(rep))
        except Exception:
            ok = False
        bad += 0 if ok else 1
        print("- %s: %s" % (text, "holds" if ok else "DOES NOT HOLD"))
    for subject_dir, subject, folder, version, expected in RECHECKS:
        old, new = load(subject_dir, "run1"), load(subject_dir, folder)
        if new is None:
            continue
        ok = (old is not None and new["tool"]["version"] == version and len(old["steps"]) == len(new["steps"])
              and status_differences(old, new) == expected)
        bad += 0 if ok else 1
        if expected:
            what = ("every check on every step gives the same result as in run 1, except the letterbox check "
                    "on steps %s: `cannot-judge` (\"almost one flat colour\") in run 1, `pass` now"
                    % " and ".join(str(e[0]) for e in expected))
        else:
            what = "every check on every step gives the same result as in run 1"
        print("- %s, run once more with version %s (`%s/`): %s: %s"
              % (subject, version, folder, what, "holds" if ok else "DOES NOT HOLD"))
    for subject_dir, text, fn in CHECKS:
        results = []
        for run in ("run1", "run2"):
            rep = load(subject_dir, run)
            if rep is None:
                results.append("missing")
                continue
            try:
                results.append("holds" if fn(rep) else "DOES NOT HOLD")
            except Exception as e:  # a claim that cannot be evaluated does not hold
                results.append("DOES NOT HOLD (%s)" % type(e).__name__)
        if any(x != "holds" for x in results):
            bad += 1
        print("- %s: run 1 %s, run 2 %s" % (text, results[0], results[1]))
    return 1 if bad else 0


if __name__ == "__main__":
    sys.exit(main())
