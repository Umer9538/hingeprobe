"""Report tests: roll-up to test IDs, the JSON schema, and the Markdown
renderer, checked against the committed example reports (examples/)."""

import glob
import json
import os
import unittest

from hingeprobe import report
from tests import minischema

ROOT = os.path.dirname(os.path.dirname(__file__))
REPORTS = sorted(glob.glob(os.path.join(ROOT, "examples", "*", "run*", "report.json"))
                 + glob.glob(os.path.join(ROOT, "examples", "*", "recheck*", "report.json"))
                 + glob.glob(os.path.join(ROOT, "examples", "P_*", "*", "report.json")))


def load(path):
    with open(path, encoding="utf-8") as f:
        return json.load(f)


def step(sid, tests, status="exercised", **oracles):
    return {"id": sid, "index": 0, "test_ids": tests, "status": status, "notes": [],
            "oracles": {k: {"status": v, "summary": k + " " + v, "evidence": {}} for k, v in oracles.items()}}


class Aggregate(unittest.TestCase):
    def test_fail_wins(self):
        steps = [step("01", ["T-Config_Orientation"], letterbox="pass", orientation_lock="pass"),
                 step("02", ["T-Config_Orientation"], letterbox="fail", orientation_lock="pass")]
        t = report.aggregate_tests(steps)["T-Config_Orientation"]
        self.assertEqual((t["status"], t["pass"], t["fail"]), ("fail", 3, 1))
        self.assertEqual(t["failures"][0]["step"], "02")

    def test_only_relevant_oracles_count(self):
        # a continuity fail must not fail the orientation test
        steps = [step("01", ["T-Config_Orientation", "T-Config_State"], letterbox="pass", orientation_lock="pass",
                      state_continuity="fail")]
        tests = report.aggregate_tests(steps)
        self.assertEqual(tests["T-Config_Orientation"]["status"], "pass")
        self.assertEqual(tests["T-Config_State"]["status"], "fail")

    def test_process_alone_does_not_pass_the_state_test(self):
        # an app with no text field: process survives, continuity cannot be judged
        steps = [step("01", ["T-Config_State"], process="pass", state_continuity="cannot-judge")]
        t = report.aggregate_tests(steps)["T-Config_State"]
        self.assertEqual(t["status"], "cannot-judge")
        self.assertEqual(t["by_oracle"]["process"]["status"], "pass")
        self.assertEqual(t["by_oracle"]["state_continuity"]["status"], "cannot-judge")

    def test_one_cannot_judge_step_does_not_spoil_a_pass(self):
        steps = [step("01", ["T-Config_State"], process="pass", state_continuity="pass"),
                 step("02", ["T-Config_State"], process="pass", state_continuity="cannot-judge")]
        self.assertEqual(report.aggregate_tests(steps)["T-Config_State"]["status"], "pass")

    def test_cannot_judge_only(self):
        steps = [step("01", ["T-Config_State"], state_continuity="cannot-judge")]
        t = report.aggregate_tests(steps)["T-Config_State"]
        self.assertEqual(t["status"], "cannot-judge")

    def test_not_exercised(self):
        steps = [step("01", ["T-Multi-Window_Functionality"], status="not-exercised")]
        t = report.aggregate_tests(steps)["T-Multi-Window_Functionality"]
        self.assertEqual(t["status"], "not-exercised")
        self.assertEqual(t["steps_not_exercised"], ["01"])

    def test_exit_code(self):
        static = {"status": "pass", "summary": "", "evidence": {}}
        ok = [step("01", ["T-Config_State"], process="pass")]
        bad = [step("01", ["T-Config_State"], process="fail")]
        self.assertEqual(report.summarise(ok, report.aggregate_tests(ok), static)["exit_code"], 0)
        self.assertEqual(report.summarise(bad, report.aggregate_tests(bad), static)["exit_code"], 1)

    def test_window_on_top_at_launch_is_an_observation(self):
        # wording as written by the runner when a permission dialog had focus after launch
        s0 = step("00-launch", ["T-Config_Orientation"], letterbox="pass")
        s0["notes"] = ["after launch the focused Activity is com.google.android.permissioncontroller/"
                       "com.android.permissioncontroller.permission.ui.GrantPermissionsActivity, not the app: "
                       "another window is on top of it. The steps still run, but typing and scrolling may not "
                       "reach the app"]
        obs = report.observations([s0], {"evidence": {}}, {})
        self.assertTrue(any(o.startswith("launch: ") and "GrantPermissionsActivity" in o for o in obs))

    def test_cutout_inset_is_listed_as_worth_a_look(self):
        s1 = step("01", ["T-Config_Orientation"], letterbox="pass")
        s1["index"] = 1
        s1["oracles"]["letterbox"]["evidence"] = {"cutout_inset_only": True}
        obs = report.observations([s1], {"evidence": {}}, {})
        self.assertTrue(any(o.startswith("display cutout: in steps 1 ") for o in obs), obs)

    def test_phone_sized_display_is_said(self):
        # reports of the Pixel 8 run (sw411dp in every step); they were made
        # before this line existed, so it is computed here from their steps
        for sub in ("C_flutter_state_kept", "D_flutter_state_lost"):
            rep = load(os.path.join(ROOT, "examples", "P_pixel8_android17", sub, "report.json"))
            obs = report.observations(rep["steps"], rep["static_cross_check"], rep["options"])
            self.assertTrue(any("under 600dp" in o and "sw411dp" in o for o in obs), obs)
        emu = load(os.path.join(ROOT, "examples", "A_flutter_default", "run1", "report.json"))
        obs = report.observations(emu["steps"], emu["static_cross_check"], emu["options"])
        self.assertFalse(any("every step ran on a display under 600dp" in o for o in obs))

    def test_recreation_never_fails_a_test(self):
        for oracles in report.TEST_ORACLES.values():
            self.assertNotIn("recreation", oracles)


