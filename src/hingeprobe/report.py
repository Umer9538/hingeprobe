"""Builds the JSON report and renders it as Markdown."""

import json
import os
from typing import Dict, List

from . import __version__
from .oracles import CANNOT, FAIL, PASS

SCHEMA_VERSION = "1"

POLICY = {
    "source": "Android Developers Blog, 18 Nov 2026, \"Google Play adaptive quality standards\"",
    "url": "https://developer.android.com/blog/posts/google-play-adaptive-quality-standards",
    "quote": ("Starting April 2027, apps on Google Play will need to meet at least Tier 3 of the Android "
              "adaptive app quality guidelines for foldables. Apps that do not meet this quality bar will no "
              "longer be able to publish or update on Google Play, and may have reduced visibility on the store."),
    "tier3_url": "https://developer.android.com/docs/quality-guidelines/adaptive-app-quality/tier-3",
    "caveat": ("Google has not published how it will judge Tier 3. This report is evidence from running "
               "Google's published test steps on an emulator. It is not a verdict and cannot tell you "
               "whether Google Play will accept the app."),
}

CANNOT_JUDGE = [
    {"test_ids": ["T-Camera_Preview"], "what": "Camera preview orientation and proportions",
     "why": "needs a real camera feed and a person (or a vision model) looking at the picture"},
    {"test_ids": ["T-Media_Projection"], "what": "Media projection / screen sharing",
     "why": "not driven by this tool"},
    {"test_ids": ["T-Keyboard_Input", "T-Mouse_Trackpad_Basic"], "what": "External keyboard, mouse and trackpad",
     "why": "adb key events do not behave like attached input hardware"},
    {"test_ids": ["T-Stylus_Basic", "T-Stylus_Text_Input"], "what": "Stylus input",
     "why": "no stylus events are sent"},
    {"test_ids": ["T-Multi-Window_Focus", "T-Multi-Window_Resources"],
     "what": "Whether the app keeps updating when not focused, and releases / regains camera and microphone",
     "why": "the tool records the lifecycle state while another app has focus, but cannot see app content updating"},
    {"test_ids": [], "what": "Real hinge hardware and manufacturer behaviour",
     "why": "an emulator has no hinge sensor noise, no Samsung / OEM window policies, one density per image"},
    {"test_ids": ["T-Config_State"], "what": "Media playback position and soft-keyboard state",
     "why": "only typed text and list scroll position are checked"},
    {"test_ids": ["T-Config_Orientation"], "what": "Layout overflow, clipped or overlapping content",
     "why": "needs visual review; the screenshots are saved for that"},
    {"test_ids": [], "what": "Screens other than the launch screen",
     "why": "the tool does not navigate; it tests the screen the app opens on"},
]

TEST_ORACLES = {
    "T-Config_Orientation": ["letterbox", "orientation_lock"],
    "T-Config_State": ["state_continuity", "process"],
    "T-Config_Combinations": ["letterbox", "orientation_lock", "state_continuity", "process"],
    "T-Multi-Window_Functionality": ["letterbox", "orientation_lock", "state_continuity", "process"],
    "X-Density_Change": ["letterbox", "orientation_lock", "state_continuity", "process"],
}
TEST_TITLES = {
    "T-Config_Orientation": "Fills the display or window in every orientation and fold state (no letterbox)",
    "T-Config_State": "Keeps state (typed text, scroll position) and the process across rotate / fold / unfold",
    "T-Config_Combinations": "Same checks across combinations (rotate then fold, resize then rotate)",
    "T-Multi-Window_Functionality": "Works in split-screen and freeform windows at several sizes",
    "X-Density_Change": "hingeprobe extra, not a Google test ID: display density change",
}
ORACLE_ORDER = ["process", "recreation", "letterbox", "orientation_lock", "state_continuity"]
ORACLE_TITLES = {"process": "Process", "recreation": "Activity recreated", "letterbox": "Letterbox",
                 "orientation_lock": "Orientation lock", "state_continuity": "State continuity"}


