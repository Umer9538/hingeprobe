"""Pure parsers for adb / dumpsys / uiautomator / logcat output.

Nothing in this module talks to a device. Each function takes the text a
command printed and returns plain dicts, so it can be unit-tested against
recorded output (see tests/fixtures).
"""

import re
import xml.etree.ElementTree as ET
from typing import Dict, List, Optional, Tuple

Rect = Tuple[int, int, int, int]  # left, top, right, bottom

ROTATIONS = {"ROTATION_0": 0, "ROTATION_90": 1, "ROTATION_180": 2, "ROTATION_270": 3}


def _int_pair(m) -> Tuple[int, int]:
    return int(m.group(1)), int(m.group(2))


# ---------------------------------------------------------------- wm ----

def parse_wm_size(text: str) -> Dict:
    """`wm size` -> {"physical": (w, h), "override": (w, h) or None}."""
    out = {"physical": None, "override": None}
    m = re.search(r"Physical size:\s*(\d+)x(\d+)", text)
    if m:
        out["physical"] = _int_pair(m)
    m = re.search(r"Override size:\s*(\d+)x(\d+)", text)
    if m:
        out["override"] = _int_pair(m)
    return out


def parse_wm_density(text: str) -> Dict:
    """`wm density` -> {"physical": int, "override": int or None}."""
    out = {"physical": None, "override": None}
    m = re.search(r"Physical density:\s*(\d+)", text)
    if m:
        out["physical"] = int(m.group(1))
    m = re.search(r"Override density:\s*(\d+)", text)
    if m:
        out["override"] = int(m.group(1))
    return out


# ------------------------------------------------------ device_state ----

def parse_device_states(text: str) -> Dict[int, str]:
    """`cmd device_state print-states` -> {0: "CLOSED", ...}."""
    return {int(i): n for i, n in re.findall(r"DeviceState\{identifier=(\d+), name='([^']+)'", text)}


def parse_device_state(text: str) -> Optional[int]:
    """`cmd device_state print-state` -> current state id, or None."""
    m = re.search(r"^\s*(\d+)\s*$", text, re.M)
    if m:
        return int(m.group(1))
    m = re.search(r"identifier=(\d+)", text)
    return int(m.group(1)) if m else None


# ----------------------------------------------------------- display ----

def parse_display(text: str) -> Dict:
    """`dumpsys window displays` -> the default display's size and rotation.

    `cur` is the logical size after rotation; `init` is the natural size of
    the panel that is active right now (it changes when a foldable folds).
    `density` is the density in effect (the override when one is set).
    """
    # Only look at display 0. Later displays start with "Display: mDisplayId=N".
    parts = re.split(r"(?m)^\s*Display: mDisplayId=", text)
    block = text
    for p in parts[1:]:
        if p.startswith("0"):
            block = p
            break
    out = {"init": None, "cur": None, "app": None, "density": None, "rotation": None,
           "user_rotation_mode": None, "user_rotation": None}
    m = re.search(r"init=(\d+)x(\d+)\s+(\d+)dpi", block)
    if m:
        out["init"] = (int(m.group(1)), int(m.group(2)))
        out["density"] = int(m.group(3))
    m = re.search(r"\bbase=(\d+)x(\d+)\s+(\d+)dpi", block)
    if m:
        # present when `wm size` or `wm density` overrides are active
        out["density"] = int(m.group(3))
    m = re.search(r"\bcur=(\d+)x(\d+)", block)
    if m:
        out["cur"] = _int_pair(m)
    m = re.search(r"\bapp=(\d+)x(\d+)", block)
    if m:
        out["app"] = _int_pair(m)
    m = re.search(r"mCurrentRotation=(ROTATION_\d+)", block)
    if m:
        out["rotation"] = ROTATIONS.get(m.group(1))
    m = re.search(r"mUserRotationMode=(\w+)\s+mUserRotation=(ROTATION_\d+)", block)
    if m:
        out["user_rotation_mode"] = m.group(1)
        out["user_rotation"] = ROTATIONS.get(m.group(2))
    return out


def smallest_width_dp(size: Tuple[int, int], density: int) -> float:
    return min(size) * 160.0 / density


# ---------------------------------------------------------- activity ----

_RECT = r"Rect\((-?\d+), (-?\d+) - (-?\d+), (-?\d+)\)"


def _rect(m, base=1) -> Rect:
    return tuple(int(m.group(base + i)) for i in range(4))


