"""Runner logic that can be checked without a device. The adb layer is
replaced by a small stand-in that answers from a dict; the display and
device-state texts it returns are the recorded fixtures."""

import os
import tempfile
import unittest

from hingeprobe import runner as rn

FIX = os.path.join(os.path.dirname(__file__), "fixtures", "device")
PKG = "dev.hingeprobe.subject_app"


def fx(name):
    with open(os.path.join(FIX, name), encoding="utf-8") as f:
        return f.read()


class Res:
    def __init__(self, out=""):
        self.out, self.err, self.rc, self.raw, self.seconds = out, "", 0, out.encode(), 0.0


class FakeAdb:
    """Answers `adb shell <cmd>` by longest matching prefix; records all."""
    serial = "emulator-5554"
    adb_path = "adb"

    def __init__(self, answers=None):
        self.answers = dict(answers or {})
        self.sent = []
        self.log = []

    def shell(self, command, timeout=60, record=True):
        self.sent.append(command)
        best = ""
        for k in self.answers:
            if command.startswith(k) and len(k) > len(best):
                best = k
        v = self.answers.get(best, "")
        return Res(v(command) if callable(v) else v)

    def run(self, *args, **kw):
        self.sent.append(" ".join(args))
        return Res("")

    def emu(self, *args):
        self.sent.append("emu " + " ".join(args))
        return Res("OK")

    def getprop(self, name):
        return ""


def make(answers=None, **kw):
    r = rn.Runner(FakeAdb(answers), tempfile.mkdtemp(prefix="hingeprobe-test-"), package=PKG, settle=0, **kw)
    r.sleep = lambda seconds: None
    r.device_states = {0: "CLOSED", 1: "HALF_OPENED", 2: "OPENED"}
    return r


def state(device_state, init=(2076, 2152), density=390, rotation=0):
    return {"display": {"init": init, "cur": init, "density": density, "rotation": rotation},
            "device_state": {"id": device_state, "name": {0: "CLOSED", 1: "HALF_OPENED", 2: "OPENED"}[device_state]},
            "activity": None, "pid": 1}


class Transitions(unittest.TestCase):
    def test_unfold_when_already_open_is_not_exercised(self):
        # e.g. "Fully open again" after a half-open that the device refused
        r = make()
        r.wait_stable = lambda timeout=12.0: state(2)
        out = r.t_fold("open", state(2))
        self.assertFalse(out["verified"])
        self.assertTrue(out["noop"])
        self.assertIn("already OPENED", out["verify"])

    def test_fold_needs_the_display_to_change(self):
        r = make()
        r.wait_stable = lambda timeout=12.0: state(0)          # state says CLOSED, panel did not switch
        self.assertFalse(r.t_fold("closed", state(2))["verified"])
        r.wait_stable = lambda timeout=12.0: state(0, init=(1080, 2424))
        self.assertTrue(r.t_fold("closed", state(2))["verified"])

    def test_half_open_from_open_is_exercised(self):
        r = make()
        r.wait_stable = lambda timeout=12.0: state(1)
        self.assertTrue(r.t_fold("half", state(2))["verified"])

    def test_density_reset_that_changes_nothing_is_not_exercised(self):
        # the density change before it did not take, so the reset is a no-op
        r = make({"wm density": fx("wm_density.txt")})
        r.wait_stable = lambda timeout=12.0: state(2, density=390)
        out = r.t_density(None, state(2, density=390))
        self.assertFalse(out["verified"])
        self.assertTrue(out["noop"])

    def test_density_change_is_verified_against_the_display(self):
        r = make({"wm density": fx("wm_density_override.txt")})
        r.wait_stable = lambda timeout=12.0: state(2, density=448)
        self.assertTrue(r.t_density(448, state(2, density=390))["verified"])
        r.wait_stable = lambda timeout=12.0: state(2, density=390)   # command had no effect
        self.assertFalse(r.t_density(448, state(2, density=390))["verified"])

    def test_density_unreadable_is_not_exercised(self):
        r = make({"wm density": "error"})
        r.wait_stable = lambda timeout=12.0: state(2, density=None)
        self.assertFalse(r.t_density(None, state(2, density=None))["verified"])