def aggregate_tests(steps: List[Dict]) -> Dict:
    """Roll step-level oracle results up to Google's test IDs.

    Per test ID each relevant oracle gets its own status over the tagged
    steps (fail if any fail, pass if any pass, else cannot-judge). The test
    is `fail` if any oracle failed, `pass` only if every relevant oracle
    passed, and `cannot-judge` if one of them could not be judged at all.
    So an app with no text field cannot get a `pass` for T-Config_State
    just because its process survived.
    """
    out = {}
    for test_id, oracle_names in TEST_ORACLES.items():
        by = {n: {PASS: 0, FAIL: 0, CANNOT: 0} for n in oracle_names}
        fails, not_exercised, used = [], [], []
        for s in steps:
            if test_id not in s["test_ids"]:
                continue
            if s["status"] == "not-exercised":
                not_exercised.append(s["id"])
                continue
            used.append(s["id"])
            for name in oracle_names:
                r = s["oracles"].get(name)
                if not r:
                    continue
                by[name][r["status"]] += 1
                if r["status"] == FAIL:
                    fails.append({"step": s["id"], "oracle": name, "summary": r["summary"]})
        by_oracle = {}
        for name, c in by.items():
            st = FAIL if c[FAIL] else PASS if c[PASS] else CANNOT
            by_oracle[name] = {"status": st, "pass": c[PASS], "fail": c[FAIL], "cannot_judge": c[CANNOT]}
        kinds = [v["status"] for v in by_oracle.values()]
        if not used:
            status = "not-exercised"
        elif FAIL in kinds:
            status = FAIL
        elif all(k == PASS for k in kinds):
            status = PASS
        else:
            status = CANNOT
        out[test_id] = {"title": TEST_TITLES[test_id], "status": status,
                        "pass": sum(c[PASS] for c in by.values()),
                        "fail": sum(c[FAIL] for c in by.values()),
                        "cannot_judge": sum(c[CANNOT] for c in by.values()),
                        "by_oracle": by_oracle, "steps": used,
                        "steps_not_exercised": not_exercised, "failures": fails}
    return out


def summarise(steps: List[Dict], tests: Dict, static: Dict) -> Dict:
    counts = {PASS: 0, FAIL: 0, CANNOT: 0}
    for s in steps:
        for r in s["oracles"].values():
            counts[r["status"]] += 1
    counts[static["status"]] += 1
    fail_tests = [t for t, v in tests.items() if v["status"] == FAIL]
    return {
        "oracle_results": {"pass": counts[PASS], "fail": counts[FAIL], "cannot_judge": counts[CANNOT]},
        "steps_total": len(steps),
        "steps_exercised": sum(1 for s in steps if s["status"] == "exercised"),
        "steps_blocked_by_app": sum(1 for s in steps if s["status"] == "blocked-by-app"),
        "steps_not_exercised": sum(1 for s in steps if s["status"] == "not-exercised"),
        "tests_failed": fail_tests,
        "exit_code": 1 if counts[FAIL] else 0,
    }


