"""Drives the transition matrix on a device and collects evidence.

All device access goes through adb (see adb.py). All interpretation of the
output is in parsers.py and oracles.py.
"""

import hashlib
import math
import os
import platform
import re
import subprocess
import time
from typing import Dict, List, Optional

from . import __version__, image, manifest as manifest_mod, oracles, parsers
from .adb import Adb, AdbError, find_build_tool, find_sdk

T_ORIENT = "T-Config_Orientation"
T_STATE = "T-Config_State"
T_COMBO = "T-Config_Combinations"
T_MW = "T-Multi-Window_Functionality"
T_FOCUS = "T-Multi-Window_Focus"
X_DENSITY = "X-Density_Change"

FOLD_STATE_NAMES = {"closed": "CLOSED", "open": "OPENED", "half": "HALF_OPENED"}
PARTNER_COMPONENT = "com.android.settings/.Settings"
STEP_KINDS = ("rotate", "fold", "posture", "density", "split", "freeform-launch", "resize", "second-app")


class RunError(RuntimeError):
    pass


def _slug(s: str) -> str:
    return re.sub(r"[^a-z0-9]+", "-", s.lower()).strip("-")


def sha256_file(path: str) -> str:
    h = hashlib.sha256()
    with open(path, "rb") as f:
        for chunk in iter(lambda: f.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()


class Runner:
    def __init__(self, adb: Adb, out_dir: str, apk: Optional[str] = None, package: Optional[str] = None,
                 activity: Optional[str] = None, settle: float = 1.5, keep_raw: bool = False,
                 strict: bool = False, skip: Optional[List[str]] = None, token: str = "hp48213",
                 progress=None, compat_enable: Optional[List[str]] = None,
                 compat_disable: Optional[List[str]] = None, keep_installed: bool = False,
                 grant_permissions: bool = True):
        self.adb = adb
        self.out_dir = out_dir
        self.apk = apk
        self.package = package
        self.activity = activity
        self.settle = settle
        self.keep_raw = keep_raw
        self.strict = strict
        self.skip = set(skip or [])
        self.token = token
        self.progress = progress or (lambda msg: None)
        self.steps: List[Dict] = []
        self.manifest: Optional[Dict] = None
        self.seed: Dict = {}
        self.device_states: Dict[int, str] = {}
        self.display_ids: Optional[List[str]] = None
        self.restore: List[str] = []       # shell commands to undo our changes
        self.initial: Dict = {}            # device state recorded before the first change
        self.runtime_orientations: List[str] = []
        self.runtime_in_code: List[str] = []   # fixed requests on an Activity whose manifest entry has none
        self.focus_observation: Optional[Dict] = None
        self.device_state_overridden = False
        self.woke: List[str] = []
        self.compat = [("enable", c) for c in (compat_enable or [])] + \
                      [("disable", c) for c in (compat_disable or [])]
        self.compat_applied: List[Dict] = []
        self.first_frame_drawn: Optional[bool] = None
        self.keep_installed = keep_installed
        self.grant_permissions = grant_permissions
        self.installed_by_run = False      # True when the package was not on the device before
        self.uninstalled: Optional[bool] = None
        self.ui_windows_flag: Optional[bool] = None
        self.ui_failed = False             # the last dump_ui call got nothing
        self.text_was_seeded = False       # the token has been typed and read back at least once
        self.ui_error: Optional[str] = None
        os.makedirs(os.path.join(out_dir, "steps"), exist_ok=True)

    # ------------------------------------------------------------ helpers ----

    def sh(self, cmd: str, timeout: float = 60) -> str:
        return self.adb.shell(cmd, timeout=timeout).out

    def sleep(self, seconds: float) -> None:
        time.sleep(seconds)

    def device_time(self) -> str:
        t = self.adb.shell("date +'%m-%d %H:%M:%S.%N'", record=False).out.strip()
        m = re.match(r"(\d\d-\d\d \d\d:\d\d:\d\d\.\d{3})", t)
        return m.group(1) if m else t

    def pid(self) -> Optional[int]:
        out = self.adb.shell("pidof " + self.package, record=False).out.split()
        return int(out[0]) if out and out[0].isdigit() else None

    # -------------------------------------------------------------- setup ----

    def device_info(self) -> Dict:
        g = self.adb.getprop
        info = {
            "serial": self.adb.serial,
            "is_emulator": g("ro.kernel.qemu") == "1" or g("ro.boot.qemu") == "1",
            "model": g("ro.product.model"),
            "android_release": g("ro.build.version.release"),
            "sdk": g("ro.build.version.sdk"),
            "fingerprint": g("ro.build.fingerprint"),
            "avd_name": None, "avd_device_profile": None, "system_image": None,
        }
        if info["is_emulator"]:
            name = self.adb.run("emu", "avd", "name", record=False).out.splitlines()
            info["avd_name"] = name[0].strip() if name else None
            path = self.adb.run("emu", "avd", "path", record=False).out.splitlines()
            cfg = os.path.join(path[0].strip(), "config.ini") if path else ""
            if cfg and os.path.exists(cfg):
                with open(cfg, encoding="utf-8", errors="replace") as f:
                    for line in f:
                        k, _, v = line.partition("=")
                        if k.strip() == "hw.device.name":
                            info["avd_device_profile"] = v.strip()
                        elif k.strip() == "image.sysdir.1":
                            info["system_image"] = v.strip().rstrip("/")
        self.device_states = parsers.parse_device_states(self.sh("cmd device_state print-states"))
        info["device_states"] = {str(k): v for k, v in sorted(self.device_states.items())}
        return info

    def host_info(self) -> Dict:
        def first_line(argv):
            try:
                p = subprocess.run(argv, stdout=subprocess.PIPE, stderr=subprocess.STDOUT, timeout=20)
                return p.stdout.decode("utf-8", "replace")
            except (OSError, subprocess.TimeoutExpired):
                return ""
        adb_v = first_line([self.adb.adb_path, "version"])
        m = re.search(r"Version (\S+)", adb_v)
        emu_version = None
        sdk = find_sdk()
        if sdk and os.path.exists(os.path.join(sdk, "emulator", "emulator")):
            emu_version = parsers.parse_emulator_version(
                first_line([os.path.join(sdk, "emulator", "emulator"), "-version"]))
        aapt2 = find_build_tool("aapt2")
        return {
            "os": "%s %s %s" % (platform.system(), platform.release(), platform.machine()),
            "python": platform.python_version(),
            "adb_version": m.group(1) if m else None,
            "emulator_version": emu_version,
            "aapt2": os.path.basename(os.path.dirname(aapt2)) if aapt2 else None,
        }

    def install_and_resolve(self) -> Dict:
        app = {"package": self.package, "activity": None, "apk": None}
        if self.apk:
            self.manifest = manifest_mod.read_manifest(self.apk)
            self.package = self.package or self.manifest.get("package")
            if not self.package:
                raise RunError("could not read the package name from the APK")
            app["apk"] = {"file": os.path.basename(self.apk), "sha256": sha256_file(self.apk),
                          "bytes": os.path.getsize(self.apk)}
            was_installed = "package:" in self.adb.shell("pm path " + self.package, record=False).out
            self.progress("installing %s" % os.path.basename(self.apk))
            # -g grants the runtime permissions the manifest asks for, so the
            # system's permission dialog does not sit on top of the app
            # during the steps (seen with a notification prompt at first start)
            flags = ["-r", "-t"] + (["-g"] if self.grant_permissions else [])
            res = self.adb.run("install", *(flags + [self.apk]), timeout=300, record=False)
            # log the file name only: the full path is the user's business
            self.adb.log.append({"command": "adb -s %s install %s %s" % (self.adb.serial, " ".join(flags),
                                                                           os.path.basename(self.apk)),
                                 "exit_code": res.rc, "seconds": round(res.seconds, 3)})
            if "Success" not in res.out:
                raise RunError("adb install failed: %s %s" % (res.out.strip()[-300:], res.err.strip()[-300:]))
            self.installed_by_run = not was_installed
            app["apk"]["was_installed_before"] = was_installed
        if not self.package:
            raise RunError("give an APK path or --package")
        if "package:" not in self.sh("pm path " + self.package):
            raise RunError("package %s is not installed on %s" % (self.package, self.adb.serial))
        if not self.activity:
            out = self.sh("cmd package resolve-activity --brief -c android.intent.category.LAUNCHER " + self.package)
            lines = [l.strip() for l in out.splitlines() if "/" in l and " " not in l.strip()]
            if not lines:
                raise RunError("no launcher activity found for %s; pass --activity" % self.package)
            self.activity = lines[-1]
        elif "/" not in self.activity:
            self.activity = self.package + "/" + self.activity
        ver = re.search(r"versionName=(\S+)", self.sh("dumpsys package " + self.package))
        app.update({"package": self.package, "activity": self.activity,
                    "version_name": ver.group(1) if ver else None, "manifest": self.manifest})
        return app

    def prepare_device(self) -> None:
        self.sh("input keyevent KEYCODE_WAKEUP")
        self.sh("wm dismiss-keyguard")
        # what the device looks like before anything is changed; cleanup()
        # goes back to this and verify_restored() compares against it
        disp = parsers.parse_display(self.adb.shell("dumpsys window displays", record=False).out)
        self.initial = {
            "density_override": parsers.parse_wm_density(self.adb.shell("wm density", record=False).out)["override"],
            "device_state": parsers.parse_device_state(
                self.adb.shell("cmd device_state print-state", record=False).out),
            "user_rotation_mode": disp["user_rotation_mode"],
            "settings": {},
        }
        for ns, key in (("system", "accelerometer_rotation"), ("system", "user_rotation"),
                        ("global", "enable_freeform_support"), ("global", "stay_on_while_plugged_in")):
            old = self.sh("settings get %s %s" % (ns, key)).strip()
            self.initial["settings"][(ns, key)] = old
            if old in ("", "null"):
                self.restore.append("settings delete %s %s" % (ns, key))
            else:
                self.restore.append("settings put %s %s %s" % (ns, key, old))
        for action, change in self.compat:
            out = self.sh("am compat %s %s %s" % (action, change, self.package)).strip()
            ok = ("Enabled change" in out) or ("Disabled change" in out)
            self.compat_applied.append({"action": action, "change": change, "applied": ok,
                                        "device_said": out.splitlines()[-1] if out else ""})
            if not ok:
                raise RunError("am compat %s %s failed: %s" % (action, change, out[-300:]))
            self.restore.append("am compat reset %s %s" % (change, self.package))
        self.sh("svc power stayon true")   # undone by restoring stay_on_while_plugged_in above
        self.sh("logcat -c")

    def launch(self, windowing_mode: int = 1) -> None:
        self.sh("am force-stop " + self.package)
        self.sleep(0.5)
        self.sh("am start -W -n %s --windowingMode %d" % (self.activity, windowing_mode), timeout=90)
        # wait until the Activity is resumed and has drawn its first frame
        deadline = time.time() + 30
        self.first_frame_drawn = None
        while time.time() < deadline:
            act = parsers.parse_activity(self.adb.shell("dumpsys activity activities", record=False).out, self.package)
            if act and act["state"] == "RESUMED" and self.pid():
                self.first_frame_drawn = act.get("reported_drawn")
                if act.get("reported_drawn") is not False:
                    break
            self.sleep(0.5)
        self.sleep(max(self.settle, 2.0))

    # ----------------------------------------------------------- snapshot ----

    def read_state(self) -> Dict:
        """Cheap state read: display, fold state, activity, task, window, pid."""
        disp = parsers.parse_display(self.adb.shell("dumpsys window displays", record=False).out)
        ds = parsers.parse_device_state(self.adb.shell("cmd device_state print-state", record=False).out)
        act_text = self.adb.shell("dumpsys activity activities", record=False).out
        act = parsers.parse_activity(act_text, self.package)
        tasks = parsers.parse_tasks(self.adb.shell("am stack list", record=False).out, self.package)
        task = None
        if act:
            for t in tasks:
                if t["task_id"] == act["task_id"]:
                    task = t
        win_text = self.adb.shell("dumpsys window windows", record=False).out
        win = parsers.parse_app_window(win_text, self.package)
        return {
            "display": disp,
            "device_state": {"id": ds, "name": self.device_states.get(ds)},
            "activity": act,
            "task": task,   # only the task this ActivityRecord is in; never another task of the package
            "window": win,
            "pid": self.pid(),
            "resumed": parsers.parse_resumed(act_text),
            "keyguard_showing": parsers.parse_keyguard_showing(act_text),
            "_raw": {"dumpsys_activity_activities.txt": act_text, "dumpsys_window_windows.txt": win_text},
        }

    def ensure_interactive(self, state: Dict) -> bool:
        """Wake the device and dismiss the lock screen if needed. Folding the
        emulator puts it to sleep or shows the keyguard, like closing a real
        foldable does by default. Returns True when it had to act."""
        awake = parsers.parse_wakefulness(self.adb.shell("dumpsys power", record=False).out)
        if awake in (None, "Awake") and not state.get("keyguard_showing"):
            return False
        self.woke.append("device was %s%s after the transition; sent KEYCODE_WAKEUP and "
                         "`wm dismiss-keyguard` before observing the app"
                         % ((awake or "awake").lower(), " with the lock screen showing"
                            if state.get("keyguard_showing") else ""))
        self.sh("input keyevent KEYCODE_WAKEUP")
        self.sh("wm dismiss-keyguard")
        self.sleep(1.5)
        return True

    def _poll_stable(self, timeout: float) -> Dict:
        last, state = None, None
        deadline = time.time() + timeout
        while time.time() < deadline:
            state = self.read_state()
            act = state["activity"] or {}
            key = (state["display"]["cur"], state["display"]["rotation"], state["device_state"]["id"],
                   act.get("bounds"), act.get("state"), state["pid"])
            if key == last:
                break
            last = key
            self.sleep(0.7)
        return state

    def wait_stable(self, timeout: float = 12.0) -> Dict:
        """Poll until display size and app bounds stop changing."""
        state = self._poll_stable(timeout)
        if self.ensure_interactive(state):
            self._poll_stable(timeout)
        self.sleep(self.settle)
        return self.read_state()

    def dump_ui(self) -> Optional[str]:
        # --windows also returns windows that do not have focus (needed in
        # multi-window); older releases do not know the flag.
        # uiautomator waits for the UI to be idle. A screen that never stops
        # animating makes every dump fail after several seconds, so once a
        # call has failed completely, later calls try only once.
        attempts = ("--windows ", "--windows ", "") if not self.ui_failed else (
            ("--windows ",) if self.ui_windows_flag is not False else ("",))
        for flags in attempts:
            if flags and self.ui_windows_flag is False:
                continue
            out = self.adb.shell("uiautomator dump %s/sdcard/hingeprobe_ui.xml" % flags, record=False, timeout=40)
            if "dumped to" in out.out:
                xml = self.adb.shell("cat /sdcard/hingeprobe_ui.xml", record=False).out
                if "<hierarchy" in xml:
                    if flags:
                        self.ui_windows_flag = True
                    self.ui_failed, self.ui_error = False, None
                    return xml
            elif flags and self.ui_windows_flag is None and ("nknown" in out.out + out.err or "sage" in out.out + out.err):
                self.ui_windows_flag = False
            said = [l.strip() for l in (out.out + "\n" + out.err).splitlines() if l.strip()]
            self.ui_error = said[-1][:200] if said else "no output"
            self.sleep(1.0)
        self.ui_failed = True
        return None

    def ui_fail_reason(self) -> str:
        why = "uiautomator dump failed"
        if self.ui_error:
            why += " (device said: %s)" % self.ui_error
            if "idle" in self.ui_error:
                why += "; uiautomator needs the screen to stop changing, and an animation that never ends prevents that"
        return why

    def ui_nodes(self):
        xml = self.dump_ui()
        return (parsers.parse_ui(xml, self.package) if xml else None), xml

    def screenshot(self, path: str, size) -> Optional[Dict]:
        if self.display_ids is None:
            self.display_ids = parsers.parse_display_ids(
                self.adb.shell("dumpsys SurfaceFlinger --display-id", record=False).out)
        candidates = [["-d", i] for i in self.display_ids] if len(self.display_ids) > 1 else [[]]
        fallback = None
        for extra in candidates:
            res = self.adb.run("exec-out", " ".join(["screencap"] + extra), record=False, timeout=40)
            parsed = image.parse_raw_screencap(res.raw)
            if not parsed:
                continue
            w, h, rgba = parsed
            if size and (w, h) != tuple(size):
                fallback = fallback or (w, h, rgba, extra)
                continue
            fallback = (w, h, rgba, extra)
            break
        else:
            if fallback and size and (fallback[0], fallback[1]) != tuple(size):
                fallback = None  # no capture matches the active display
        if not fallback:
            return None
        w, h, rgba, extra = fallback
        factor = max(1, int(math.ceil(max(w, h) / 560.0)))
        small = image.downsample(w, h, rgba, factor)
        image.write_png(small, path)
        return {"file": os.path.relpath(path, self.out_dir), "source_size": [w, h], "scale": "1/%d" % factor,
                "command": "adb exec-out " + " ".join(["screencap"] + extra),
                "bars": image.detect_bars(small)}

    def snapshot(self, step_dir: str, name: str) -> Dict:
        """Full snapshot with evidence written to step_dir."""
        os.makedirs(step_dir, exist_ok=True)
        state = self.read_state()
        raw = state.pop("_raw")
        nodes, xml = self.ui_nodes()
        state["ui_nodes"] = nodes
        files = {}
        if xml:
            p = os.path.join(step_dir, name + "_ui.xml")
            with open(p, "w", encoding="utf-8") as f:
                f.write(xml)
            files["ui"] = os.path.relpath(p, self.out_dir)
        shot = self.screenshot(os.path.join(step_dir, name + "_screenshot.png"), state["display"]["cur"])
        state["screenshot"] = shot
        if shot:
            files["screenshot"] = shot["file"]
        act = state["activity"]
        lines = [
            "# hingeprobe evidence: extracts of what the device reported",
            "$ wm size / dumpsys window displays (display 0)",
            "cur=%s init=%s density=%s rotation=%s user_rotation=%s (%s)" % (
                state["display"]["cur"], state["display"]["init"], state["display"]["density"],
                state["display"]["rotation"], state["display"]["user_rotation"],
                state["display"]["user_rotation_mode"]),
            "$ cmd device_state print-state",
            "%s (%s)" % (state["device_state"]["id"], state["device_state"]["name"]),
            "$ pidof " + self.package,
            str(state["pid"]),
            "$ am stack list (task of the app)",
            str(state["task"]),
            "$ dumpsys window windows (main window of the app)",
            str(state["window"]),
            "$ dumpsys activity activities (ActivityRecord of the app)",
            act["raw"] if act else "(no ActivityRecord for %s)" % self.package,
        ]
        p = os.path.join(step_dir, name + "_state.txt")
        with open(p, "w", encoding="utf-8") as f:
            f.write("\n".join(lines) + "\n")
        files["state"] = os.path.relpath(p, self.out_dir)
        if self.keep_raw:
            rd = os.path.join(step_dir, "raw")
            os.makedirs(rd, exist_ok=True)
            raw["dumpsys_window_displays.txt"] = self.adb.shell("dumpsys window displays", record=False).out
            raw["wm_size.txt"] = self.adb.shell("wm size", record=False).out
            raw["wm_density.txt"] = self.adb.shell("wm density", record=False).out
            raw["device_state_print_state.txt"] = self.adb.shell("cmd device_state print-state", record=False).out
            raw["am_stack_list.txt"] = self.adb.shell("am stack list", record=False).out
            raw["dumpsys_input_method.txt"] = self.adb.shell("dumpsys input_method", record=False).out
            for fn, text in raw.items():
                with open(os.path.join(rd, name + "_" + fn), "w", encoding="utf-8") as f:
                    f.write(text)
        state["files"] = files
        if act and act.get("requested_orientation"):
            self.runtime_orientations.append(act["requested_orientation"])
            if self.manifest_orientation(act) == "unspecified":
                self.runtime_in_code.append(act["requested_orientation"])
        return state

    def manifest_orientation(self, act: Optional[Dict]) -> Optional[str]:
        """What the manifest declares for the Activity that is on top now
        (not for the launcher, which can be a different one). None when no
        APK was given or the Activity is not in its manifest."""
        return manifest_mod.activity_orientation(self.manifest, (act or {}).get("component"))

    @staticmethod
    def public(state: Dict) -> Dict:
        """The part of a snapshot that goes into the JSON report."""
        act = state.get("activity")
        d = state.get("display") or {}
        sw = oracles.display_sw_dp(state)
        nodes = state.get("ui_nodes")
        return {
            "display_size": d.get("cur"), "display_rotation": d.get("rotation"),
            "display_density": d.get("density"), "display_natural_size": d.get("init"),
            "display_sw_dp": round(sw, 1) if sw else None,
            "device_state": state.get("device_state"),
            "pid": state.get("pid"),
            "activity": None if not act else {k: act.get(k) for k in (
                "component", "record_id", "task_id", "state", "bounds", "windowing_mode", "sw_dp", "w_dp",
                "h_dp", "density", "config_orientation", "requested_orientation", "override_orientation",
                "resize_mode", "bounds_letterboxed", "letterbox_running", "size_compat", "reported_drawn")},
            "task_bounds": (state.get("task") or {}).get("bounds"),
            "window_frame": (state.get("window") or {}).get("frame"),
            "top_resumed": (state.get("resumed") or {}).get("top_resumed"),
            "ui": None if nodes is None else {
                "nodes": len(nodes), "editable_fields": len(parsers.editable_nodes(nodes)),
                "scrollables": sum(1 for n in nodes if n["scrollable"])},
            "screenshot": state.get("screenshot"),
            "files": state.get("files"),
        }

    # ------------------------------------------------------------ seeding ----

    def ime_shown(self) -> Optional[bool]:
        return parsers.parse_ime_shown(self.adb.shell("dumpsys input_method", record=False).out)

    def hide_ime(self) -> None:
        if self.ime_shown():
            self.sh("input keyevent KEYCODE_BACK")
            self.sleep(0.8)

    def seed_text(self) -> None:
        self.seed.update({"token": None, "text_ok": False, "text_reason": None})
        nodes, _ = self.ui_nodes()
        if nodes is None:
            self.seed["text_reason"] = self.ui_fail_reason()
            return
        fields = parsers.editable_nodes(nodes)
        if not fields:
            self.seed["text_reason"] = ("no editable text field is exposed through accessibility "
                                        "(uiautomator saw %d nodes)" % len(nodes))
            return
        def remember(nodes, token) -> bool:
            # The token only counts when it is read from a text field. The
            # same string in a label or list row (a note saved by an earlier
            # run, a search history) says nothing about the field's state.
            holder = parsers.field_with(nodes, token)
            if holder is None:
                return False
            self.seed.update({"token": token, "text_ok": True, "field_rid": holder.get("rid") or "",
                              "field_count": len(parsers.editable_nodes(nodes))})
            return True

        if remember(nodes, self.token):
            return
        l, t, r, b = fields[0]["bounds"]
        self.sh("input tap %d %d" % ((l + r) // 2, (t + b) // 2))
        self.sleep(1.0)
        self.sh("input text " + self.token)
        self.sleep(1.0)
        self.hide_ime()
        nodes, _ = self.ui_nodes()
        if nodes is not None and remember(nodes, self.token):
            return
        self.seed["token"] = self.token
        self.seed["text_reason"] = ("typed a token but could not read it back from a text field (the field may "
                                    "filter its input, or not expose its text to accessibility)")

    def seed_scroll(self) -> None:
        self.seed.update({"scroll_ok": False, "scroll_reason": None, "anchors": []})
        nodes, _ = self.ui_nodes()
        if nodes is None:
            self.seed["scroll_reason"] = self.ui_fail_reason()
            return
        idx = parsers.main_scrollable(nodes)
        if idx is None:
            self.seed["scroll_reason"] = "no scrollable container with readable items is exposed through accessibility"
            return
        if not self.seed.get("top_labels"):
            self.seed["top_labels"] = parsers.scroll_labels(nodes)
        top = self.seed["top_labels"]
        now = parsers.scroll_labels(nodes)
        for _ in range(5):
            if now and not any(x in top for x in now):
                break
            idx = parsers.main_scrollable(nodes)
            if idx is None:
                break
            l, t, r, b = nodes[idx]["bounds"]
            x = (l + r) // 2
            self.sh("input swipe %d %d %d %d 400" % (x, t + int((b - t) * 0.8), x, t + int((b - t) * 0.2)))
            self.sleep(1.5)
            nodes, _ = self.ui_nodes()
            if nodes is None:
                break
            now = parsers.scroll_labels(nodes)
        anchors = [x for x in now if x not in top]
        if anchors:
            self.seed.update({"scroll_ok": True, "anchors": anchors, "visible": now})
        else:
            self.seed["scroll_reason"] = "the list did not move when swiped"

    def seed_all(self) -> None:
        self.seed = {}
        self.seed_text()
        self.seed_scroll()
        self.text_was_seeded = self.text_was_seeded or bool(self.seed.get("text_ok"))

    def reseed_after(self, cont: Dict, nodes) -> List[str]:
        """Keep the seed valid for the next step. Returns notes."""
        notes = []
        ev = cont["evidence"]
        if ev.get("text_status") == oracles.FAIL:
            self.seed_text()
            notes.append("typed the token again for the next step")
        elif self.text_was_seeded and not self.seed.get("text_ok"):
            # Typing worked earlier in this run and the last attempt could
            # not be read back (seen once on a phone, after a rotation to
            # 270). Without another try the text check stays cannot-judge
            # for every later step.
            self.seed_text()
            notes.append("the token could not be read back when it was typed again earlier; typed it once more%s"
                         % ("" if self.seed.get("text_ok") else ", again without reading it back"))
        if self.seed.get("text_ok"):
            self.text_was_seeded = True
        if ev.get("scroll_status") == oracles.FAIL:
            self.seed_scroll()
            notes.append("scrolled the list again for the next step")
        elif ev.get("scroll_status") == oracles.PASS and nodes is not None:
            top = self.seed.get("top_labels") or []
            now = parsers.scroll_labels(nodes)
            anchors = [x for x in now if x not in top]
            if anchors:
                self.seed.update({"anchors": anchors, "visible": now})
        return notes

    # -------------------------------------------------------- transitions ----

    def t_rotate(self, rotation: int, before: Optional[Dict] = None) -> Dict:
        cmds = ["shell wm user-rotation lock %d" % rotation]
        was = ((before or {}).get("display") or {}).get("rotation")
        self.sh("wm user-rotation lock %d" % rotation)
        state = self.wait_stable()
        now = state["display"]["rotation"]
        if was is not None and was == rotation and now == rotation:
            # nothing turned, so nothing was tested
            return {"commands": cmds, "verified": False, "noop": True,
                    "verify": "display was already at rotation %s before the command, so no rotation happened"
                              % rotation}
        return {"commands": cmds, "verified": now == rotation,
                "verify": "display rotation %s -> %s, wanted %s" % (was, now, rotation)}

    def t_fold(self, target: str, before: Dict) -> Dict:
        want = FOLD_STATE_NAMES[target]
        want_id = next((i for i, n in self.device_states.items() if n == want), None)
        if want_id is None:
            return {"commands": [], "verified": False,
                    "verify": "this device has no %s device state (states: %s)"
                              % (want, ", ".join(self.device_states.values()) or "none")}
        cmds = []
        emu_cmd = {"closed": ["fold"], "open": ["unfold"], "half": ["posture", "2"]}[target]
        if self.adb.serial.startswith("emulator-"):
            self.adb.emu(*emu_cmd)
            cmds.append("emu " + " ".join(emu_cmd))
            self.sleep(1.0)
        state = self.wait_stable()
        if state["device_state"]["id"] != want_id:
            self.sh("cmd device_state state %d" % want_id, timeout=15)
            cmds.append("shell cmd device_state state %d" % want_id)
            self.device_state_overridden = True
            state = self.wait_stable()
        ok = state["device_state"]["id"] == want_id
        verify = "device state is %s, wanted %s" % (state["device_state"]["name"], want)
        b_init, a_init = before["display"]["init"], state["display"]["init"]
        was = before["device_state"]["name"]
        if ok and before["device_state"]["id"] == want_id:
            # nothing folded or unfolded, so nothing was tested
            return {"commands": cmds, "verified": False, "noop": True,
                    "verify": "device state was already %s before the command, so no transition happened" % want}
        if ok and {was, want} == {"CLOSED", "OPENED"} and b_init == a_init:
            ok = False
            verify += "; but the display size did not change (%s)" % (a_init,)
        elif ok:
            verify += "; display natural size %s -> %s" % (b_init, a_init)
        return {"commands": cmds, "verified": ok, "verify": verify}

    def t_density(self, density: Optional[int], before: Optional[Dict] = None) -> Dict:
        cmd = "wm density %s" % (density if density else "reset")
        was = ((before or {}).get("display") or {}).get("density")
        self.sh(cmd)
        state = self.wait_stable()
        phys = parsers.parse_wm_density(self.sh("wm density"))
        want = density or phys["physical"]
        now = state["display"]["density"]
        if want is None or now is None:
            return {"commands": ["shell " + cmd], "verified": False,
                    "verify": "could not read the display density (is %s, wanted %s)" % (now, want)}
        if now == want and was == want:
            # the density did not change, so nothing was tested
            return {"commands": ["shell " + cmd], "verified": False, "noop": True,
                    "verify": "display density was already %s before the command, so nothing changed" % want}
        return {"commands": ["shell " + cmd], "verified": now == want,
                "verify": "display density %s -> %s, wanted %s" % (was, now, want)}

    def wmshell(self, args: str) -> str:
        return self.sh("dumpsys activity service SystemUIService WMShell " + args, timeout=30)

    def t_split_enter(self, before: Dict) -> Dict:
        act = before["activity"]
        cmd = "splitscreen moveToSideStage %d 1" % act["task_id"]
        self.wmshell(cmd)
        state = self.wait_stable()
        a = state["activity"] or {}
        d = state["display"]["cur"]
        ok = bool(a.get("windowing_mode") == "multi-window" and a.get("bounds") and d
                  and oracles._area(a["bounds"]) < 0.9 * d[0] * d[1] and self.on_screen(a))
        return {"commands": ["shell dumpsys activity service SystemUIService WMShell " + cmd], "verified": ok,
                "verify": "windowing mode is %s, bounds %s" % (a.get("windowing_mode"), a.get("bounds"))}

    def t_second_app(self) -> Dict:
        """Open a second app in its own freeform window so it takes focus."""
        cmd = "am start -n %s --windowingMode 5" % PARTNER_COMPONENT
        self.sh(cmd)
        state = self.wait_stable()
        a = state["activity"] or {}
        top = state["resumed"]["top_resumed"] or ""
        ok = bool(a.get("visible") and top and not top.startswith(self.package + "/"))
        self.focus_observation = {
            "partner": PARTNER_COMPONENT, "top_resumed": top, "app_state_when_unfocused": a.get("state"),
            "app_visible": a.get("visible"), "windowing_mode": a.get("windowing_mode")}
        return {"commands": ["shell " + cmd], "verified": ok,
                "verify": "focused app is %s; this app is %s, visible=%s, mode %s"
                          % (top, a.get("state"), a.get("visible"), a.get("windowing_mode"))}

    def t_freeform_launch(self) -> Dict:
        self.sh("settings put global enable_freeform_support 1")
        self.launch(windowing_mode=5)
        state = self.wait_stable()
        a = state["activity"] or {}
        # The windowing mode alone is not enough: on a phone without freeform
        # support (seen on a Pixel 4a, Android 13) the record says "freeform"
        # while the Activity sits stopped and invisible.
        shown = self.on_screen(a)
        ok = a.get("windowing_mode") == "freeform" and shown
        verify = "windowing mode is %s, bounds %s, Activity state %s, visible=%s" % (
            a.get("windowing_mode"), a.get("bounds"), a.get("state"), a.get("visible"))
        if not ok:
            # do not leave the app in a window that is not shown
            self.launch()
            self.seed_all()
            verify += "; the app was started again in fullscreen"
        return {"commands": ["shell settings put global enable_freeform_support 1",
                             "shell am force-stop " + self.package,
                             "shell am start -W -n %s --windowingMode 5" % self.activity],
                "verified": ok, "verify": verify}

    @staticmethod
    def on_screen(act: Optional[Dict]) -> bool:
        """The Activity is really shown: resumed or paused-but-visible."""
        act = act or {}
        return act.get("state") == "RESUMED" or (act.get("visible") is True and act.get("state") == "PAUSED")

    def t_resize(self, before: Dict, fx0: float, fy0: float, fx1: float, fy1: float) -> Dict:
        w, h = before["display"]["cur"]
        rect = (int(w * fx0), int(h * fy0), int(w * fx1), int(h * fy1))
        act = before["activity"]
        cmd = "am task resize %d %d %d %d %d" % ((act["task_id"],) + rect)
        self.sh(cmd)
        state = self.wait_stable()
        tb = (state.get("task") or {}).get("bounds")
        shown = self.on_screen(state["activity"])
        ok = bool(tb and oracles._same(tb, rect, 4) and shown)
        return {"commands": ["shell " + cmd], "verified": ok,
                "verify": "task bounds are %s, wanted %s%s" % (
                    tb, rect, "" if shown else "; the app is not on screen (state %s)"
                    % (state["activity"] or {}).get("state"))}

    # --------------------------------------------------------------- steps ----

    def skipped(self, kind: str, step_id: str) -> bool:
        """--skip takes a step kind (all steps of that kind) or a piece of a
        step id. A kind name is never used as an id fragment: `--skip rotate`
        must not also drop the fold steps whose id says "while-rotated"."""
        for s in self.skip:
            if s in STEP_KINDS:
                if s == kind:
                    return True
            elif s and s in step_id:
                return True
        return False

    def run_step(self, title: str, kind: str, test_ids: List[str], action, expect: str,
                 relaunch: bool = False) -> Dict:
        index = len(self.steps)
        step_id = "%02d-%s" % (index, _slug(title))
        step_dir = os.path.join(self.out_dir, "steps", step_id)
        self.progress("step %s" % step_id)
        step = {"index": index, "id": step_id, "title": title, "kind": kind, "test_ids": test_ids,
                "expected_transition": expect, "commands": [], "verified": False, "status": "not-exercised",
                "reason": None, "observed_before": None, "observed_after": None, "oracles": {},
                "notes": [], "evidence": {}}
        self.steps.append(step)
        if self.skipped(kind, step_id):
            step["reason"] = "skipped by --skip"
            return step
        before = self.read_state()
        before.pop("_raw", None)
        before["ui_nodes"] = None
        step["observed_before"] = self.public(before)
        if not relaunch and (not before["activity"] or before["pid"] is None):
            # The app is not running (an earlier step killed it). Start it again.
            self.launch()
            self.seed_all()
            step["notes"].append("app was not running before this step; relaunched and reseeded")
            before = self.read_state()
            before.pop("_raw", None)
            step["observed_before"] = self.public(before)
        t0 = self.device_time()
        self.woke = []
        try:
            outcome = action(before)
        except Exception as e:  # keep the run going; record what happened
            outcome = {"commands": [], "verified": False, "verify": "error: %s" % e}
        step["commands"] = ["adb -s %s %s" % (self.adb.serial, c) for c in outcome["commands"]]
        step["verified"] = bool(outcome["verified"])
        step["verification"] = outcome["verify"]
        step["notes"].extend(self.woke)
        after = self.snapshot(step_dir, "after")
        step["observed_after"] = self.public(after)
        log_text = self.adb.shell("logcat -d -b main,system,crash,events -v threadtime -T '%s'" % t0,
                                  record=False, timeout=60).out
        tokens = [(st.get("activity") or {}).get("record_id") for st in (before, after)]
        log = parsers.parse_logcat(log_text, self.package, tokens)
        keep = [l for l in log_text.splitlines()
                if self.package in l or re.search(r"\b(am_(crash|anr|proc_|kill)|wm_|configuration_changed|ANR in|FATAL)", l)]
        lp = os.path.join(step_dir, "logcat_filtered.txt")
        with open(lp, "w", encoding="utf-8") as f:
            f.write("# logcat since %s, lines that mention the package or am_/wm_ events (max 150)\n" % t0)
            f.write("\n".join(keep[:150]) + "\n")
        step["evidence"] = dict(after.get("files") or {})
        step["evidence"]["logcat"] = os.path.relpath(lp, self.out_dir)
        if self.keep_raw:
            with open(os.path.join(step_dir, "raw", "logcat_full.txt"), "w", encoding="utf-8") as f:
                f.write(log_text)
        step["log_summary"] = {"config_changes": log["config_changes"],
                               "lifecycle_events": [e["tag"] for e in log["lifecycle"]]}
        info = {"kind": kind, "verified": step["verified"]}
        act = after.get("activity") or {}
        man_orient = self.manifest_orientation(act)
        if not step["verified"]:
            blocked = (kind == "rotate" and not outcome.get("noop")
                       and parsers.is_fixed_orientation(act.get("requested_orientation")))
            if blocked:
                step["status"] = "blocked-by-app"
                step["reason"] = ("the display did not rotate; the app requests %s"
                                  % act.get("requested_orientation"))
                step["oracles"]["orientation_lock"] = oracles.orientation_oracle(
                    before, after, info, man_orient, self.strict)
                step["oracles"]["process"] = oracles.process_oracle(before, after, log)
            else:
                step["reason"] = "transition did not happen: " + outcome["verify"]
            return step
        step["status"] = "exercised"
        step["oracles"]["letterbox"] = oracles.letterbox_oracle(after, self.strict)
        step["oracles"]["orientation_lock"] = oracles.orientation_oracle(before, after, info, man_orient, self.strict)
        if relaunch:
            step["notes"].append("the app was restarted for this step, so process, recreation and state "
                                 "continuity are not judged here")
            self.seed_all()
        else:
            step["oracles"]["process"] = oracles.process_oracle(before, after, log)
            step["oracles"]["recreation"] = oracles.recreation_oracle(before, after, log)
            cont = oracles.continuity_oracle(self.seed, after.get("ui_nodes"))
            step["oracles"]["state_continuity"] = cont
            if after["pid"] is None or not after["activity"]:
                step["notes"].append("app is not running after this step")
            else:
                step["notes"].extend(self.reseed_after(cont, after.get("ui_nodes")))
        return step

    def baseline(self) -> Dict:
        index = len(self.steps)
        step_id = "%02d-launch" % index
        self.progress("step %s" % step_id)
        self.launch()
        state = self.snapshot(os.path.join(self.out_dir, "steps", step_id), "after")
        step = {"index": index, "id": step_id, "title": "Launch (baseline)", "kind": "launch",
                "test_ids": [T_ORIENT], "expected_transition": "app is running in the foreground",
                "commands": ["adb -s %s shell am force-stop %s" % (self.adb.serial, self.package),
                             "adb -s %s shell am start -W -n %s --windowingMode 1" % (self.adb.serial, self.activity)],
                "verified": bool(state["activity"] and state["pid"]),
                "verification": "activity state is %s, pid %s" % ((state["activity"] or {}).get("state"), state["pid"]),
                "status": "exercised", "reason": None, "observed_before": None,
                "observed_after": self.public(state), "oracles": {}, "notes": [],
                "evidence": state.get("files") or {}}
        top = (state.get("resumed") or {}).get("top_resumed") or ""
        if top and not top.startswith(self.package + "/"):
            # e.g. a permission prompt of the system. Taps and typing go to
            # that window, and it is in every screenshot until it is closed.
            step["notes"].append("after launch the focused Activity is %s, not the app: another window is on "
                                 "top of it. The steps still run, but typing and scrolling may not reach the app"
                                 % top)
        if self.first_frame_drawn is False:
            step["notes"].append("the app did not report a drawn first frame within 30 s of launch "
                                 "(reportedDrawn=false in dumpsys activity)")
        if not step["verified"]:
            step["status"] = "not-exercised"
            step["reason"] = "the app did not reach the foreground"
        else:
            man_orient = self.manifest_orientation(state["activity"])
            step["oracles"]["letterbox"] = oracles.letterbox_oracle(state, self.strict)
            step["oracles"]["orientation_lock"] = oracles.orientation_oracle(
                state, state, {"kind": "launch", "verified": True}, man_orient, self.strict)
        self.steps.append(step)
        return step

    # ---------------------------------------------------------------- plan ----

    def run_plan(self) -> None:
        R = self.run_step
        # make sure we start unfolded and upright
        if "OPENED" in self.device_states.values():
            st = self.read_state()
            if st["device_state"]["name"] != "OPENED":
                self.t_fold("open", st)
        self.sh("wm user-rotation lock 0")
        self.sleep(1.0)
        base = self.baseline()
        if base["status"] != "exercised":
            raise RunError("the app did not start: " + base["verification"])
        self.seed_all()
        base["seed"] = {k: self.seed.get(k) for k in ("token", "text_ok", "text_reason", "scroll_ok", "scroll_reason")}
        base["seed"]["anchors"] = (self.seed.get("anchors") or [])[:8]

        has_fold = "CLOSED" in self.device_states.values() and "OPENED" in self.device_states.values()
        nofold = "this device reports no CLOSED/OPENED device states"

        def fold(target):
            return lambda before: self.t_fold(target, before)

        def rot(n):
            return lambda before: self.t_rotate(n, before)

        # --- rotate, unfolded
        R("Rotate to landscape (unfolded)", "rotate", [T_ORIENT, T_STATE], rot(1), "display rotation 90")
        R("Rotate back to portrait (unfolded)", "rotate", [T_ORIENT, T_STATE], rot(0), "display rotation 0")
        # --- fold, rotate folded, unfold
        R("Fold", "fold", [T_ORIENT, T_STATE], fold("closed"), "device state CLOSED, outer display")
        R("Rotate to landscape (folded)", "rotate", [T_ORIENT, T_STATE], rot(1), "display rotation 90")
        R("Rotate back to portrait (folded)", "rotate", [T_ORIENT, T_STATE], rot(0), "display rotation 0")
        R("Unfold", "fold", [T_ORIENT, T_STATE], fold("open"), "device state OPENED, inner display")
        R("Half-open (tabletop posture)", "posture", [T_STATE], fold("half"), "device state HALF_OPENED")
        R("Fully open again", "posture", [T_STATE], fold("open"), "device state OPENED")
        # --- combinations
        R("Combination: rotate, then fold", "rotate", [T_COMBO], rot(3), "display rotation 270")
        R("Combination: fold while rotated", "fold", [T_COMBO], fold("closed"), "device state CLOSED")
        R("Combination: unfold while rotated", "fold", [T_COMBO], fold("open"), "device state OPENED")


        def rot_after_unfold(before):
            # Unfolding usually resets the rotation to 0 on its own. Rotate
            # whichever way is a real change, so this step always tests one.
            return self.t_rotate(1 if before["display"]["rotation"] == 0 else 0, before)

        R("Combination: rotate after unfolding", "rotate", [T_COMBO], rot_after_unfold,
          "display rotates (to 90 if it is upright, otherwise back to 0)")
        self.sh("wm user-rotation lock 0")  # back to upright for the next steps; not a judged step
        self.wait_stable()
        # --- density (not a Google test id)
        st = self.read_state()
        dens = st["display"]["density"] or 0
        R("Extra: display density change", "density", [X_DENSITY],
          lambda before: self.t_density(int(dens * 1.15) if dens else None, before), "display density +15%")
        R("Extra: display density reset", "density", [X_DENSITY],
          lambda before: self.t_density(None, before), "display density back to default")
        # --- split-screen: the app is moved to one half; the other half stays empty
        R("Enter split-screen (app gets one half)", "split", [T_MW], lambda before: self.t_split_enter(before),
          "app in a multi-window task smaller than the display")
        # --- freeform
        R("Relaunch in a freeform window", "freeform-launch", [T_MW], lambda before: self.t_freeform_launch(),
          "app in a freeform window", relaunch=True)
        R("Freeform: resize to a narrow window", "resize", [T_MW],
          lambda before: self.t_resize(before, 0.05, 0.10, 0.45, 0.80), "task bounds 40% x 70% of the display")
        R("Freeform: resize to a wide window", "resize", [T_MW],
          lambda before: self.t_resize(before, 0.05, 0.10, 0.95, 0.55), "task bounds 90% x 45% of the display")
        R("Combination: resize, then rotate", "rotate", [T_MW, T_COMBO], rot(1), "display rotation 90")
        R("Combination: rotate back (freeform)", "rotate", [T_MW, T_COMBO], rot(0), "display rotation 0")
        R("Freeform: second app takes focus", "second-app", [T_MW, T_FOCUS],
          lambda before: self.t_second_app(), "another app is focused in its own window; this app stays visible")
        if not has_fold:
            for s in self.steps:
                if s["kind"] in ("fold", "posture") and s["status"] == "not-exercised" and not s["reason"]:
                    s["reason"] = nofold

    def cleanup(self) -> List[str]:
        """Put the device back. Every command is tried even when an earlier
        one fails. Returns what still differs from the state recorded in
        prepare_device (empty when all of it is back)."""
        self.progress("restoring device settings")
        cmds = []
        if self.package:
            cmds.append("am force-stop " + self.package)
        cmds += ["am force-stop com.android.settings", "wm density reset", "wm user-rotation lock 0"]
        if self.device_state_overridden:
            cmds.append("cmd device_state state reset")
        for cmd in cmds:
            try:
                self.sh(cmd, timeout=20)
            except Exception:
                pass
        try:
            if self.adb.serial.startswith("emulator-") and self.initial.get("device_state") is not None:
                want = self.device_states.get(self.initial["device_state"])
                emu = {"OPENED": ["unfold"], "CLOSED": ["fold"], "HALF_OPENED": ["posture", "2"]}.get(want)
                now = parsers.parse_device_state(self.adb.shell("cmd device_state print-state", record=False).out)
                if emu and now != self.initial["device_state"]:
                    self.adb.emu(*emu)
                    self.sleep(1.5)
                    self.sh("input keyevent KEYCODE_WAKEUP")
                    self.sh("wm dismiss-keyguard")
        except Exception:
            pass
        for cmd in list(reversed(self.restore)) + ["rm -f /sdcard/hingeprobe_ui.xml"]:
            try:
                self.sh(cmd, timeout=20)
            except Exception:
                pass
        # Remove the app only when this run put it there. An app that was
        # already installed (and has now been replaced by `install -r`) is
        # left alone: its data is the user's.
        if self.installed_by_run and not self.keep_installed:
            try:
                self.progress("uninstalling %s (it was not installed before this run; "
                              "--keep-installed leaves it)" % self.package)
                self.uninstalled = "Success" in self.adb.run("uninstall", self.package, timeout=60).out
            except Exception:
                self.uninstalled = False
        try:
            return self.verify_restored()
        except Exception as e:
            return ["could not check the device after restoring (%s)" % e]

    def verify_restored(self) -> List[str]:
        """Compare the device with what prepare_device recorded."""
        if not self.initial:
            return []
        left = []
        self.sleep(1.0)
        disp = parsers.parse_display(self.adb.shell("dumpsys window displays", record=False).out)
        dens = parsers.parse_wm_density(self.adb.shell("wm density", record=False).out)
        ds = parsers.parse_device_state(self.adb.shell("cmd device_state print-state", record=False).out)
        if dens["override"] != self.initial["density_override"]:
            left.append("density override is %s, was %s (`adb shell wm density reset`)"
                        % (dens["override"], self.initial["density_override"]))
        if self.initial["device_state"] is not None and ds != self.initial["device_state"]:
            left.append("device state is %s, was %s (`adb emu unfold` or `adb emu fold`)" % (
                self.device_states.get(ds, ds), self.device_states.get(self.initial["device_state"])))
        if disp["user_rotation_mode"] != self.initial["user_rotation_mode"]:
            left.append("rotation mode is %s, was %s (`adb shell wm user-rotation free`)"
                        % (disp["user_rotation_mode"], self.initial["user_rotation_mode"]))
        for (ns, key), old in self.initial["settings"].items():
            now = self.adb.shell("settings get %s %s" % (ns, key), record=False).out.strip()
            if now != old:
                left.append("setting %s/%s is %s, was %s" % (ns, key, now, old))
        return left