def _find_rect(name: str, text: str) -> Optional[Rect]:
    m = re.search(name + "=" + _RECT, text)
    return _rect(m) if m else None


def activity_blocks(text: str) -> List[str]:
    """Split `dumpsys activity activities` into one text block per
    ActivityRecord ("* Hist" entry), top-most first within each task."""
    blocks, cur = [], None
    for line in text.splitlines():
        s = line.strip()
        if s.startswith("* Hist"):
            if cur is not None:
                blocks.append("\n".join(cur))
            cur = [line]
        elif cur is not None:
            if s.startswith("* Task{") or s.startswith("ResumedActivity:") or s.startswith("Display #"):
                blocks.append("\n".join(cur))
                cur = None
            else:
                cur.append(line)
    if cur is not None:
        blocks.append("\n".join(cur))
    return blocks


def parse_activity(text: str, package: str) -> Optional[Dict]:
    """Top ActivityRecord of `package` in `dumpsys activity activities`.

    Returns None when the package has no activity. Prefers a RESUMED record,
    then the first one listed.
    """
    found = []
    for block in activity_blocks(text):
        head = block.splitlines()[0]
        # Android 13 prints "ActivityRecord{id u0 pkg/.Cls} t12}", Android 17
        # "ActivityRecord{id u0 pkg/.Cls t12}": the brace after the class is optional.
        m = re.search(r"ActivityRecord\{(\w+) u(\d+) ([^\s/]+)/([^\s}]+)\}? t(-?\d+)\}", head)
        if not m or m.group(3) != package:
            continue
        rec = {
            "record_id": m.group(1),
            "component": m.group(3) + "/" + m.group(4),
            "task_id": int(m.group(5)),
            "raw": block,
        }
        pm = re.search(r"app=ProcessRecord\{\w+ (\d+):", block)
        rec["pid"] = int(pm.group(1)) if pm else None
        sm = re.search(r"^\s*state=(\w+)", block, re.M)
        rec["state"] = sm.group(1) if sm else None
        vm = re.search(r"mVisibleRequested=(\w+) mVisible=(\w+)", block)
        rec["visible"] = (vm.group(2) == "true") if vm else None
        dm = re.search(r"\breportedDrawn=(true|false)", block)
        rec["reported_drawn"] = (dm.group(1) == "true") if dm else None
        rec["starting_window_shown"] = bool(re.search(r"startingWindow=Window\{.*startingDisplayed=true", block))
        cm = re.search(r"^\s*CurrentConfiguration=\{(.*)$", block, re.M)
        cfg = cm.group(1) if cm else ""
        rec["bounds"] = _find_rect("mBounds", cfg)
        rec["app_bounds"] = _find_rect("mAppBounds", cfg)
        rec["max_bounds"] = _find_rect("mMaxBounds", cfg)
        wm = re.search(r"mWindowingMode=([\w-]+)", cfg)
        rec["windowing_mode"] = wm.group(1) if wm else None
        dm = re.search(r"mDisplayRotation=(ROTATION_\d+)", cfg)
        rec["display_rotation"] = ROTATIONS.get(dm.group(1)) if dm else None
        qm = re.search(r"\bsw(\d+)dp w(\d+)dp h(\d+)dp (\d+)dpi", cfg)
        if qm:
            rec["sw_dp"], rec["w_dp"], rec["h_dp"], rec["density"] = (int(qm.group(i)) for i in range(1, 5))
        else:
            rec["sw_dp"] = rec["w_dp"] = rec["h_dp"] = rec["density"] = None
        om = re.search(r"\b(port|land)\b", cfg)
        rec["config_orientation"] = om.group(1) if om else None
        for key, name in (("requestedOrientation", "requested_orientation"),
                          ("overrideOrientation", "override_orientation"),
                          ("resizeMode", "resize_mode"),
                          ("supportsSizeChanges", "supports_size_changes")):
            km = re.search(r"^\s*%s=(\S+)" % key, block, re.M)
            rec[name] = km.group(1) if km else None
        km = re.search(r"^\s*configChanges=0x([0-9a-fA-F]+)", block, re.M)
        rec["config_changes"] = int(km.group(1), 16) if km else None
        for key, name in (("areBoundsLetterboxed", "bounds_letterboxed"),
                          ("isLetterboxRunning", "letterbox_running"),
                          ("mInSizeCompatModeForBounds", "size_compat"),
                          ("isFixedOrientationLetterboxAllowed", "fixed_orientation_letterbox_allowed")):
            km = re.search(r"\b%s=(true|false)" % key, block)
            rec[name] = (km.group(1) == "true") if km else None
        km = re.search(r"letterboxReason=(\w+)", block)
        rec["letterbox_reason"] = km.group(1) if km else None
        found.append(rec)
    if not found:
        return None
    for rec in found:
        if rec["state"] == "RESUMED":
            return rec
    return found[0]


