"""Static cross-check: what the APK's manifest declares about orientation,
resizability, aspect ratio and configChanges.

Uses `aapt2 dump xmltree` when the SDK build-tools are installed, and falls
back to the built-in binary XML reader otherwise. Both paths produce the
same element tree and share one summariser.
"""

import re
import subprocess
from typing import Dict, List, Optional

from . import axml
from .adb import find_build_tool

SCREEN_ORIENTATION = {
    -1: "unspecified", 0: "landscape", 1: "portrait", 2: "user", 3: "behind", 4: "sensor",
    5: "nosensor", 6: "sensorLandscape", 7: "sensorPortrait", 8: "reverseLandscape",
    9: "reversePortrait", 10: "fullSensor", 11: "userLandscape", 12: "userPortrait",
    13: "fullUser", 14: "locked",
}
FIXED_MANIFEST_ORIENTATIONS = {
    "landscape", "portrait", "nosensor", "sensorLandscape", "sensorPortrait",
    "reverseLandscape", "reversePortrait", "userLandscape", "userPortrait", "locked",
}
CONFIG_CHANGES = [
    (0x0001, "mcc"), (0x0002, "mnc"), (0x0004, "locale"), (0x0008, "touchscreen"),
    (0x0010, "keyboard"), (0x0020, "keyboardHidden"), (0x0040, "navigation"),
    (0x0080, "orientation"), (0x0100, "screenLayout"), (0x0200, "uiMode"),
    (0x0400, "screenSize"), (0x0800, "smallestScreenSize"), (0x1000, "density"),
    (0x2000, "layoutDirection"), (0x4000, "colorMode"), (0x8000, "grammaticalGender"),
    (0x10000000, "fontWeightAdjustment"), (0x40000000, "fontScale"),
]
# Config changes that happen on fold, rotate or resize. An Activity that does
# not list one of these is recreated by the system when that change happens.
ADAPTIVE_CONFIG_CHANGES = ["orientation", "screenSize", "smallestScreenSize", "screenLayout", "density"]


def decode_config_changes(value: int) -> List[str]:
    return [name for bit, name in CONFIG_CHANGES if value & bit]


# ------------------------------------------------- aapt2 xmltree text ----

_ELEM = re.compile(r"^(\s*)E: (\S+)")
_ATTR = re.compile(r"^(\s*)A: (?:(\S+?):)?([\w.]+)(?:\(0x[0-9a-f]+\))?=(.*)$")


def _aapt_value(raw: str):
    raw = raw.strip()
    m = re.match(r'^"(.*)" \(Raw: "(.*)"\)$', raw, re.S)
    if m:
        return m.group(2)
    if raw in ("true", "false"):
        return raw == "true"
    if raw.startswith("@"):
        return raw
    m = re.match(r"^\(type 0x4\)0x([0-9a-f]+)$", raw)
    if m:
        import struct
        return struct.unpack("<f", struct.pack("<I", int(m.group(1), 16)))[0]
    try:
        if raw.startswith("0x"):
            return int(raw, 16)
        if re.match(r"^-?\d+$", raw):
            return int(raw)
        return float(raw)
    except ValueError:
        return raw


def parse_aapt_xmltree(text: str) -> Optional[Dict]:
    """`aapt2 dump xmltree --file AndroidManifest.xml app.apk` -> element tree
    in the same shape as axml.parse_axml."""
    root = None
    stack = []  # (indent, element)
    for line in text.splitlines():
        m = _ELEM.match(line)
        if m:
            indent = len(m.group(1))
            el = {"tag": m.group(2), "attrs": {}, "children": []}
            while stack and stack[-1][0] >= indent:
                stack.pop()
            if stack:
                stack[-1][1]["children"].append(el)
            elif root is None:
                root = el
            stack.append((indent, el))
            continue
        m = _ATTR.match(line)
        if m and stack:
            stack[-1][1]["attrs"][m.group(3)] = _aapt_value(m.group(4))
    return root


# ---------------------------------------------------------- summarise ----

def _children(el: Dict, tag: str) -> List[Dict]:
    return [c for c in el["children"] if c["tag"] == tag]


def _orientation_name(v) -> Optional[str]:
    if v is None:
        return None
    if isinstance(v, int):
        if v >= 0x80000000:
            v -= 1 << 32
        return SCREEN_ORIENTATION.get(v, str(v))
    return str(v)