def observations(steps: List[Dict], static: Dict, options: Dict) -> List[str]:
    """Things worth a look that are not counted as failures."""
    out = []
    for c in (options or {}).get("compat_overrides") or []:
        out.append("ran with app-compat change %s %sd for this app; results describe that configuration"
                   % (c["change"], c["action"]))
    sws = [(s.get("observed_after") or {}).get("display_sw_dp") for s in steps if s["status"] != "not-exercised"]
    sws = [x for x in sws if x]
    if sws and max(sws) < 600:
        out.append("every step ran on a display under 600dp smallest width (largest seen: sw%ddp). Google's "
                   "Tier 3 page says to test at 600dp and above, so these results describe the app on this "
                   "device and say nothing about a large screen" % max(sws))
    for s in steps[:1]:
        for n in s.get("notes", []):
            if "another window is on top" in n:
                out.append("launch: " + n)
    undrawn = [str(s["index"]) for s in steps
               if ((s.get("observed_after") or {}).get("activity") or {}).get("reported_drawn") is False]
    if undrawn:
        out.append("the app had not drawn a frame (reportedDrawn=false) when observed in steps %s; nothing "
                   "visual could be judged there" % ", ".join(undrawn))
    for s in steps:
        if s["status"] == "blocked-by-app":
            out.append("step %s: %s" % (s["id"], s["reason"]))
    locks = {}
    for s in steps:
        r = s["oracles"].get("orientation_lock")
        if r and r["status"] != FAIL and r["evidence"].get("requested_orientation") and \
                r["summary"].startswith("app requests"):
            locks.setdefault(r["summary"], []).append(s["index"])
    for summary, idx in locks.items():
        out.append("orientation: %s (steps %s)" % (summary, ", ".join(str(i) for i in idx)))
    small = {}
    for s in steps:
        r = s["oracles"].get("letterbox")
        if r and r["status"] == CANNOT and "below the 600dp" in r["summary"]:
            small.setdefault(r["summary"].split(";")[0], []).append(s["index"])
    for summary, idx in small.items():
        out.append("letterbox on a display under 600dp, not counted as a fail: %s (steps %s)"
                   % (summary, ", ".join(str(i) for i in idx)))
    cutout = [str(s["index"]) for s in steps
              if ((s["oracles"].get("letterbox") or {}).get("evidence") or {}).get("cutout_inset_only")]
    if cutout:
        out.append("display cutout: in steps %s the app's bounds are the whole display but the system keeps its "
                   "window out of the cutout area (letterboxReason=DISPLAY_CUTOUT), so a bar is left beside the "
                   "cutout; this is not counted as a letterbox" % ", ".join(cutout))
    recreated = [str(s["index"]) for s in steps
                 if (s["oracles"].get("recreation") or {}).get("evidence", {}).get("recreated")]
    if recreated:
        out.append("the Activity was recreated in steps %s (allowed by Android; check state continuity there)"
                   % ", ".join(recreated))
    woke = [str(s["index"]) for s in steps if any("KEYCODE_WAKEUP" in n for n in s.get("notes", []))]
    if woke:
        out.append("the device slept or locked in steps %s and was woken before observing, so the app also "
                   "went through stop/start there" % ", ".join(woke))
    for n in (static.get("evidence") or {}).get("notes", []):
        if "not in the manifest" in n:
            out.append("static: " + n)
    return out


def build(tool_host: Dict, device: Dict, app: Dict, steps: List[Dict], static: Dict,
          started: str, finished: str, seconds: float, commands: List[Dict], focus_observation=None,
          options=None) -> Dict:
    tests = aggregate_tests(steps)
    return {
        "schema_version": SCHEMA_VERSION,
        "tool": {"name": "hingeprobe", "version": __version__},
        "started_at": started, "finished_at": finished, "duration_seconds": round(seconds, 1),
        "options": options or {},
        "host": tool_host, "device": device, "app": app,
        "policy": POLICY,
        "summary": summarise(steps, tests, static),
        "tests": tests,
        "observations": observations(steps, static, options or {}),
        "static_cross_check": static,
        "multi_window_focus_observation": focus_observation,
        "cannot_judge": CANNOT_JUDGE,
        "steps": steps,
        "command_log": commands,
    }


# ----------------------------------------------------------- markdown ----

_ICON = {PASS: "pass", FAIL: "**FAIL**", CANNOT: "cannot-judge", None: "-", "not-exercised": "not exercised"}


def _cell(step: Dict, name: str) -> str:
    r = step["oracles"].get(name)
    return _ICON[r["status"]] if r else "-"


def _size(v) -> str:
    return "%sx%s" % (v[0], v[1]) if v else "?"


def _bounds(b) -> str:
    return "%dx%d" % (b[2] - b[0], b[3] - b[1]) if b else "?"


