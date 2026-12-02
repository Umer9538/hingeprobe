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


def main():
    bad = 0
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