def _is_launcher(act: Dict) -> bool:
    for f in _children(act, "intent-filter"):
        actions = [a["attrs"].get("name") for a in _children(f, "action")]
        cats = [c["attrs"].get("name") for c in _children(f, "category")]
        if "android.intent.action.MAIN" in actions and "android.intent.category.LAUNCHER" in cats:
            return True
    return False


def _ratio(v):
    """Aspect ratios are 32-bit floats in the APK; round away the noise."""
    return round(v, 4) if isinstance(v, float) else v


def summarise(tree: Dict, source: str) -> Dict:
    """Element tree -> the fields the report needs."""
    package = tree["attrs"].get("package")
    out = {"source": source, "package": package, "min_sdk": None, "target_sdk": None,
           "application": {}, "activities": [], "properties": {}}
    for u in _children(tree, "uses-sdk"):
        out["min_sdk"] = u["attrs"].get("minSdkVersion")
        out["target_sdk"] = u["attrs"].get("targetSdkVersion")
    for app in _children(tree, "application"):
        a = app["attrs"]
        out["application"] = {
            "resizeableActivity": a.get("resizeableActivity"),
            "maxAspectRatio": _ratio(a.get("maxAspectRatio")),
            "minAspectRatio": _ratio(a.get("minAspectRatio")),
        }
        for md in _children(app, "meta-data") + _children(app, "property"):
            name = md["attrs"].get("name")
            if name and ("aspect" in name or "RESIZ" in name.upper() or "ORIENTATION" in name.upper()):
                out["properties"][name] = md["attrs"].get("value")
        for act in _children(app, "activity") + _children(app, "activity-alias"):
            at = act["attrs"]
            name = at.get("name") or ""
            if name.startswith(".") and package:
                name = package + name
            cc = at.get("configChanges")
            target = at.get("targetActivity") or None
            if target and target.startswith(".") and package:
                target = package + target
            entry = {
                "name": name,
                "alias_of": target if act["tag"] == "activity-alias" else None,
                "launcher": _is_launcher(act),
                "screenOrientation": _orientation_name(at.get("screenOrientation")),
                "resizeableActivity": at.get("resizeableActivity"),
                "maxAspectRatio": _ratio(at.get("maxAspectRatio")),
                "minAspectRatio": _ratio(at.get("minAspectRatio")),
                "configChanges": decode_config_changes(cc) if isinstance(cc, int) else None,
                "configChanges_raw": ("0x%x" % cc) if isinstance(cc, int) else None,
            }
            for md in _children(act, "meta-data") + _children(act, "property"):
                mname = md["attrs"].get("name")
                if mname and ("aspect" in mname or "RESIZ" in mname.upper() or "ORIENTATION" in mname.upper()):
                    out["properties"][name + ":" + mname] = md["attrs"].get("value")
            out["activities"].append(entry)
    return out


def activity_orientation(manifest: Optional[Dict], component: Optional[str]) -> Optional[str]:
    """screenOrientation the manifest declares for a running Activity.

    `component` is "package/class" as dumpsys prints it (the class may be
    shortened to ".Name"). Returns the declared value, "unspecified" when
    the Activity is in the manifest without one, and None when it is not
    known: no manifest was read, or the Activity is not listed in it. An
    activity-alias is followed to its target."""
    if not manifest or not component or "/" not in component:
        return None
    pkg, cls = component.split("/", 1)
    if cls.startswith("."):
        cls = pkg + cls
    by_name = {a["name"]: a for a in manifest.get("activities", [])}
    entry = by_name.get(cls)
    if entry and entry.get("alias_of"):
        entry = by_name.get(entry["alias_of"])
    if not entry:
        return None
    return entry.get("screenOrientation") or "unspecified"


def read_manifest(apk_path: str, aapt2: Optional[str] = "auto") -> Dict:
    """Summarised manifest of an APK. `aapt2="auto"` looks in the SDK;
    `None` forces the built-in parser."""
    tool = find_build_tool("aapt2") if aapt2 == "auto" else aapt2
    if tool:
        try:
            p = subprocess.run([tool, "dump", "xmltree", "--file", "AndroidManifest.xml", apk_path],
                               stdout=subprocess.PIPE, stderr=subprocess.PIPE, timeout=60)
            if p.returncode == 0:
                tree = parse_aapt_xmltree(p.stdout.decode("utf-8", "replace"))
                if tree:
                    return summarise(tree, "aapt2")
        except (OSError, subprocess.TimeoutExpired):
            pass
    return summarise(axml.read_manifest_from_apk(apk_path), "built-in binary XML parser")