def parse_resumed(text: str) -> Dict:
    """Which activities the system reports as resumed / focused."""
    out = {"top_resumed": None, "resumed": [], "focused_app": None}
    m = re.search(r"topResumedActivity=ActivityRecord\{\w+ u\d+ ([^\s}]+)\}? t-?\d+\}", text)
    if m:
        out["top_resumed"] = m.group(1)
    out["resumed"] = re.findall(r"(?m)^\s*ResumedActivity: ?ActivityRecord\{\w+ u\d+ ([^\s}]+)\}? t-?\d+\}", text)
    if out["resumed"]:
        # the display-level "ResumedActivity:" line names the focused app
        out["top_resumed"] = out["resumed"][-1]
    m = re.search(r"mFocusedApp=ActivityRecord\{\w+ u\d+ ([^\s}]+)\}? t-?\d+\}", text)
    if m:
        out["focused_app"] = m.group(1)
    return out


def parse_keyguard_showing(text: str) -> Optional[bool]:
    """`dumpsys activity activities` -> is the lock screen showing?"""
    m = re.search(r"\bmKeyguardShowing=(true|false)", text)
    return (m.group(1) == "true") if m else None


def parse_wakefulness(text: str) -> Optional[str]:
    """`dumpsys power` -> "Awake", "Asleep", "Dozing" or "Dreaming"."""
    m = re.search(r"\bmWakefulness=([A-Za-z]+)", text)
    return m.group(1) if m else None


FIXED_ORIENTATIONS = {
    "SCREEN_ORIENTATION_LANDSCAPE", "SCREEN_ORIENTATION_PORTRAIT",
    "SCREEN_ORIENTATION_SENSOR_LANDSCAPE", "SCREEN_ORIENTATION_SENSOR_PORTRAIT",
    "SCREEN_ORIENTATION_REVERSE_LANDSCAPE", "SCREEN_ORIENTATION_REVERSE_PORTRAIT",
    "SCREEN_ORIENTATION_USER_LANDSCAPE", "SCREEN_ORIENTATION_USER_PORTRAIT",
    "SCREEN_ORIENTATION_LOCKED", "SCREEN_ORIENTATION_NOSENSOR",
}


def is_fixed_orientation(name: Optional[str]) -> bool:
    return name in FIXED_ORIENTATIONS


# -------------------------------------------------------------- tasks ----

def parse_tasks(text: str, package: str) -> List[Dict]:
    """`am stack list` -> tasks whose top activity belongs to `package`."""
    out = []
    for m in re.finditer(
            r"taskId=(\d+): (\S+) bounds=\[(-?\d+),(-?\d+)\]\[(-?\d+),(-?\d+)\] userId=\d+ visible=(\w+)"
            r" topActivity=ComponentInfo\{([^/}]+)/([^}]+)\}", text):
        if m.group(8) != package:
            continue
        out.append({
            "task_id": int(m.group(1)),
            "label": m.group(2),
            "bounds": tuple(int(m.group(i)) for i in range(3, 7)),
            "visible": m.group(7) == "true",
        })
    return out


# ------------------------------------------------------------ windows ----

def parse_app_window(text: str, package: str) -> Optional[Dict]:
    """`dumpsys window windows` -> frame of the package's main window."""
    blocks = re.split(r"(?m)^\s*Window #\d+ ", text)
    best = None
    for b in blocks[1:]:
        head = b.splitlines()[0]
        m = re.match(r"Window\{\w+ u\d+ (\S+?)/(\S+)\}", head)
        if not m or m.group(1) != package:
            continue
        ty = re.search(r"\bty=(\w+)", b)
        fm = re.search(r"Frames: parent=\[(-?\d+),(-?\d+)\]\[(-?\d+),(-?\d+)\] "
                       r"display=\[(-?\d+),(-?\d+)\]\[(-?\d+),(-?\d+)\] "
                       r"frame=\[(-?\d+),(-?\d+)\]\[(-?\d+),(-?\d+)\]", b)
        if not fm:
            continue
        win = {
            "title": m.group(1) + "/" + m.group(2),
            "type": ty.group(1) if ty else None,
            "parent_frame": tuple(int(fm.group(i)) for i in range(1, 5)),
            "frame": tuple(int(fm.group(i)) for i in range(9, 13)),
        }
        if win["type"] == "BASE_APPLICATION":
            return win
        best = best or win
    return best


