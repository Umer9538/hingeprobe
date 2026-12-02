"""CLI tests that need no device."""

import contextlib
import io
import json
import os
import unittest

from hingeprobe import cli

FIX = os.path.join(os.path.dirname(__file__), "fixtures")


class Cli(unittest.TestCase):
    def test_missing_apk_is_exit_2(self):
        err = io.StringIO()
        with contextlib.redirect_stderr(err):
            code = cli.main(["manifest", "/nonexistent/app.apk"])
        self.assertEqual(code, cli.EXIT_ERROR)

    def test_no_command_prints_help(self):
        out = io.StringIO()
        with contextlib.redirect_stdout(out):
            code = cli.main([])
        self.assertEqual(code, cli.EXIT_ERROR)
        self.assertIn("run", out.getvalue())

    def _fake_adb(self, d):
        """A stand-in adb that lists one phone (no emulator), answers getprop
        like a physical device, and logs every call."""
        import stat
        fake = os.path.join(d, "adb")
        log = os.path.join(d, "calls.log")
        with open(fake, "w") as f:
            f.write("#!/bin/sh\n"
                    "echo \"$@\" >> '%s'\n"
                    "if [ \"$1\" = devices ]; then printf 'List of devices attached\\nPHYSICAL0001\\tdevice\\n'; fi\n"
                    "case \"$*\" in *'getprop ro.product.model'*) echo 'Some Phone';; esac\n"
                    "exit 0\n" % log)
        os.chmod(fake, os.stat(fake).st_mode | stat.S_IEXEC)
        return fake, log

    def test_pick_serial_never_picks_a_physical_device(self):
        import tempfile
        with tempfile.TemporaryDirectory() as d:
            fake, _ = self._fake_adb(d)
            serial, err = cli.pick_serial(fake, None)
            self.assertIsNone(serial)
            self.assertIn("no running emulator", err)
            serial, err = cli.pick_serial(fake, "emulator-5554")
            self.assertIsNone(serial)

    def test_physical_device_is_refused_before_anything_is_changed(self):
        import tempfile
        with tempfile.TemporaryDirectory() as d:
            fake, log = self._fake_adb(d)
            err = io.StringIO()
            with contextlib.redirect_stderr(err):
                code = cli.main(["run", "com.example.app", "--serial", "PHYSICAL0001", "--adb", fake,
                                 "--out", os.path.join(d, "out"), "-q"])
            self.assertEqual(code, cli.EXIT_ERROR)
            self.assertIn("physical device", err.getvalue())
            self.assertIn("--allow-physical", err.getvalue())
            with open(log) as f:
                calls = f.read()
            for word in ("install", " am ", " wm ", "input ", "settings put", " emu ", "svc ", "logcat -c"):
                self.assertNotIn(word, calls, "ran %r on a physical device: %s" % (word, calls))

    def test_render(self):
        import glob
        reports = sorted(glob.glob(os.path.join(os.path.dirname(os.path.dirname(__file__)),
                                                "examples", "*", "run1", "report.json")))
        self.assertTrue(reports)
        out = io.StringIO()
        with contextlib.redirect_stdout(out):
            code = cli.main(["render", reports[0]])
        self.assertEqual(code, 0)
        self.assertIn("# hingeprobe report", out.getvalue())

    def test_render_and_manifest_refuse_bad_files_without_a_traceback(self):
        import tempfile
        with tempfile.TemporaryDirectory() as d:
            bad = os.path.join(d, "x.apk")
            with open(bad, "w") as f:
                f.write("not an apk, not json\n")
            for argv, word in ((["render", bad], "not a hingeprobe report"),
                               (["render", os.path.join(d, "missing.json")], "cannot read"),
                               (["manifest", bad], "could not read a manifest")):
                err = io.StringIO()
                with contextlib.redirect_stderr(err):
                    self.assertEqual(cli.main(argv), cli.EXIT_ERROR, argv)
                self.assertIn(word, err.getvalue())


if __name__ == "__main__":
    unittest.main()
