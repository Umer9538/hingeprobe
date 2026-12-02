"""Oracles. Each one is a pure function over observed snapshots and returns

    {"status": "pass" | "fail" | "cannot-judge", "summary": str, "evidence": {...}}

A snapshot is the dict built by runner.Runner.snapshot(); only plain values
are read here, so the oracles can be unit-tested with recorded data.
"""

from typing import Dict, List, Optional

from . import parsers
from .manifest import ADAPTIVE_CONFIG_CHANGES, FIXED_MANIFEST_ORIENTATIONS

PASS, FAIL, CANNOT = "pass", "fail", "cannot-judge"
LARGE_SCREEN_SW_DP = 600  # Google tests Tier 3 on displays with sw >= 600dp


def result(status: str, summary: str, **evidence) -> Dict:
    return {"status": status, "summary": summary, "evidence": evidence}


def _area(r) -> int:
    return max(0, r[2] - r[0]) * max(0, r[3] - r[1])


def _size(r):
    return (r[2] - r[0], r[3] - r[1])


def _same(a, b, tol: int = 2) -> bool:
    return all(abs(x - y) <= tol for x, y in zip(a, b))


def display_sw_dp(snap: Dict) -> Optional[float]:
    d = snap.get("display") or {}
    if d.get("cur") and d.get("density"):
        return parsers.smallest_width_dp(tuple(d["cur"]), d["density"])
    return None


def container_bounds(snap: Dict):
    """The rectangle the app is expected to fill: its task when the system
    reports one, else the whole display."""
    task = snap.get("task")
    if task and task.get("bounds"):
        return tuple(task["bounds"])
    d = snap.get("display") or {}
    if d.get("cur"):
        return (0, 0, d["cur"][0], d["cur"][1])
    return None


# ------------------------------------------------------------------ (a) ----

def process_oracle(before: Dict, after: Dict, log: Dict) -> Dict:
    """Same process before and after, and no crash or ANR in between."""
    ev = {"pid_before": before.get("pid"), "pid_after": after.get("pid"),
          "crashes": log.get("crashes", []), "anrs": log.get("anrs", []),
          "proc_deaths": log.get("proc_deaths", []), "proc_starts": log.get("proc_starts", []),
          "kills": log.get("kills", [])}
    if ev["crashes"]:
        return result(FAIL, "crash logged during this step", **ev)
    if ev["anrs"]:
        return result(FAIL, "ANR logged during this step", **ev)
    if before.get("pid") is None:
        return result(CANNOT, "process was not running before the step", **ev)
    if after.get("pid") is None:
        return result(FAIL, "process is gone after the step", **ev)
    if before["pid"] != after["pid"]:
        return result(FAIL, "process restarted (pid %s -> %s)" % (before["pid"], after["pid"]), **ev)
    if ev["proc_deaths"] or ev["proc_starts"]:
        return result(FAIL, "process death/start logged during this step", **ev)
    if log.get("lines") == 0:
        # The pid is evidence on its own, but say that the log half is missing.
        return result(PASS, "same process (pid %s); logcat returned no lines for this step, so crash and ANR "
                      "records could not be checked" % after["pid"], **ev)
    return result(PASS, "same process (pid %s), no crash or ANR logged" % after["pid"], **ev)


# ------------------------------------------------------------------ (b) ----

def recreation_oracle(before: Dict, after: Dict, log: Dict) -> Dict:
    """Was the Activity destroyed and created again?

    Recreation is allowed by Android, so it is never a fail on its own; the
    state-continuity oracle decides whether it cost the user anything."""
    a0, a1 = before.get("activity"), after.get("activity")
    events = log.get("recreate_events", [])
    ev = {"record_before": a0 and a0.get("record_id"), "record_after": a1 and a1.get("record_id"),
          "events": events, "recreated": None}
    if not a0 or not a1:
        return result(CANNOT, "no ActivityRecord for the app in dumpsys activity", **ev)
    if events:
        ev["recreated"] = True
        tags = sorted({e["tag"] for e in events})
        return result(CANNOT, "Activity was recreated (%s); allowed by Android, see state continuity"
                      % ", ".join(tags), **ev)
    if a0["record_id"] != a1["record_id"]:
        ev["recreated"] = True
        return result(CANNOT, "a different ActivityRecord is on top after the step", **ev)
    ev["recreated"] = False
    return result(PASS, "Activity was not recreated (same ActivityRecord, no create/relaunch events)", **ev)