def parse_ime_shown(text: str) -> Optional[bool]:
    """`dumpsys input_method` -> True/False when the dump says, else None."""
    m = re.search(r"\bmInputShown=(true|false)", text)
    if m:
        return m.group(1) == "true"
    m = re.search(r"\bisInputShown=(true|false)", text)
    if m:
        return m.group(1) == "true"
    return None


# ------------------------------------------------------- uiautomator ----

def parse_bounds(s: str) -> Optional[Rect]:
    m = re.match(r"\[(-?\d+),(-?\d+)\]\[(-?\d+),(-?\d+)\]", s or "")
    return tuple(int(m.group(i)) for i in range(1, 5)) if m else None


def parse_ui(xml_text: str, package: Optional[str] = None) -> Optional[List[Dict]]:
    """`uiautomator dump` XML -> flat list of nodes in document order.

    Each node has: cls, text, desc, bounds, scrollable, focused, editable,
    package, and `scroll_parent` (index of the nearest scrollable ancestor,
    or None). Returns None when the text is not a hierarchy dump.
    """
    start = xml_text.find("<?xml")
    if start < 0:
        starts = [i for i in (xml_text.find("<hierarchy"), xml_text.find("<displays")) if i >= 0]
        if not starts:
            return None
        start = min(starts)
    try:
        root = ET.fromstring(xml_text[start:])
    except ET.ParseError:
        return None
    nodes = []

    def walk(el, scroll_parent):
        for child in el:
            if child.tag != "node":
                # `uiautomator dump --windows` wraps each window's hierarchy
                # in <displays><display><window><hierarchy>
                walk(child, None)
                continue
            a = child.attrib
            idx = len(nodes)
            cls = a.get("class", "")
            node = {
                "cls": cls,
                "text": a.get("text", ""),
                "desc": a.get("content-desc", ""),
                "bounds": parse_bounds(a.get("bounds", "")),
                "scrollable": a.get("scrollable") == "true",
                "focused": a.get("focused") == "true",
                "enabled": a.get("enabled") == "true",
                "editable": cls.endswith("EditText") or cls.endswith("AutoCompleteTextView"),
                "package": a.get("package", ""),
                "rid": a.get("resource-id", ""),
                "scroll_parent": scroll_parent,
            }
            nodes.append(node)
            walk(child, idx if node["scrollable"] else scroll_parent)

    walk(root, None)
    if package:
        nodes_pkg = [n for n in nodes if n["package"] == package]
        # indices in scroll_parent refer to the full list; remap
        remap = {id(n): i for i, n in enumerate(nodes_pkg)}
        for n in nodes_pkg:
            sp = n["scroll_parent"]
            n["scroll_parent"] = remap.get(id(nodes[sp])) if sp is not None else None
        return nodes_pkg
    return nodes


def node_label(node: Dict) -> str:
    return node["text"] or node["desc"]


def editable_nodes(nodes: List[Dict]) -> List[Dict]:
    return [n for n in nodes if n["editable"] and n["enabled"] and n["bounds"]]


def field_with(nodes: List[Dict], token: str) -> Optional[Dict]:
    """The first editable field whose text contains `token`, or None."""
    for n in editable_nodes(nodes):
        if token and token in n["text"]:
            return n
    return None


def main_scrollable(nodes: List[Dict]) -> Optional[int]:
    """Index of the largest scrollable node that has labelled children."""
    best, best_area = None, 0
    for i, n in enumerate(nodes):
        if not n["scrollable"] or not n["bounds"]:
            continue
        if not any(m["scroll_parent"] == i and node_label(m) for m in nodes):
            continue
        l, t, r, b = n["bounds"]
        area = max(0, r - l) * max(0, b - t)
        if area > best_area:
            best, best_area = i, area
    return best


