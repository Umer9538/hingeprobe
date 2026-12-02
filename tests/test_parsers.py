"""Parser tests. Every input file under tests/fixtures was recorded from a
real run (see tests/fixtures/README.md); nothing here is hand-written
device output."""

import os
import unittest

from hingeprobe import parsers as p

FIX = os.path.join(os.path.dirname(__file__), "fixtures")
PKG = "dev.hingeprobe.subject_app"


def fx(*parts):
    with open(os.path.join(FIX, *parts), encoding="utf-8") as f:
        return f.read()


class WmTests(unittest.TestCase):
    def test_wm_size(self):
        self.assertEqual(p.parse_wm_size(fx("device", "wm_size_unfolded.txt")),
                         {"physical": (2076, 2152), "override": None})
        self.assertEqual(p.parse_wm_size(fx("device", "wm_size_folded.txt"))["physical"], (1080, 2424))

    def test_wm_density(self):
        self.assertEqual(p.parse_wm_density(fx("device", "wm_density.txt")), {"physical": 390, "override": None})
        self.assertEqual(p.parse_wm_density(fx("device", "wm_density_override.txt")),
                         {"physical": 390, "override": 448})

    def test_garbage(self):
        self.assertEqual(p.parse_wm_size("error: closed"), {"physical": None, "override": None})


class DeviceStateTests(unittest.TestCase):
    def test_states(self):
        self.assertEqual(p.parse_device_states(fx("device", "device_state_print_states.txt")),
                         {0: "CLOSED", 1: "HALF_OPENED", 2: "OPENED", 3: "REAR_DISPLAY_MODE"})

    def test_state(self):
        self.assertEqual(p.parse_device_state(fx("device", "device_state_closed.txt")), 0)
        self.assertEqual(p.parse_device_state(fx("device", "device_state_half_opened.txt")), 1)
        self.assertIsNone(p.parse_device_state(""))


class DisplayTests(unittest.TestCase):
    def test_unfolded(self):
        d = p.parse_display(fx("device", "window_displays_unfolded_rot0.txt"))
        self.assertEqual((d["init"], d["cur"], d["density"], d["rotation"]), ((2076, 2152), (2076, 2152), 390, 0))
        self.assertEqual(d["user_rotation_mode"], "USER_ROTATION_LOCKED")

    def test_rotated(self):
        d = p.parse_display(fx("device", "window_displays_unfolded_rot90.txt"))
        self.assertEqual((d["init"], d["cur"], d["rotation"]), ((2076, 2152), (2152, 2076), 1))

    def test_folded(self):
        d = p.parse_display(fx("device", "window_displays_folded_rot0.txt"))
        self.assertEqual((d["init"], d["cur"], d["rotation"]), ((1080, 2424), (1080, 2424), 0))

    def test_density_override(self):
        d = p.parse_display(fx("device", "window_displays_density_override.txt"))
        self.assertEqual(d["density"], 448)

    def test_smallest_width(self):
        self.assertAlmostEqual(p.smallest_width_dp((2076, 2152), 390), 851.7, places=1)
        self.assertAlmostEqual(p.smallest_width_dp((1080, 2424), 390), 443.1, places=1)


class ActivityTests(unittest.TestCase):
    def test_fullscreen(self):
        a = p.parse_activity(fx("device", "activity_fullscreen_c.txt"), PKG)
        self.assertEqual(a["component"], PKG + "/.MainActivity")
        self.assertEqual(a["state"], "RESUMED")
        self.assertTrue(a["visible"])
        self.assertEqual(a["bounds"], (0, 0, 2076, 2152))
        self.assertEqual(a["windowing_mode"], "fullscreen")
        self.assertEqual((a["sw_dp"], a["density"], a["config_orientation"]), (852, 390, "port"))
        self.assertEqual(a["requested_orientation"], "SCREEN_ORIENTATION_UNSPECIFIED")
        self.assertIs(a["bounds_letterboxed"], False)
        self.assertIsInstance(a["pid"], int)
        self.assertEqual(a["config_changes"], 0x40007fff)

    def test_split(self):
        a = p.parse_activity(fx("device", "activity_split_c.txt"), PKG)
        self.assertEqual(a["windowing_mode"], "multi-window")
        self.assertEqual(a["bounds"], (1048, 0, 2076, 2152))
        self.assertEqual(a["max_bounds"], (0, 0, 2076, 2152))

    def test_freeform(self):
        a = p.parse_activity(fx("device", "activity_freeform_wide_c.txt"), PKG)
        self.assertEqual(a["windowing_mode"], "freeform")
        self.assertEqual(a["bounds"], (103, 215, 1972, 1183))
        self.assertEqual(a["config_orientation"], "land")

    def test_portrait_lock_requested(self):
        a = p.parse_activity(fx("device", "activity_b_folded_portrait_lock.txt"), PKG)
        self.assertEqual(a["requested_orientation"], "SCREEN_ORIENTATION_PORTRAIT")
        self.assertTrue(p.is_fixed_orientation(a["requested_orientation"]))
        self.assertFalse(p.is_fixed_orientation("SCREEN_ORIENTATION_UNSPECIFIED"))

    def test_letterboxed(self):
        a = p.parse_activity(fx("device", "activity_b_letterboxed_compat.txt"), PKG)
        self.assertIs(a["bounds_letterboxed"], True)
        w, h = a["bounds"][2] - a["bounds"][0], a["bounds"][3] - a["bounds"][1]
        self.assertLess(w, h)  # still portrait-shaped on a landscape display

    def test_other_package_is_none(self):
        self.assertIsNone(p.parse_activity(fx("device", "activity_fullscreen_c.txt"), "com.example.absent"))

    def test_resumed_and_keyguard(self):
        text = fx("device", "activity_fullscreen_c.txt")
        self.assertEqual(p.parse_resumed(text)["top_resumed"], PKG + "/.MainActivity")
        self.assertIs(p.parse_keyguard_showing(text), False)
        self.assertIs(p.parse_keyguard_showing(fx("device", "activity_keyguard_after_fold.txt")), True)

    def test_second_app_focused(self):
        text = fx("device", "activity_freeform_second_app.txt")
        self.assertEqual(p.parse_resumed(text)["top_resumed"], "com.android.settings/.Settings")
        a = p.parse_activity(text, PKG)
        self.assertEqual(a["state"], "RESUMED")  # multi-resume: still resumed without focus