def render_markdown(rep: Dict) -> str:
    app, dev, host, summ = rep["app"], rep["device"], rep["host"], rep["summary"]
    L = []
    w = L.append
    w("# hingeprobe report: `%s`" % app["package"])
    w("")
    w("> **Evidence, not a verdict.** %s" % rep["policy"]["caveat"])
    w("")
    o = summ["oracle_results"]
    w("**Result:** %d fail, %d pass, %d cannot-judge across %d steps (%d exercised, %d blocked by the app, "
      "%d not exercised). Exit code %d." % (o["fail"], o["pass"], o["cannot_judge"], summ["steps_total"],
                                          summ["steps_exercised"], summ["steps_blocked_by_app"],
                                          summ["steps_not_exercised"], summ["exit_code"]))
    w("")
    w("## Results by Google Tier 3 test ID")
    w("")
    w("| Test ID | Result | Per check (pass / fail / cannot-judge) | Steps not exercised |")
    w("|---|---|---|---|")
    for tid, t in rep["tests"].items():
        detail = "<br>".join("%s: %s (%d / %d / %d)" % (
            ORACLE_TITLES[n].lower(), _ICON[v["status"]], v["pass"], v["fail"], v["cannot_judge"])
            for n, v in t["by_oracle"].items())
        w("| `%s`<br>%s | %s | %s | %d |" % (
            tid, t["title"], _ICON[t["status"]], detail, len(t["steps_not_exercised"])))
    w("")
    w("A test ID is `pass` only when every check listed for it passed on at least one step and none failed. "
      "`cannot-judge` means at least one of its checks had nothing to look at.")
    w("")
    fails = [(tid, f) for tid, t in rep["tests"].items() for f in t["failures"]]
    seen = set()
    if fails:
        w("### Failures")
        w("")
        for tid, f in fails:
            key = (f["step"], f["oracle"])
            if key in seen:
                continue
            seen.add(key)
            w("- step `%s`, %s: %s" % (f["step"], ORACLE_TITLES[f["oracle"]].lower(), f["summary"]))
        w("")
    if rep.get("observations"):
        w("### Worth a look (not counted as failures)")
        w("")
        for line in rep["observations"]:
            w("- %s" % line)
        w("")
    w("## CANNOT JUDGE")
    w("")
    w("This tool did **not** check the following. A clean report says nothing about them.")
    w("")
    for c in rep["cannot_judge"]:
        ids = (" (" + ", ".join("`%s`" % i for i in c["test_ids"]) + ")") if c["test_ids"] else ""
        w("- **%s**%s: %s." % (c["what"], ids, c["why"]))
    fo = rep.get("multi_window_focus_observation")
    if fo:
        w("")
        w("Observation for `T-Multi-Window_Focus` (not a judgement): with `%s` focused in a second "
          "freeform window, this app's Activity state was `%s`, visible=%s." % (
              fo["top_resumed"], fo["app_state_when_unfocused"], fo["app_visible"]))
    w("")
    w("## Static cross-check (manifest)")
    w("")
    st = rep["static_cross_check"]
    w("%s: %s" % (_ICON[st["status"]], st["summary"]))
    ev = st.get("evidence") or {}
    for n in ev.get("notes", []):
        w("- %s" % n)
    if ev.get("target_sdk") is not None:
        w("- targetSdkVersion %s, read with %s" % (ev["target_sdk"], ev.get("source")))
    w("")
    w("## Steps")
    w("")
    w("| # | Step | Tests | Transition | Device after | App bounds | Process | Recreated | Letterbox | "
      "Orientation lock | State continuity |")
    w("|---|---|---|---|---|---|---|---|---|---|---|")
    for s in rep["steps"]:
        a = s.get("observed_after") or {}
        act = a.get("activity") or {}
        dev_after = "%s, %s, rot %s" % ((a.get("device_state") or {}).get("name") or "?",
                                        _size(a.get("display_size")), a.get("display_rotation"))
        trans = {"exercised": "verified", "blocked-by-app": "**blocked by app**",
                 "not-exercised": "not exercised"}[s["status"]]
        rec = s["oracles"].get("recreation")
        rec_cell = "-"
        if rec:
            rc = rec["evidence"].get("recreated")
            rec_cell = "no" if rc is False else ("yes" if rc else "cannot-judge")
        w("| %d | %s | %s | %s | %s | %s %s | %s | %s | %s | %s | %s |" % (
            s["index"], s["title"], ", ".join(i.replace("T-", "") for i in s["test_ids"]), trans, dev_after,
            _bounds(act.get("bounds")), act.get("windowing_mode") or "",
            _cell(s, "process"), rec_cell, _cell(s, "letterbox"), _cell(s, "orientation_lock"),
            _cell(s, "state_continuity")))
    w("")
    w("## Device and tools")
    w("")
    w("- hingeprobe %s, Python %s, %s" % (rep["tool"]["version"], host["python"], host["os"]))
    w("- adb %s, emulator %s, aapt2 from build-tools %s" % (host["adb_version"], host["emulator_version"], host["aapt2"]))
    w("- device `%s`: %s, Android %s (API %s), %s" % (
        dev["serial"], dev["model"], dev["android_release"], dev["sdk"], dev["fingerprint"]))
    if dev.get("is_emulator"):
        w("- AVD `%s`, device profile `%s`, image `%s`" % (dev.get("avd_name"), dev.get("avd_device_profile"),
                                                      dev.get("system_image")))
    else:
        w("- **physical device** (run with --allow-physical)")
    w("- device states: %s" % (", ".join("%s=%s" % kv for kv in dev.get("device_states", {}).items()) or "none reported"))
    apk = app.get("apk")
    if apk:
        w("- APK `%s`, %d bytes, sha256 `%s`" % (apk["file"], apk["bytes"], apk["sha256"]))
    w("- activity `%s`, version %s" % (app.get("activity"), app.get("version_name")))
    w("- run started %s, took %s s" % (rep["started_at"], rep["duration_seconds"]))
    w("")
    w("## Step details")
    for s in rep["steps"]:
        w("")
        w("### %d. %s" % (s["index"], s["title"]))
        w("")
        w("- tests: %s" % ", ".join("`%s`" % i for i in s["test_ids"]))
        w("- expected transition: %s" % s["expected_transition"])
        for c in s["commands"]:
            w("- command: `%s`" % c)
        w("- transition: **%s**%s" % (s["status"], (" (" + s["reason"] + ")") if s.get("reason") else ""))
        if s.get("verification"):
            w("- device check: %s" % s["verification"])
        if s.get("seed"):
            sd = s["seed"]
            w("- seeding: text %s; scroll %s" % (
                "typed `%s` and read it back" % sd["token"] if sd.get("text_ok") else "not possible (%s)" % sd.get("text_reason"),
                "scrolled the list" if sd.get("scroll_ok") else "not possible (%s)" % sd.get("scroll_reason")))
        for name in ORACLE_ORDER:
            r = s["oracles"].get(name)
            if r:
                w("- %s: %s, %s" % (ORACLE_TITLES[name].lower(), _ICON[r["status"]], r["summary"]))
                if name == "state_continuity":
                    e = r["evidence"]
                    w("  - typed text: %s (%s); scroll: %s (%s)" % (
                        e.get("text_status"), e.get("text"), e.get("scroll_status"), e.get("scroll")))
        for n in s.get("notes", []):
            w("- note: %s" % n)
        ev = s.get("evidence") or {}
        if ev:
            w("- evidence: " + ", ".join("[%s](%s)" % (k, v) for k, v in sorted(ev.items())))
    w("")
    w("## Policy text this report refers to")
    w("")
    w("> %s" % rep["policy"]["quote"])
    w("")
    w("%s ([link](%s)). Tier 3 checklist: %s" % (rep["policy"]["source"], rep["policy"]["url"], rep["policy"]["tier3_url"]))
    w("")
    return "\n".join(L)


def write(rep: Dict, out_dir: str) -> Dict:
    jp = os.path.join(out_dir, "report.json")
    mp = os.path.join(out_dir, "report.md")
    with open(jp, "w", encoding="utf-8") as f:
        json.dump(rep, f, indent=1, sort_keys=False)
        f.write("\n")
    with open(mp, "w", encoding="utf-8") as f:
        f.write(render_markdown(rep))
    return {"json": jp, "markdown": mp}