def scroll_labels(nodes: List[Dict]) -> List[str]:
    """Labels of items inside any scrollable container, in order."""
    out = []
    for n in nodes:
        if n["scroll_parent"] is not None and not n["editable"]:
            label = node_label(n)
            if label and label not in out:
                out.append(label)
    return out


def all_text(nodes: List[Dict]) -> str:
    return "\n".join(n["text"] + "\n" + n["desc"] for n in nodes)


# -------------------------------------------------------------- logcat ----

_THREADTIME = re.compile(r"^(\d\d-\d\d \d\d:\d\d:\d\d\.\d+)\s+(\d+)\s+(\d+)\s+([VDIWEF])\s+(.*?)\s*: (.*)$")

LIFECYCLE_TAGS = (
    "wm_on_create_called", "wm_on_destroy_called", "wm_relaunch_activity",
    "wm_relaunch_resume_activity", "wm_restart_activity", "wm_create_activity",
    "wm_destroy_activity", "wm_finish_activity", "wm_on_restart_called",
    "wm_on_top_resumed_lost_called", "wm_on_top_resumed_gained_called",
    "wm_on_paused_called", "wm_on_resume_called", "wm_on_stop_called",
)
RECREATE_TAGS = ("wm_on_create_called", "wm_relaunch_activity", "wm_relaunch_resume_activity",
                 "wm_on_destroy_called", "wm_create_activity", "wm_destroy_activity")


def parse_logcat(text: str, package: str, tokens: Optional[List[str]] = None) -> Dict:
    """Pull out what the oracles need from `logcat -v threadtime` output
    (buffers main, system, crash and events mixed is fine).

    `tokens` are ActivityRecord ids of the app (the number in
    "ActivityRecord{132677241 ...}"). Lifecycle events written by the app
    process name the Activity class, not the package, so they are matched
    by token."""
    token_set = {str(t) for t in (tokens or []) if t}
    out = {"proc_starts": [], "proc_deaths": [], "kills": [], "crashes": [], "anrs": [],
           "lifecycle": [], "recreate_events": [], "config_changes": 0, "lines": 0}
    pkg_re = re.compile(r"(?<![\w.])" + re.escape(package) + r"(?![\w.])")
    lines = text.splitlines()
    for i, line in enumerate(lines):
        m = _THREADTIME.match(line)
        if not m:
            continue
        ts, pid, tag, msg = m.group(1), int(m.group(2)), m.group(5), m.group(6)
        out["lines"] += 1
        if tag == "configuration_changed":
            out["config_changes"] += 1
            continue
        if tag in ("am_proc_start", "am_proc_died", "am_kill", "am_crash", "am_anr"):
            # one of the fields is the process name; only the main process
            # (named exactly like the package) is followed
            if package not in msg.strip("[]").split(","):
                continue
            entry = {"time": ts, "tag": tag, "message": msg}
            {"am_proc_start": out["proc_starts"], "am_proc_died": out["proc_deaths"],
             "am_kill": out["kills"], "am_crash": out["crashes"], "am_anr": out["anrs"]}[tag].append(entry)
            continue
        if tag in LIFECYCLE_TAGS:
            fields = msg.strip("[]").split(",")
            if not (pkg_re.search(msg) or token_set.intersection(fields[:2])):
                continue
            entry = {"time": ts, "tag": tag, "message": msg}
            out["lifecycle"].append(entry)
            if tag in RECREATE_TAGS:
                out["recreate_events"].append(entry)
            continue
        if tag == "AndroidRuntime" and "FATAL EXCEPTION" in msg:
            window = "\n".join(lines[i:i + 4])
            if pkg_re.search(window):
                out["crashes"].append({"time": ts, "tag": tag, "message": window[:600]})
            continue
        if tag == "ActivityManager" and msg.startswith("ANR in ") and pkg_re.search(msg):
            out["anrs"].append({"time": ts, "tag": tag, "message": msg})
            continue
        if tag == "DEBUG" and ">>> " in msg and pkg_re.search(msg):
            out["crashes"].append({"time": ts, "tag": "native-crash", "message": msg})
    return out


# ------------------------------------------------------------ versions ----

def parse_emulator_version(text: str) -> Optional[str]:
    m = re.search(r"Android emulator version ([\d.]+)", text)
    return m.group(1) if m else None


def parse_display_ids(text: str) -> List[str]:
    """`dumpsys SurfaceFlinger --display-id` -> physical display ids."""
    return re.findall(r"^Display (\d+) ", text, re.M)