class Android13ActivityTests(unittest.TestCase):
    """ActivityRecord text from a Pixel 4a on Android 13 (API 33)."""

    def test_component_has_no_trailing_brace(self):
        # Android 13 prints "ActivityRecord{8c345d9 u0 pkg/.MainActivity} t1026}"
        a = p.parse_activity(fx("device", "activity_api33_split_c.txt"), PKG)
        self.assertEqual(a["component"], PKG + "/.MainActivity")
        self.assertEqual(a["task_id"], 1026)
        self.assertEqual(a["windowing_mode"], "multi-window")
        self.assertIs(a["reported_drawn"], True)

    def test_freeform_task_that_is_never_shown(self):
        # `am start --windowingMode 5` on a phone: the record says freeform,
        # but the Activity is stopped and invisible
        a = p.parse_activity(fx("device", "activity_api33_freeform_not_shown.txt"), PKG)
        self.assertEqual((a["windowing_mode"], a["state"], a["visible"], a["reported_drawn"]),
                         ("freeform", "STOPPED", False, False))

    def test_resumed_line_with_android_13_brace(self):
        r = p.parse_resumed("  ResumedActivity: ActivityRecord{1a2b3c u0 com.android.settings/.Settings} t7}\n"
                            "  topResumedActivity=ActivityRecord{1a2b3c u0 com.android.settings/.Settings} t7}\n")
        self.assertEqual(r["top_resumed"], "com.android.settings/.Settings")


class TaskAndWindowTests(unittest.TestCase):
    def test_tasks(self):
        tasks = p.parse_tasks(fx("device", "am_stack_list_split.txt"), PKG)
        byid = {t["task_id"]: t for t in tasks}
        self.assertEqual(byid[21]["bounds"], (1048, 0, 2076, 2152))
        tasks = p.parse_tasks(fx("device", "am_stack_list_freeform.txt"), PKG)
        self.assertEqual(tasks[0]["bounds"], (103, 215, 1972, 1183))

    def test_window(self):
        w = p.parse_app_window(fx("device", "window_windows_fullscreen.txt"), PKG)
        self.assertEqual((w["type"], w["frame"]), ("BASE_APPLICATION", (0, 0, 2076, 2152)))
        w = p.parse_app_window(fx("device", "window_windows_freeform.txt"), PKG)
        self.assertEqual(w["frame"], (103, 215, 1972, 1183))
        self.assertIsNone(p.parse_app_window(fx("device", "window_windows_fullscreen.txt"), "com.example.absent"))

    def test_ime(self):
        self.assertIs(p.parse_ime_shown(fx("device", "input_method_hidden_lines600-660.txt")), False)
        self.assertIsNone(p.parse_ime_shown("nothing here"))

    def test_wakefulness(self):
        self.assertEqual(p.parse_wakefulness(fx("device", "power_awake_first30.txt")), "Awake")
        self.assertEqual(p.parse_wakefulness("  mWakefulness=Asleep\n"), "Asleep")