class Skip(unittest.TestCase):
    def test_kind_name_is_not_an_id_fragment(self):
        r = make(skip=["rotate"])
        self.assertTrue(r.skipped("rotate", "01-rotate-to-landscape-unfolded"))
        # a fold step whose id happens to contain the word
        self.assertFalse(r.skipped("fold", "10-combination-fold-while-rotated"))

    def test_fold_does_not_take_rotate_then_fold(self):
        r = make(skip=["fold"])
        self.assertTrue(r.skipped("fold", "06-unfold"))
        self.assertFalse(r.skipped("rotate", "09-combination-rotate-then-fold"))

    def test_id_fragment(self):
        r = make(skip=["13-extra", "tabletop"])
        self.assertTrue(r.skipped("density", "13-extra-display-density-change"))
        self.assertFalse(r.skipped("density", "14-extra-display-density-reset"))
        self.assertTrue(r.skipped("posture", "07-half-open-tabletop-posture"))

    def test_every_kind_in_the_plan_is_known(self):
        import inspect
        import re
        kinds = set(re.findall(r'R\("[^"]+", "([a-z-]+)"', inspect.getsource(rn.Runner.run_plan)))
        self.assertEqual(kinds, set(rn.STEP_KINDS))


class Reseed(unittest.TestCase):
    """After a step that lost the text, the token is typed again. If that
    cannot be read back, later steps must try again instead of staying
    cannot-judge (Pixel 8 run of subject D, steps 12 and 15)."""

    def cont(self, text_status):
        return {"evidence": {"text_status": text_status, "scroll_status": "cannot-judge"}}

    def test_retries_when_an_earlier_retype_was_not_read_back(self):
        r = make()
        calls = []

        def fake_seed_text():
            calls.append(1)
            r.seed["text_ok"] = len(calls) >= 2      # second try works
        r.seed_text = fake_seed_text
        r.text_was_seeded = True
        r.seed = {"token": "hp48213", "text_ok": True}
        r.reseed_after(self.cont("fail"), [])        # typed again, not read back
        self.assertFalse(r.seed["text_ok"])
        notes = r.reseed_after(self.cont("cannot-judge"), [])
        self.assertEqual(len(calls), 2)
        self.assertTrue(r.seed["text_ok"])
        self.assertIn("typed it once more", notes[0])

    def test_never_retypes_in_an_app_where_typing_never_worked(self):
        # e.g. a calculator field: typing every step would only pile up input
        r = make()
        r.seed_text = lambda: self.fail("must not type")
        r.seed = {"token": "hp48213", "text_ok": False}
        self.assertEqual(r.reseed_after(self.cont("cannot-judge"), []), [])


class UiDump(unittest.TestCase):
    IDLE = "ERROR: could not get idle state.\n"

    def test_gives_up_faster_after_a_complete_failure(self):
        r = make({"uiautomator dump": self.IDLE})
        self.assertIsNone(r.dump_ui())
        first = len([c for c in r.adb.sent if c.startswith("uiautomator dump")])
        self.assertIsNone(r.dump_ui())
        second = len([c for c in r.adb.sent if c.startswith("uiautomator dump")]) - first
        self.assertEqual((first, second), (3, 1))
        self.assertIn("could not get idle state", r.ui_fail_reason())
        self.assertIn("animation", r.ui_fail_reason())

    def test_recovers_when_a_dump_works_again(self):
        r = make({"uiautomator dump": self.IDLE})
        r.dump_ui()
        r.adb.answers["uiautomator dump"] = "UI hierchary dumped to: /sdcard/hingeprobe_ui.xml\n"
        r.adb.answers["cat /sdcard/hingeprobe_ui.xml"] = "<?xml version='1.0'?><hierarchy rotation=\"0\"></hierarchy>"
        self.assertIn("<hierarchy", r.dump_ui())
        self.assertFalse(r.ui_failed)