# ------------------------------------------------------------------ (c) ----

def _small_display_note(sw: float) -> str:
    return ("; this display is sw%ddp, below the 600dp where Tier 3 is tested and where Android still "
            "honours these restrictions, so it is reported but not counted as a fail (use --strict to count it)"
            % sw)


def letterbox_oracle(after: Dict, strict: bool = False) -> Dict:
    """Does the app fill the area the system gave it?"""
    act = after.get("activity")
    cont = container_bounds(after)
    bars = (after.get("screenshot") or {}).get("bars")
    ev = {"activity_bounds": act and act.get("bounds"), "container_bounds": cont,
          "window_frame": (after.get("window") or {}).get("frame"),
          "display": (after.get("display") or {}).get("cur"),
          "windowing_mode": act and act.get("windowing_mode"),
          "bounds_letterboxed_flag": act and act.get("bounds_letterboxed"),
          "letterbox_reason": act and act.get("letterbox_reason"),
          "size_compat_flag": act and act.get("size_compat"),
          "screenshot_bars": bars}
    if not act or not act.get("bounds") or not cont:
        return result(CANNOT, "no bounds for the app in dumpsys", **ev)
    if act.get("windowing_mode") != "fullscreen" and not (after.get("task") or {}).get("bounds"):
        # In a window the app is compared with its task. Without task bounds
        # the only thing left is the display, and a window is always smaller
        # than that.
        return result(CANNOT, "the app is in a %s window and `am stack list` gave no bounds for its task, "
                      "so there is nothing to compare the app bounds with" % act.get("windowing_mode"), **ev)
    if act.get("state") != "RESUMED" and not act.get("visible"):
        return result(CANNOT, "app is not visible (state %s)" % act.get("state"), **ev)
    ev["reported_drawn"] = act.get("reported_drawn")
    if act.get("reported_drawn") is False:
        return result(CANNOT, "the app has not drawn a frame yet (reportedDrawn=false%s), so there is nothing "
                      "on screen to judge" % (", splash screen still showing"
                                              if act.get("starting_window_shown") else ""), **ev)
    ab = tuple(act["bounds"])
    aw, ah = _size(ab)
    cw, ch = _size(cont)
    ev["fill_ratio"] = round(_area(ab) / float(_area(cont)), 4) if _area(cont) else None
    if act.get("size_compat"):
        return result(FAIL, "app runs in size-compatibility mode", **ev)
    # areBoundsLetterboxed is also set when the bounds are the full display
    # and the app's window is only kept out of the camera cutout
    # (letterboxReason=DISPLAY_CUTOUT; seen on Android 13 and 17 in
    # landscape). That is the app's cutout mode, not the orientation,
    # aspect-ratio or resizability letterbox this check is about.
    cutout_only = _same((aw, ah), (cw, ch)) and act.get("letterbox_reason") == "DISPLAY_CUTOUT"
    ev["cutout_inset_only"] = cutout_only
    if (act.get("bounds_letterboxed") and not cutout_only) or not _same((aw, ah), (cw, ch)):
        if aw < cw - 2 and ah >= ch - 2:
            kind = "pillarboxed (bars left/right)"
        elif ah < ch - 2 and aw >= cw - 2:
            kind = "letterboxed (bars top/bottom)"
        else:
            kind = "letterboxed"
        msg = "%s: app bounds %dx%d inside %dx%d" % (kind, aw, ah, cw, ch)
        if act.get("letterbox_reason"):
            msg += " (system reason: %s)" % act["letterbox_reason"]
        sw = display_sw_dp(after)
        ev["display_sw_dp"] = sw and round(sw, 1)
        if sw is not None and sw < LARGE_SCREEN_SW_DP and not strict \
                and act.get("windowing_mode") == "fullscreen":
            return result(CANNOT, msg + _small_display_note(sw), **ev)
        return result(FAIL, msg, **ev)
    frame = ev["window_frame"]
    if frame and not cutout_only and (_size(frame)[0] < aw - 2 or _size(frame)[1] < ah - 2):
        # Only a window that is smaller than the Activity counts. A larger
        # frame is normal: the system extends edge-to-edge windows.
        fw, fh = _size(frame)
        return result(FAIL, "main window %dx%d is smaller than the Activity bounds %dx%d"
                      % (fw, fh, aw, ah), **ev)
    if bars and act.get("windowing_mode") == "fullscreen":
        # A picture that is almost one colour can be an app that shows
        # nothing, or a plain screen with little on it (a notes app with one
        # line of text). When the UI tree has labelled nodes of the app, it
        # is showing something, and the flat picture is not held against it.
        labelled = sum(1 for n in (after.get("ui_nodes") or []) if n.get("text") or n.get("desc"))
        ev["labelled_ui_nodes"] = labelled if after.get("ui_nodes") is not None else None
        if (bars.get("blank") or bars.get("nearly_blank")) and not labelled:
            return result(CANNOT, "bounds fill the display but the screenshot is (almost) one flat colour "
                          "and the UI tree shows no labelled element of the app; the app may not be "
                          "showing anything", **ev)
        if bars.get("pillarbox_suspected") or bars.get("letterbox_suspected"):
            return result(CANNOT, "bounds fill the display, but the screenshot shows matching uniform "
                          "bars on opposite edges; this can be an in-app letterbox or simply a plain "
                          "background", **ev)
    return result(PASS, "app bounds %dx%d fill the %s%s" % (
        aw, ah, "display" if act.get("windowing_mode") == "fullscreen" else "window",
        "; the system keeps the window out of the display cutout (letterboxReason=DISPLAY_CUTOUT), "
        "which is not counted as a letterbox" if cutout_only else ""), **ev)


