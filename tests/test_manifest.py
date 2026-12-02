"""Manifest tests against manifests taken from real APKs built for this
project (tests/fixtures/manifest)."""

import os
import unittest

from hingeprobe import axml, manifest as m, oracles

FIX = os.path.join(os.path.dirname(__file__), "fixtures", "manifest")


def text(name):
    with open(os.path.join(FIX, name), encoding="utf-8") as f:
        return f.read()


def binary(name):
    with open(os.path.join(FIX, name), "rb") as f:
        return f.read()


class BothParsersAgree(unittest.TestCase):
    """aapt2's text dump and the built-in binary XML reader must give the
    same summary for the same APK."""

    def check(self, stem):
        a = m.summarise(m.parse_aapt_xmltree(text(stem + "_aapt2_xmltree.txt")), "x")
        b = m.summarise(axml.parse_axml(binary(stem + "_AndroidManifest.bin")), "x")
        self.assertEqual(a, b)
        return a

    def test_flutter_default(self):
        s = self.check("subject_a")
        self.assertEqual(s["package"], "dev.hingeprobe.subject_app")
        self.assertEqual(s["target_sdk"], 36)
        act = s["activities"][0]
        self.assertTrue(act["launcher"])
        self.assertIsNone(act["screenOrientation"])
        self.assertEqual(act["configChanges_raw"], "0x40003fb4")
        for c in m.ADAPTIVE_CONFIG_CHANGES:
            self.assertIn(c, act["configChanges"])

    def test_headroom(self):
        s = self.check("headroom")
        self.assertEqual(s["package"], "com.umer9538.headroom_example")
        self.assertEqual((s["min_sdk"], s["target_sdk"]), (29, 36))

    def test_react_native_default(self):
        s = self.check("subject_e_rn")
        act = [a for a in s["activities"] if a["launcher"]][0]
        self.assertNotIn("density", act["configChanges"])
        self.assertIn("screenSize", act["configChanges"])

    def test_restrictions(self):
        s = self.check("subject_s")
        act = [a for a in s["activities"] if a["launcher"]][0]
        self.assertEqual(act["screenOrientation"], "portrait")
        self.assertIs(act["resizeableActivity"], False)
        self.assertAlmostEqual(act["maxAspectRatio"], 1.8, places=3)


class StaticOracle(unittest.TestCase):
    def summary(self, stem):
        return m.summarise(axml.parse_axml(binary(stem + "_AndroidManifest.bin")), "built-in")

    def test_clean_manifest_passes(self):
        r = oracles.static_oracle(self.summary("subject_a"))
        self.assertEqual(r["status"], "pass")
        self.assertEqual(r["evidence"]["restrictions"], [])

    def test_runtime_lock_is_noted(self):
        r = oracles.static_oracle(self.summary("subject_a"), ["SCREEN_ORIENTATION_PORTRAIT"])
        self.assertEqual(r["status"], "pass")
        self.assertTrue(any("not in the manifest" in n for n in r["evidence"]["notes"]))

    def test_restrictions_are_cannot_judge_not_fail(self):
        r = oracles.static_oracle(self.summary("subject_s"))
        self.assertEqual(r["status"], "cannot-judge")
        joined = " ".join(r["evidence"]["restrictions"])
        self.assertIn("screenOrientation=portrait", joined)
        self.assertIn("resizeableActivity=false", joined)
        self.assertIn("maxAspectRatio", joined)

    def test_missing_density_is_noted(self):
        r = oracles.static_oracle(self.summary("subject_e_rn"))
        self.assertTrue(any("density" in n and "recreates" in n for n in r["evidence"]["notes"]))

    def test_no_apk(self):
        self.assertEqual(oracles.static_oracle(None)["status"], "cannot-judge")


def _el(tag, attrs=None, children=()):
    return {"tag": tag, "attrs": attrs or {}, "children": list(children)}


def _launcher_filter():
    return _el("intent-filter", {}, [_el("action", {"name": "android.intent.action.MAIN"}),
                                     _el("category", {"name": "android.intent.category.LAUNCHER"})])


class RunningActivity(unittest.TestCase):
    """Which manifest entry belongs to the Activity that is on top.

    The tree below is written by hand in the shape both parsers produce. It
    mirrors a layout seen in a real app (Fossify Notes 1.7.0): the launcher
    entries are activity-aliases of a splash Activity, which starts a main
    Activity; a third Activity is locked to portrait."""

    def setUp(self):
        self.man = m.summarise(_el("manifest", {"package": "org.example.app"}, [
            _el("application", {}, [
                _el("activity", {"name": ".Splash"}),
                _el("activity", {"name": "org.example.app.Main", "configChanges": 0x0480}),
                _el("activity", {"name": ".Widget", "screenOrientation": 1}),
                _el("activity-alias", {"name": ".Splash.Red", "targetActivity": ".Splash"}, [_launcher_filter()]),
                _el("activity-alias", {"name": ".Splash.Blue", "targetActivity": ".Splash"}, [_launcher_filter()]),
            ])]), "test")

    def test_orientation_of_the_activity_on_top(self):
        f = m.activity_orientation
        self.assertEqual(f(self.man, "org.example.app/.Main"), "unspecified")
        self.assertEqual(f(self.man, "org.example.app/org.example.app.Widget"), "portrait")
        self.assertEqual(f(self.man, "org.example.app/.Splash.Red"), "unspecified")   # alias -> target

    def test_unknown_is_none_not_unspecified(self):
        f = m.activity_orientation
        self.assertIsNone(f(None, "org.example.app/.Main"))            # package-name target, no APK
        self.assertIsNone(f(self.man, "org.example.app/.NotListed"))
        self.assertIsNone(f(self.man, None))

    def test_aliases_give_one_launcher_note(self):
        r = oracles.static_oracle(self.man)
        notes = [n for n in r["evidence"]["notes"] if "configChanges" in n]
        self.assertEqual(len(notes), 1, notes)
        self.assertTrue(notes[0].startswith("Splash "))
        self.assertEqual(r["evidence"]["launcher_activity"]["name"], "org.example.app.Splash")

    def test_runtime_lock_only_called_in_code_for_an_undeclared_activity(self):
        # nothing fixed was seen on an Activity without a manifest orientation
        r = oracles.static_oracle(self.man, ["SCREEN_ORIENTATION_PORTRAIT"], runtime_in_code=[])
        self.assertFalse(any("not in the manifest" in n for n in r["evidence"]["notes"]))
        r = oracles.static_oracle(self.man, ["SCREEN_ORIENTATION_PORTRAIT"],
                                  runtime_in_code=["SCREEN_ORIENTATION_PORTRAIT"])
        self.assertTrue(any("not in the manifest" in n for n in r["evidence"]["notes"]))


class Decoding(unittest.TestCase):
    def test_config_changes(self):
        self.assertEqual(m.decode_config_changes(0x0480), ["orientation", "screenSize"])
        self.assertIn("density", m.decode_config_changes(0x40003fb4))

    def test_not_axml(self):
        with self.assertRaises(axml.AxmlError):
            axml.parse_axml(b"<manifest/>")


if __name__ == "__main__":
    unittest.main()