class Install(unittest.TestCase):
    """install_and_resolve with the manifest reader stubbed out (the APK is
    an empty temp file)."""

    def run_install(self, installed_before, **kw):
        d = tempfile.mkdtemp(prefix="hingeprobe-test-")
        apk = os.path.join(d, "some dir", "app-release.apk")
        os.makedirs(os.path.dirname(apk))
        open(apk, "wb").close()
        state = {"installed": installed_before}

        class Adb(FakeAdb):
            def run(self, *args, **k):
                self.sent.append(" ".join(args))
                if args[0] == "install":
                    state["installed"] = True
                    return Res("Performing Streamed Install\nSuccess\n")
                if args[0] == "uninstall":
                    return Res("Success\n")
                return Res("")

        adb = Adb({"pm path": lambda c: "package:/data/app/base.apk\n" if state["installed"] else "",
                   "cmd package resolve-activity": "priority=0 preferredOrder=0\n" + PKG + "/.MainActivity\n",
                   "dumpsys package": "    versionName=1.2.3\n"})
        r = rn.Runner(adb, d, apk=apk, settle=0, **kw)
        r.sleep = lambda seconds: None
        real = rn.manifest_mod.read_manifest
        rn.manifest_mod.read_manifest = lambda path: {"package": PKG, "activities": []}
        try:
            app = r.install_and_resolve()
        finally:
            rn.manifest_mod.read_manifest = real
        return r, app, apk

    def test_command_log_has_the_file_name_only(self):
        r, app, apk = self.run_install(False)
        logged = [c["command"] for c in r.adb.log if " install " in c["command"]]
        self.assertEqual(logged, ["adb -s emulator-5554 install -r -t -g app-release.apk"])
        self.assertNotIn(os.path.dirname(apk), repr(r.adb.log))
        self.assertEqual(app["apk"]["file"], "app-release.apk")
        self.assertEqual(app["activity"], PKG + "/.MainActivity")

    def test_no_grant(self):
        r, _, _ = self.run_install(False, grant_permissions=False)
        self.assertTrue(any(c.startswith("install -r -t ") and " -g " not in c for c in r.adb.sent))

    def test_app_put_there_by_the_run_is_removed(self):
        r, _, _ = self.run_install(False)
        r.cleanup()
        self.assertIn("uninstall " + PKG, r.adb.sent)
        self.assertTrue(r.uninstalled)

    def test_app_that_was_already_installed_is_left(self):
        r, app, _ = self.run_install(True)
        r.cleanup()
        self.assertNotIn("uninstall " + PKG, r.adb.sent)
        self.assertTrue(app["apk"]["was_installed_before"])

    def test_keep_installed(self):
        r, _, _ = self.run_install(False, keep_installed=True)
        r.cleanup()
        self.assertNotIn("uninstall " + PKG, r.adb.sent)


class Cleanup(unittest.TestCase):
    def answers(self, **settings):
        base = {"dumpsys window displays": fx("window_displays_unfolded_rot0.txt"),
                "wm density": fx("wm_density.txt"),
                "cmd device_state print-state": "2\n"}
        for k, v in settings.items():
            base["settings get %s" % k.replace("__", " ")] = v + "\n"
        return base

    def test_restores_what_was_found_and_reports_nothing(self):
        r = make(self.answers(system__accelerometer_rotation="1", system__user_rotation="0",
                              global__enable_freeform_support="null", global__stay_on_while_plugged_in="0"))
        r.prepare_device()
        sent_before = len(r.adb.sent)
        left = r.cleanup()
        sent = r.adb.sent[sent_before:]
        self.assertEqual(left, [])
        for cmd in ("am force-stop " + PKG, "wm density reset", "wm user-rotation lock 0",
                    "settings put system accelerometer_rotation 1", "settings put system user_rotation 0",
                    "settings delete global enable_freeform_support",
                    "settings put global stay_on_while_plugged_in 0"):
            self.assertIn(cmd, sent)
        # the rotation lock is lifted by the settings restore, so it must come after
        self.assertLess(sent.index("wm user-rotation lock 0"), sent.index("settings put system accelerometer_rotation 1"))

    def test_keeps_going_when_a_command_raises(self):
        r = make(self.answers(system__accelerometer_rotation="1"))
        r.prepare_device()
        real = r.adb.shell

        def flaky(command, timeout=60, record=True):
            if command == "wm density reset":
                raise OSError("adb went away")
            return real(command, timeout=timeout, record=record)
        r.adb.shell = flaky
        r.cleanup()
        self.assertIn("settings put system accelerometer_rotation 1", r.adb.sent)

    def test_reports_what_is_still_changed(self):
        a = self.answers(system__accelerometer_rotation="1", global__enable_freeform_support="null")
        r = make(a)
        r.prepare_device()
        # afterwards the device still has a density override and the freeform flag
        r.adb.answers["wm density"] = fx("wm_density_override.txt")
        r.adb.answers["settings get global enable_freeform_support"] = "1\n"
        r.adb.answers["cmd device_state print-state"] = "0\n"
        left = " | ".join(r.cleanup())
        self.assertIn("density override", left)
        self.assertIn("enable_freeform_support", left)
        self.assertIn("device state is CLOSED", left)

    def test_compat_override_is_reset(self):
        a = self.answers()
        a["am compat disable"] = "Disabled change 1 for " + PKG + ".\n"
        r = make(a, compat_disable=["UNIVERSAL_RESIZABLE_BY_DEFAULT"])
        r.prepare_device()
        r.cleanup()
        self.assertIn("am compat reset UNIVERSAL_RESIZABLE_BY_DEFAULT " + PKG, r.adb.sent)


if __name__ == "__main__":
    unittest.main()