# ------------------------------------------------------------------ (d) ----

def orientation_oracle(before: Dict, after: Dict, step: Dict, manifest_orientation: Optional[str] = None,
                       strict: bool = False) -> Dict:
    """Runtime orientation lock: the display turned but the app did not."""
    act = after.get("activity")
    disp = after.get("display") or {}
    req = act and act.get("requested_orientation")
    fixed = parsers.is_fixed_orientation(req)
    sw = display_sw_dp(after)
    ev = {"requested_orientation": req, "override_orientation": act and act.get("override_orientation"),
          "manifest_screenOrientation": manifest_orientation,
          "display_rotation_before": (before.get("display") or {}).get("rotation"),
          "display_rotation_after": disp.get("rotation"),
          "display": disp.get("cur"), "display_sw_dp": sw and round(sw, 1),
          "activity_bounds": act and act.get("bounds"),
          "config_orientation": act and act.get("config_orientation"),
          "rotation_commanded": step.get("kind") == "rotate",
          "rotation_happened": step.get("verified")}
    if not act or not disp.get("cur"):
        return result(CANNOT, "no ActivityRecord or display info", **ev)
    # "Set in code" is only said when the manifest was read and declares no
    # orientation for this Activity. With no manifest (package-name target)
    # the origin of the lock is unknown.
    in_code = fixed and manifest_orientation == "unspecified"
    where = " set at runtime, not in the manifest" if in_code else ""
    ev["lock_set_in_code"] = bool(in_code) if (manifest_orientation is not None or not fixed) else None
    small = sw is not None and sw < LARGE_SCREEN_SW_DP
    if step.get("kind") == "rotate" and not step.get("verified"):
        if fixed:
            msg = ("display did not rotate while the app requests %s%s" % (req, where))
            if small and not strict:
                return result(CANNOT, msg + _small_display_note(sw), **ev)
            return result(FAIL, msg, **ev)
        return result(CANNOT, "display did not rotate and the app requests no fixed orientation", **ev)
    cont = container_bounds(after)
    dw, dh = disp["cur"]
    ab = act.get("bounds")
    if ab and cont and act.get("windowing_mode") == "fullscreen":
        aw, ah = _size(ab)
        display_land = dw > dh
        app_land = aw > ah
        reason = act.get("letterbox_reason")
        ev["letterbox_reason"] = reason
        by_orientation = (display_land != app_land) or reason == "FIXED_ORIENTATION"
        if not _same((aw, ah), _size(cont)) and by_orientation:
            msg = "display is %dx%d but the app stays %dx%d" % (dw, dh, aw, ah)
            if fixed:
                msg += " and requests %s%s" % (req, where)
            if small and not strict:
                return result(CANNOT, msg + _small_display_note(sw), **ev)
            return result(FAIL, msg, **ev)
    if fixed:
        return result(PASS, "app requests %s%s; no visible effect in this state, the app fills its "
                      "area" % (req, where), **ev)
    return result(PASS, "no orientation lock: app follows the display", **ev)