class UiTests(unittest.TestCase):
    def test_flutter_tree(self):
        nodes = p.parse_ui(fx("ui", "subject_c_seeded_fullscreen.xml"), PKG)
        fields = p.editable_nodes(nodes)
        self.assertEqual([f["text"] for f in fields], ["hp48213"])
        self.assertIn("hp48213", p.all_text(nodes))
        idx = p.main_scrollable(nodes)
        self.assertTrue(nodes[idx]["scrollable"])
        labels = p.scroll_labels(nodes)
        self.assertEqual(labels[0], "Row 21")
        self.assertNotIn("Row 0", labels)
        self.assertNotIn("Subject form", labels)  # the app bar title is outside the list

    def test_windows_dump(self):
        # `uiautomator dump --windows` with two apps on screen
        text = fx("ui", "windows_dump_two_apps.xml")
        mine = p.parse_ui(text, PKG)
        self.assertTrue(mine)
        self.assertTrue(all(n["package"] == PKG for n in mine))
        self.assertEqual(p.scroll_labels(mine)[0], "Row 0")
        everything = p.parse_ui(text)
        self.assertIn("com.android.settings", {n["package"] for n in everything})

    def test_no_semantics_fields(self):
        nodes = p.parse_ui(fx("ui", "subject_b_counter.xml"), PKG)
        self.assertEqual(p.editable_nodes(nodes), [])
        self.assertIsNone(p.main_scrollable(nodes))

    def test_not_xml(self):
        self.assertIsNone(p.parse_ui("ERROR: could not get idle state."))
        self.assertIsNone(p.parse_ui("<hierarchy><node"))

    def test_bounds(self):
        self.assertEqual(p.parse_bounds("[39,312][2037,448]"), (39, 312, 2037, 448))
        self.assertIsNone(p.parse_bounds(""))


class LogcatTests(unittest.TestCase):
    def test_quiet_rotation(self):
        log = p.parse_logcat(fx("device", "logcat_rotate_quiet.txt"), PKG)
        self.assertEqual(log["crashes"], [])
        self.assertEqual(log["anrs"], [])
        self.assertEqual(log["recreate_events"], [])
        self.assertEqual(log["proc_deaths"], [])
        self.assertGreaterEqual(log["config_changes"], 1)

    def test_crash(self):
        log = p.parse_logcat(fx("device", "logcat_am_crash.txt"), PKG)
        self.assertTrue(log["crashes"])
        self.assertTrue(any(e["tag"] == "am_crash" for e in log["crashes"]))
        self.assertTrue(log["proc_deaths"] or log["kills"])
        # the same log read for another package must stay clean
        other = p.parse_logcat(fx("device", "logcat_am_crash.txt"), "com.example.absent")
        self.assertEqual(other["crashes"], [])

    def test_recreation_events(self):
        # Settings (a native app) recreated on `wm density 448`
        text = fx("device", "logcat_settings_density_recreate.txt")
        log = p.parse_logcat(text, "com.android.settings", ["100555595"])
        tags = [e["tag"] for e in log["recreate_events"]]
        self.assertIn("wm_relaunch_resume_activity", tags)   # written by system_server, names the component
        self.assertIn("wm_on_destroy_called", tags)          # written by the app, matched by token
        self.assertIn("wm_on_create_called", tags)
        self.assertEqual(log["crashes"], [])
        # without the token only the system_server line is attributable
        log = p.parse_logcat(text, "com.android.settings")
        self.assertEqual([e["tag"] for e in log["recreate_events"]], ["wm_relaunch_resume_activity"])
        # the launcher was recreated in the same log; it must not be attributed to Settings
        self.assertFalse(any("nexuslauncher" in e["message"] for e in log["lifecycle"]))

    def test_secondary_process_is_not_followed(self):
        # line shape copied from the recorded am_proc_start lines, with a ":remote" process name
        line = ("12-02 04:21:48.073   645   674 I am_proc_start: "
                "[0,8226,10158,dev.hingeprobe.subject_app:remote,service,{x/y}]\n")
        self.assertEqual(p.parse_logcat(line, PKG)["proc_starts"], [])
        line = line.replace(":remote", "")
        self.assertEqual(len(p.parse_logcat(line, PKG)["proc_starts"]), 1)

    def test_package_prefix_does_not_match(self):
        line = "12-02 04:21:48.073   645   674 I am_proc_start: [0,8226,10158,dev.hingeprobe.subject_app2,x,{y}]\n"
        self.assertEqual(p.parse_logcat(line, PKG)["proc_starts"], [])


class MiscTests(unittest.TestCase):
    def test_emulator_version(self):
        self.assertEqual(p.parse_emulator_version(fx("host", "emulator_version.txt")), "36.5.10.0")

    def test_display_ids(self):
        ids = p.parse_display_ids(fx("device", "surfaceflinger_display_id.txt"))
        self.assertEqual(len(ids), 2)
        self.assertTrue(all(i.isdigit() for i in ids))


if __name__ == "__main__":
    unittest.main()