class ExampleReports(unittest.TestCase):
    def test_examples_exist(self):
        self.assertGreaterEqual(len(REPORTS), 2, "examples/*/run*/report.json not found")

    def test_schema(self):
        with open(os.path.join(ROOT, "schema", "report.schema.json"), encoding="utf-8") as f:
            schema = json.load(f)
        for path in REPORTS:
            errors = minischema.validate(load(path), schema)
            self.assertEqual(errors, [], "%s: %s" % (path, errors[:5]))

    def test_roll_up_is_reproducible(self):
        # the test-ID table in each committed report can be recomputed from its steps
        for path in REPORTS:
            rep = load(path)
            self.assertEqual(report.aggregate_tests(rep["steps"]), rep["tests"], path)
            self.assertEqual(report.summarise(rep["steps"], rep["tests"], rep["static_cross_check"]),
                             rep["summary"], path)

    def test_markdown_matches_committed(self):
        for path in REPORTS:
            md = os.path.join(os.path.dirname(path), "report.md")
            with open(md, encoding="utf-8") as f:
                self.assertEqual(report.render_markdown(load(path)), f.read(), md)

    def test_markdown_says_what_it_cannot_judge(self):
        text = report.render_markdown(load(REPORTS[0]))
        self.assertIn("## CANNOT JUDGE", text)
        self.assertIn("Evidence, not a verdict", text)
        self.assertIn("Google has not published how it will judge Tier 3", text)
        for tid in ("T-Config_Orientation", "T-Config_State", "T-Config_Combinations",
                    "T-Multi-Window_Functionality", "T-Camera_Preview"):
            self.assertIn(tid, text)

    def test_screenshots_and_state_of_run1_are_committed(self):
        # ui and logcat files are left out of the repository to keep it small
        for path in REPORTS:
            if os.sep + "run1" + os.sep not in path:
                continue
            base = os.path.dirname(path)
            for s in load(path)["steps"]:
                for kind in ("screenshot", "state"):
                    rel = (s.get("evidence") or {}).get(kind)
                    if rel:
                        self.assertTrue(os.path.exists(os.path.join(base, rel)), "%s missing %s" % (path, rel))


class ReadmeTable(unittest.TestCase):
    def test_readme_table_is_generated_from_the_committed_reports(self):
        import importlib.util
        spec = importlib.util.spec_from_file_location(
            "results_table", os.path.join(ROOT, "scripts", "results_table.py"))
        mod = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(mod)
        with open(os.path.join(ROOT, "README.md"), encoding="utf-8") as f:
            readme = f.read()
        a = readme.index(mod.START) + len(mod.START)
        b = readme.index(mod.END)
        self.assertEqual(readme[a:b].strip(), mod.table().strip(),
                         "README results table is stale; run scripts/results_table.py --write")
        want = mod.expectations()
        for path in (os.path.join(ROOT, "README.md"), os.path.join(ROOT, "examples", "README.md")):
            self.assertEqual(mod.between(path, mod.XSTART, mod.XEND), want, path + " claim list is stale")


class Expectations(unittest.TestCase):
    def test_every_claim_about_the_example_runs_holds_in_both_runs(self):
        import contextlib
        import importlib.util
        import io
        spec = importlib.util.spec_from_file_location(
            "check_expectations", os.path.join(ROOT, "scripts", "check_expectations.py"))
        mod = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(mod)
        out = io.StringIO()
        with contextlib.redirect_stdout(out):
            code = mod.main()
        self.assertEqual(code, 0, out.getvalue())


class MiniSchema(unittest.TestCase):
    def test_catches_errors(self):
        schema = {"type": "object", "required": ["a"], "properties": {"a": {"type": "integer", "enum": [1, 2]}}}
        self.assertEqual(minischema.validate({"a": 1}, schema), [])
        self.assertTrue(minischema.validate({}, schema))
        self.assertTrue(minischema.validate({"a": 3}, schema))
        self.assertTrue(minischema.validate({"a": "x"}, schema))
        self.assertTrue(minischema.validate({"a": True}, schema))


if __name__ == "__main__":
    unittest.main()