# ------------------------------------------------------------------ (e) ----

def continuity_oracle(seed: Dict, after_nodes: Optional[List[Dict]]) -> Dict:
    """Typed text and scroll position survive the transition.

    `seed` describes what was put into the app before the step:
      token       text typed into the first editable field, or None
      text_ok     True when the token was read back before the step
      top_labels  labels visible in the list before any scrolling
      visible     labels visible just before this step (after scrolling)
      anchors     visible minus top_labels: items that only show when the
                  list is scrolled away from the top

    Scroll verdict: pass when an anchor is still visible; fail when no anchor
    is visible but an item that had been scrolled out (top_labels minus
    visible) is back; cannot-judge otherwise.
    """
    ev = {"token": seed.get("token"), "text": None, "scroll": None,
          "anchors_before": (seed.get("anchors") or [])[:8]}
    if after_nodes is None:
        return result(CANNOT, "uiautomator dump failed after the step", **ev)

    # typed text
    if not seed.get("token") or not seed.get("text_ok"):
        text_status = CANNOT
        ev["text"] = seed.get("text_reason") or "no editable field was found through accessibility"
    else:
        token = seed["token"]
        fields = parsers.editable_nodes(after_nodes)
        rid = seed.get("field_rid") or ""
        same = [f for f in fields if rid and f.get("rid") == rid]
        ev["fields_before"], ev["fields_after"] = seed.get("field_count"), len(fields)
        if parsers.field_with(after_nodes, token) is not None:
            text_status, ev["text"] = PASS, "typed text is still in a text field"
        elif not fields:
            text_status, ev["text"] = CANNOT, "typed text and the field are both absent after the step"
        elif same:
            text_status = FAIL
            ev["text"] = "typed text is gone; the field now reads %r" % same[0]["text"]
        elif rid:
            # the field had a resource id and no field with that id is in the tree now
            text_status = CANNOT
            ev["text"] = ("the field that was typed into (%s) is not in the UI tree after the step; "
                          "it may be off screen or covered" % rid)
        elif len(fields) < (seed.get("field_count") or 1):
            # Fields carry no id here (Flutter, React Native). With fewer
            # fields in the tree than before, the one that was typed into may
            # simply be scrolled out or covered, so an empty neighbour is not
            # evidence that the text was lost.
            text_status = CANNOT
            ev["text"] = ("only %d of the %d text fields seen before are in the UI tree after the step; the "
                          "one that was typed into may be off screen or covered" % (len(fields), seed["field_count"]))
        else:
            text_status = FAIL
            ev["text"] = "typed text is gone; the field now reads %r" % fields[0]["text"]
        if text_status != PASS and token in parsers.all_text(after_nodes):
            ev["text"] += "; the token is still shown elsewhere on screen, outside any text field"

    # scroll position
    anchors = seed.get("anchors") or []
    if not anchors or not seed.get("scroll_ok"):
        scroll_status = CANNOT
        ev["scroll"] = seed.get("scroll_reason") or "no scrollable list with readable items was found"
    else:
        now = parsers.scroll_labels(after_nodes)
        ev["visible_after"] = now[:8]
        before = seed.get("visible") or anchors
        top_only = [x for x in (seed.get("top_labels") or []) if x not in before]
        if any(a in now for a in anchors):
            scroll_status, ev["scroll"] = PASS, "items seen before the step are still visible"
        elif any(t in now for t in top_only):
            scroll_status, ev["scroll"] = FAIL, "list is back at the top"
        else:
            scroll_status, ev["scroll"] = CANNOT, "none of the earlier items is visible; position unknown"

    ev["text_status"], ev["scroll_status"] = text_status, scroll_status
    statuses = (text_status, scroll_status)
    if FAIL in statuses:
        lost = [n for n, s in (("typed text", text_status), ("scroll position", scroll_status)) if s == FAIL]
        return result(FAIL, "state lost: " + " and ".join(lost), **ev)
    if PASS in statuses:
        kept = [n for n, s in (("typed text", text_status), ("scroll position", scroll_status)) if s == PASS]
        return result(PASS, "kept: " + " and ".join(kept), **ev)
    return result(CANNOT, "no accessible text field or list to seed, so state cannot be checked", **ev)


# ------------------------------------------------------------------ (f) ----

def _launcher_note(act: Dict, notes: List[str]) -> None:
    short = act["name"].split(".")[-1]
    declared = act.get("configChanges") or []
    missing = [c for c in ADAPTIVE_CONFIG_CHANGES if c not in declared]
    if missing:
        notes.append("%s does not handle configChanges %s, so the system recreates it when "
                     "those change" % (short, ", ".join(missing)))
    else:
        notes.append("%s handles all of %s itself (no recreation on fold/rotate/resize)"
                     % (short, ", ".join(ADAPTIVE_CONFIG_CHANGES)))


def static_oracle(manifest: Optional[Dict], runtime_orientations: Optional[List[str]] = None,
                  runtime_in_code: Optional[List[str]] = None) -> Dict:
    """Manifest cross-check. Never a fail on its own: what a declared
    restriction does depends on targetSdk and the OS, which the dynamic
    steps observe directly.

    `runtime_orientations` are the requestedOrientation values seen while
    the launcher Activity itself was on top. `runtime_in_code`, when given,
    replaces that guess: it lists the fixed requests seen on an Activity
    whose own manifest entry declares no orientation."""
    if not manifest:
        return result(CANNOT, "no APK was given, so the manifest was not read "
                      "(run with an APK path to enable this check)")
    findings, notes = [], []
    app = manifest.get("application") or {}
    if app.get("resizeableActivity") is False:
        findings.append("application sets resizeableActivity=false")
    for k in ("maxAspectRatio", "minAspectRatio"):
        if app.get(k) is not None:
            findings.append("application sets %s=%s" % (k, app[k]))
    for name, value in (manifest.get("properties") or {}).items():
        findings.append("declares %s=%s" % (name, value))
    by_name = {a["name"]: a for a in manifest.get("activities", [])}
    noted = set()
    for act in manifest.get("activities", []):
        if act.get("alias_of"):
            # An activity-alias has no attributes of its own for these; the
            # target Activity's apply. A launcher alias makes its target the
            # launcher (apps with selectable icons declare many of them).
            target = by_name.get(act["alias_of"])
            if target is not None and act.get("launcher") and not target.get("launcher"):
                target = dict(target, launcher=True)
                if target["name"] not in noted:
                    noted.add(target["name"])
                    _launcher_note(target, notes)
            continue
        short = act["name"].split(".")[-1]
        if act.get("screenOrientation") in FIXED_MANIFEST_ORIENTATIONS:
            findings.append("%s sets screenOrientation=%s" % (short, act["screenOrientation"]))
        if act.get("resizeableActivity") is False:
            findings.append("%s sets resizeableActivity=false" % short)
        for k in ("maxAspectRatio", "minAspectRatio"):
            if act.get(k) is not None:
                findings.append("%s sets %s=%s" % (short, k, act[k]))
        if act.get("launcher") and act["name"] not in noted:
            noted.add(act["name"])
            _launcher_note(act, notes)
    launcher = [by_name.get(a.get("alias_of") or "", a) for a in manifest.get("activities", []) if a.get("launcher")]
    man_orient = launcher[0].get("screenOrientation") if launcher else None
    if runtime_in_code is not None:
        runtime_fixed = sorted({o for o in runtime_in_code if parsers.is_fixed_orientation(o)})
        undeclared = True
    else:
        runtime_fixed = sorted({o for o in (runtime_orientations or []) if parsers.is_fixed_orientation(o)})
        undeclared = bool(launcher) and man_orient in (None, "unspecified")
    if runtime_fixed and undeclared:
        notes.append("runtime orientation request %s is not in the manifest (set in code); a "
                     "manifest-only check would not see it" % ", ".join(runtime_fixed))
    ev = {"source": manifest.get("source"), "target_sdk": manifest.get("target_sdk"),
          "restrictions": findings, "notes": notes,
          "launcher_activity": launcher[0] if launcher else None}
    if findings:
        return result(CANNOT, "manifest declares restrictions: " + "; ".join(findings)
                      + ". Whether they bite depends on targetSdk and OS version; see the dynamic steps", **ev)
    return result(PASS, "manifest declares no orientation, resizability or aspect-ratio restriction", **ev)


def worst(statuses: List[str]) -> str:
    if FAIL in statuses:
        return FAIL
    if PASS in statuses and CANNOT not in statuses:
        return PASS
    if PASS in statuses:
        return PASS
    return CANNOT
