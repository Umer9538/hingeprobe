"""Oracle tests. Snapshots are assembled from recorded device output with
the same parsers the runner uses, so each verdict below is the verdict the
tool gives for a state that really occurred on the emulator."""

import os
import unittest

from hingeprobe import image, oracles as o, parsers as p

FIX = os.path.join(os.path.dirname(__file__), "fixtures")
PKG = "dev.hingeprobe.subject_app"


def fx(*parts):
    with open(os.path.join(FIX, *parts), encoding="utf-8") as f:
        return f.read()


def snap(displays, activity, stack=None, windows=None, screenshot=None, package=PKG):
    """Build a snapshot the way Runner.read_state does."""
    act = p.parse_activity(fx("device", activity), package)
    task = None
    if stack:
        for t in p.parse_tasks(fx("device", stack), package):
            if act and t["task_id"] == act["task_id"]:
                task = t
    s = {
        "display": p.parse_display(fx("device", displays)),
        "activity": act,
        "task": task,
        "window": p.parse_app_window(fx("device", windows), package) if windows else None,
        "pid": act["pid"] if act else None,
    }
    if screenshot:
        s["screenshot"] = {"bars": image.detect_bars(image.read_png(os.path.join(FIX, "screens", screenshot)))}
    return s


def ui(name, package=PKG):
    return p.parse_ui(fx("ui", name), package)


QUIET = {"crashes": [], "anrs": [], "proc_deaths": [], "proc_starts": [], "kills": [], "recreate_events": []}


class Letterbox(unittest.TestCase):
    def test_fullscreen_fills(self):
        s = snap("window_displays_unfolded_rot0.txt", "activity_fullscreen_c.txt",
                 windows="window_windows_fullscreen.txt", screenshot="subject_c_unfolded.png")
        r = o.letterbox_oracle(s)
        self.assertEqual(r["status"], "pass", r["summary"])
        self.assertEqual(r["evidence"]["fill_ratio"], 1.0)

    def test_split_half_is_not_a_letterbox(self):
        s = snap("window_displays_unfolded_rot0.txt", "activity_split_c.txt", stack="am_stack_list_split.txt")
        self.assertEqual(o.letterbox_oracle(s)["status"], "pass")

    def test_freeform_fills_its_window(self):
        s = snap("window_displays_unfolded_rot0.txt", "activity_freeform_wide_c.txt",
                 stack="am_stack_list_freeform.txt", windows="window_windows_freeform.txt")
        r = o.letterbox_oracle(s)
        self.assertEqual(r["status"], "pass")
        self.assertIn("window", r["summary"])

    def test_pillarboxed_portrait_lock(self):
        s = snap("window_displays_b_letterboxed_compat.txt", "activity_b_letterboxed_compat.txt",
                 stack="am_stack_list_b_letterboxed_compat.txt", windows="window_windows_b_letterboxed_compat.txt",
                 screenshot="subject_b_pillarboxed_compat.png")
        r = o.letterbox_oracle(s)
        self.assertEqual(r["status"], "fail")
        self.assertIn("pillarboxed", r["summary"])
        self.assertLess(r["evidence"]["fill_ratio"], 0.8)
        self.assertTrue(r["evidence"]["screenshot_bars"]["pillarbox_suspected"])

    def test_aspect_ratio_letterbox_on_cover_display(self):
        # subject S folded: maxAspectRatio 1.8 on a 1080x2424 cover display
        s = snap("window_displays_s_folded.txt", "activity_s_folded_aspect_ratio_letterbox.txt",
                 stack="am_stack_list_s_folded.txt", windows="window_windows_s_folded.txt")
        self.assertEqual(s["activity"]["bounds"], (0, 240, 1080, 2184))
        r = o.letterbox_oracle(s)
        self.assertEqual(r["status"], "cannot-judge")      # sw443dp: reported, not counted
        self.assertIn("letterboxed (bars top/bottom)", r["summary"])
        self.assertIn("below the 600dp", r["summary"])
        self.assertEqual(o.letterbox_oracle(s, strict=True)["status"], "fail")

    def fossify_folded(self, with_ui):
        # Fossify Notes 1.7.0 after the fold step: a white page with one line
        # of text and a small toolbar. The bar scan calls it "nearly blank".
        pkg = "org.fossify.notes"
        act = p.parse_activity(fx("device", "activity_fossify_notes_folded.txt"), pkg)
        self.assertEqual(act["bounds"], (0, 0, 1080, 2424))
        bars = image.detect_bars(image.read_png(os.path.join(FIX, "screens", "fossify_notes_folded_mostly_white.png")))
        self.assertTrue(bars["nearly_blank"])
        return {"display": {"cur": (1080, 2424), "density": 390}, "activity": act,
                "task": {"bounds": (0, 0, 1080, 2424)}, "window": None, "pid": 1,
                "screenshot": {"bars": bars},
                "ui_nodes": p.parse_ui(fx("ui", "fossify_notes_folded.xml"), pkg) if with_ui else None}

    def test_plain_screen_with_readable_ui_is_not_called_blank(self):
        r = o.letterbox_oracle(self.fossify_folded(with_ui=True))
        self.assertEqual(r["status"], "pass", r["summary"])
        self.assertGreater(r["evidence"]["labelled_ui_nodes"], 0)

    def test_plain_screen_without_a_ui_tree_stays_cannot_judge(self):
        r = o.letterbox_oracle(self.fossify_folded(with_ui=False))
        self.assertEqual(r["status"], "cannot-judge", r["summary"])
        self.assertIn("one flat colour", r["summary"])

    def test_display_cutout_inset_is_not_a_letterbox(self):
        # Preinstalled Clock on the Android 17 emulator, folded and rotated
        # to landscape: mBounds is the whole 2424x1080 display, the window
        # starts 152 px in (cutout), and the system reports
        # areBoundsLetterboxed=true with reason DISPLAY_CUTOUT.
        pkg = "com.google.android.deskclock"
        act = p.parse_activity(fx("device", "activity_clock_folded_landscape_cutout.txt"), pkg)
        self.assertTrue(act["bounds_letterboxed"])
        self.assertEqual(act["letterbox_reason"], "DISPLAY_CUTOUT")
        s = {"display": {"cur": (2424, 1080), "density": 390}, "activity": act,
             "task": {"bounds": (0, 0, 2424, 1080)}, "window": {"frame": (152, 0, 2424, 1080)}, "pid": 4642}
        for strict in (False, True):
            r = o.letterbox_oracle(s, strict=strict)
            self.assertEqual(r["status"], "pass", r["summary"])
            self.assertIn("DISPLAY_CUTOUT", r["summary"])

    def test_display_cutout_on_android_13_phone(self):
        # Subject C on a Pixel 4a (Android 13) in landscape: same flag, same reason.
        act = p.parse_activity(fx("device", "activity_api33_landscape_cutout.txt"), PKG)
        self.assertEqual(act["bounds"], (0, 0, 2340, 1080))
        s = {"display": {"cur": (2340, 1080), "density": 440}, "activity": act,
             "task": {"bounds": (0, 0, 2340, 1080)}, "window": {"frame": (136, 0, 2340, 1080)}, "pid": 1}
        self.assertEqual(o.letterbox_oracle(s, strict=True)["status"], "pass")

    def test_display_cutout_on_the_large_inner_display(self):
        # Markor 2026.10.0 (targetSdk 35, immersive) unfolded on the Android 17
        # emulator: bounds are the whole 2076x2152 display, the window starts
        # 136 px down. sw852dp, so the old rule made this a letterbox fail.
        act = p.parse_activity(fx("device", "activity_markor_unfolded_cutout.txt"), "net.gsantner.markor")
        self.assertEqual((act["bounds"], act["bounds_letterboxed"], act["letterbox_reason"]),
                         ((0, 0, 2076, 2152), True, "DISPLAY_CUTOUT"))
        s = {"display": {"cur": (2076, 2152), "density": 390}, "activity": act,
             "task": {"bounds": (0, 0, 2076, 2152)}, "window": {"frame": (0, 136, 2076, 2152)}, "pid": 1}
        r = o.letterbox_oracle(s)
        self.assertEqual(r["status"], "pass", r["summary"])
        self.assertTrue(r["evidence"]["cutout_inset_only"])

    def test_android_13_split_without_task_bounds_is_not_a_fail(self):
        # Pixel 4a run of subject C: in split-screen the task was not found
        # in `am stack list`. The old code compared the half with the whole
        # display and reported a letterbox.
        act = p.parse_activity(fx("device", "activity_api33_split_c.txt"), PKG)
        self.assertEqual((act["windowing_mode"], act["bounds"]), ("multi-window", (0, 1184, 1080, 2340)))
        s = {"display": {"cur": (1080, 2340), "density": 440}, "activity": act, "task": None,
             "window": {"frame": (0, 1184, 1080, 2340)}, "pid": 1}
        self.assertEqual(o.letterbox_oracle(s)["status"], "cannot-judge")
        s["task"] = {"bounds": (0, 1184, 1080, 2340)}          # as in the run of subject D
        self.assertEqual(o.letterbox_oracle(s)["status"], "pass")

    def test_window_without_task_bounds_is_cannot_judge(self):
        # freeform window, but `am stack list` gave nothing for the task:
        # comparing the window with the whole display would always "fail"
        s = snap("window_displays_unfolded_rot0.txt", "activity_freeform_wide_c.txt",
                 windows="window_windows_freeform.txt")
        self.assertIsNone(s["task"])
        r = o.letterbox_oracle(s)
        self.assertEqual(r["status"], "cannot-judge", r["summary"])
        self.assertIn("task", r["summary"])

    def test_bars_in_screenshot_only_is_cannot_judge(self):
        # real fullscreen state, combined with the real pillarboxed picture:
        # bounds say "fills", pixels say "bars" -> the tool must not guess
        s = snap("window_displays_unfolded_rot90.txt", "activity_b_unfolded_landscape_fills.txt",
                 screenshot="subject_b_pillarboxed_compat.png")
        self.assertEqual(o.letterbox_oracle(s)["status"], "cannot-judge")

    def test_app_that_never_drew(self):
        # the headroom example app on this emulator: resumed, bounds fine,
        # but reportedDrawn=false and a white screen
        s = snap("window_displays_headroom_never_drawn.txt", "activity_headroom_never_drawn.txt",
                 screenshot="headroom_never_drawn_white.png", package="com.umer9538.headroom_example")
        self.assertIs(s["activity"]["reported_drawn"], False)
        r = o.letterbox_oracle(s)
        self.assertEqual(r["status"], "cannot-judge")
        self.assertIn("has not drawn a frame", r["summary"])

    def test_no_activity(self):
        s = {"display": p.parse_display(fx("device", "window_displays_unfolded_rot0.txt")), "activity": None}
        self.assertEqual(o.letterbox_oracle(s)["status"], "cannot-judge")

    def test_stopped_app(self):
        s = snap("window_displays_folded_rot0.txt", "activity_keyguard_after_fold.txt")
        self.assertEqual(o.letterbox_oracle(s)["status"], "cannot-judge")


class OrientationLock(unittest.TestCase):
    def test_rotation_followed(self):
        before = snap("window_displays_unfolded_rot0.txt", "activity_fullscreen_c.txt")
        after = snap("window_displays_unfolded_rot90.txt", "activity_b_unfolded_landscape_fills.txt")
        r = o.orientation_oracle(before, after, {"kind": "rotate", "verified": True}, "unspecified")
        self.assertEqual(r["status"], "pass")
        # this recording is subject B: the lock is requested but not applied here
        self.assertIn("SCREEN_ORIENTATION_PORTRAIT", r["summary"])
        self.assertTrue(r["evidence"]["lock_set_in_code"])

    def test_lock_letterboxes_on_large_screen(self):
        before = snap("window_displays_unfolded_rot0.txt", "activity_fullscreen_c.txt")
        after = snap("window_displays_b_letterboxed_compat.txt", "activity_b_letterboxed_compat.txt",
                     stack="am_stack_list_b_letterboxed_compat.txt")
        r = o.orientation_oracle(before, after, {"kind": "rotate", "verified": True}, "unspecified")
        self.assertEqual(r["status"], "fail")
        self.assertIn("set at runtime, not in the manifest", r["summary"])

    def test_lock_in_manifest_is_not_called_runtime(self):
        before = snap("window_displays_unfolded_rot0.txt", "activity_fullscreen_c.txt")
        after = snap("window_displays_b_letterboxed_compat.txt", "activity_b_letterboxed_compat.txt",
                     stack="am_stack_list_b_letterboxed_compat.txt")
        r = o.orientation_oracle(before, after, {"kind": "rotate", "verified": True}, "portrait")
        self.assertEqual(r["status"], "fail")
        self.assertNotIn("not in the manifest", r["summary"])

    def test_aspect_ratio_letterbox_is_not_called_an_orientation_lock(self):
        s = snap("window_displays_s_folded.txt", "activity_s_folded_aspect_ratio_letterbox.txt",
                 stack="am_stack_list_s_folded.txt")
        r = o.orientation_oracle(s, s, {"kind": "fold", "verified": True}, "portrait", strict=True)
        self.assertEqual(r["status"], "pass")
        self.assertFalse(r["evidence"]["lock_set_in_code"])

    def test_lock_origin_unknown_without_a_manifest(self):
        # package-name target: no manifest was read, so the tool must not say
        # where the lock comes from
        before = snap("window_displays_unfolded_rot0.txt", "activity_fullscreen_c.txt")
        after = snap("window_displays_b_letterboxed_compat.txt", "activity_b_letterboxed_compat.txt",
                     stack="am_stack_list_b_letterboxed_compat.txt")
        r = o.orientation_oracle(before, after, {"kind": "rotate", "verified": True}, None)
        self.assertEqual(r["status"], "fail")
        self.assertNotIn("not in the manifest", r["summary"])
        self.assertIsNone(r["evidence"]["lock_set_in_code"])

    def test_blocked_rotation_on_small_display(self):
        # folded (sw443dp): display refused to rotate, app requests portrait
        st = snap("window_displays_folded_rot0.txt", "activity_b_folded_portrait_lock.txt")
        step = {"kind": "rotate", "verified": False}
        r = o.orientation_oracle(st, st, step, "unspecified")
        self.assertEqual(r["status"], "cannot-judge")
        self.assertIn("below the 600dp", r["summary"])
        self.assertEqual(o.orientation_oracle(st, st, step, "unspecified", strict=True)["status"], "fail")

    def test_unrotated_without_lock_is_not_blamed_on_app(self):
        st = snap("window_displays_unfolded_rot0.txt", "activity_fullscreen_c.txt")
        r = o.orientation_oracle(st, st, {"kind": "rotate", "verified": False}, "unspecified")
        self.assertEqual(r["status"], "cannot-judge")


class Process(unittest.TestCase):
    def test_same_pid(self):
        self.assertEqual(o.process_oracle({"pid": 10}, {"pid": 10}, QUIET)["status"], "pass")

    def test_empty_logcat_is_said(self):
        log = p.parse_logcat("logcat: invalid option -- T\n", PKG)
        self.assertEqual(log["lines"], 0)
        r = o.process_oracle({"pid": 5}, {"pid": 5}, log)
        self.assertEqual(r["status"], "pass")
        self.assertIn("no lines", r["summary"])
        real = p.parse_logcat(fx("device", "logcat_rotate_quiet.txt"), PKG)
        self.assertGreater(real["lines"], 0)
        self.assertIn("no crash or ANR logged", o.process_oracle({"pid": 5}, {"pid": 5}, real)["summary"])

    def test_restart(self):
        r = o.process_oracle({"pid": 10}, {"pid": 11}, QUIET)
        self.assertEqual(r["status"], "fail")
        self.assertIn("restarted", r["summary"])

    def test_gone(self):
        self.assertEqual(o.process_oracle({"pid": 10}, {"pid": None}, QUIET)["status"], "fail")

    def test_real_crash_log(self):
        log = p.parse_logcat(fx("device", "logcat_am_crash.txt"), PKG)
        r = o.process_oracle({"pid": 31566}, {"pid": None}, log)
        self.assertEqual(r["status"], "fail")
        self.assertIn("crash", r["summary"])

    def test_not_running_before(self):
        self.assertEqual(o.process_oracle({"pid": None}, {"pid": 5}, QUIET)["status"], "cannot-judge")


class Recreation(unittest.TestCase):
    def test_not_recreated(self):
        a = {"activity": {"record_id": "1"}}
        r = o.recreation_oracle(a, a, QUIET)
        self.assertEqual(r["status"], "pass")
        self.assertIs(r["evidence"]["recreated"], False)

    def test_recreated_from_real_log(self):
        log = p.parse_logcat(fx("device", "logcat_settings_density_recreate.txt"), "com.android.settings",
                             ["100555595"])
        a = {"activity": {"record_id": "100555595"}}
        r = o.recreation_oracle(a, a, log)
        self.assertEqual(r["status"], "cannot-judge")  # allowed by Android, never a fail by itself
        self.assertIs(r["evidence"]["recreated"], True)

    def test_no_record(self):
        self.assertEqual(o.recreation_oracle({"activity": None}, {"activity": None}, QUIET)["status"], "cannot-judge")


class Continuity(unittest.TestCase):
    SEED = {"token": "hp48213", "text_ok": True, "scroll_ok": True,
            "top_labels": ["Row %d" % i for i in range(13)],
            "visible": ["Row %d" % i for i in range(21, 35)],
            "anchors": ["Row %d" % i for i in range(21, 35)]}

    def test_kept_after_fold(self):
        r = o.continuity_oracle(self.SEED, ui("subject_c_seeded_folded.xml"))
        self.assertEqual(r["status"], "pass")
        self.assertEqual((r["evidence"]["text_status"], r["evidence"]["scroll_status"]), ("pass", "pass"))

    def test_lost_after_fold(self):
        # subject D after the same fold: field empty, list back at Row 0
        r = o.continuity_oracle(self.SEED, ui("subject_d_after_fold_state_lost.xml"))
        self.assertEqual(r["status"], "fail")
        self.assertEqual((r["evidence"]["text_status"], r["evidence"]["scroll_status"]), ("fail", "fail"))
        self.assertIn("typed text", r["summary"])
        self.assertIn("scroll position", r["summary"])

    def test_no_field_no_list_is_cannot_judge(self):
        seed = {"token": None, "text_ok": False, "scroll_ok": False, "anchors": []}
        r = o.continuity_oracle(seed, ui("subject_b_counter.xml"))
        self.assertEqual(r["status"], "cannot-judge")

    def test_dump_failed(self):
        self.assertEqual(o.continuity_oracle(self.SEED, None)["status"], "cannot-judge")

    def test_overlap_only_is_not_a_fail(self):
        # Before the step the list showed Row 21..40 and the top was Row 0..25.
        # Afterwards (the recorded screen) Row 21..34 are visible. Suppose the
        # anchors were Row 36..40 only: none is visible, but nothing that had
        # been scrolled out (Row 0..20) is back either -> no verdict.
        nodes = ui("subject_c_seeded_fullscreen.xml")
        seed = {"token": None, "text_ok": False, "scroll_ok": True,
                "top_labels": ["Row %d" % i for i in range(0, 36)],
                "visible": ["Row %d" % i for i in range(21, 41)],
                "anchors": ["Row %d" % i for i in range(36, 41)]}
        r = o.continuity_oracle(seed, nodes)
        self.assertEqual(r["evidence"]["scroll_status"], "cannot-judge")

    def test_scrolled_out_item_back_is_a_fail(self):
        nodes = ui("subject_c_seeded_fullscreen.xml")  # shows Row 21..34
        seed = {"token": None, "text_ok": False, "scroll_ok": True,
                "top_labels": ["Row %d" % i for i in range(21, 35)],
                "visible": ["Row %d" % i for i in range(60, 75)],
                "anchors": ["Row %d" % i for i in range(60, 75)]}
        self.assertEqual(o.continuity_oracle(seed, nodes)["evidence"]["scroll_status"], "fail")

    def test_token_outside_a_text_field_is_not_a_pass(self):
        # Recorded screen of subject C, changed in the test: the field is
        # emptied and the token is put into a list row instead (as a saved
        # note or a search history would show it).
        nodes = ui("subject_c_seeded_fullscreen.xml")
        field = p.editable_nodes(nodes)[0]
        self.assertIn("hp48213", field["text"])
        field["text"] = ""
        row = next(n for n in nodes if n["scroll_parent"] is not None and not n["editable"] and p.node_label(n))
        row["text"] = "hp48213"
        r = o.continuity_oracle(dict(self.SEED, field_count=1, field_rid=""), nodes)
        self.assertEqual(r["evidence"]["text_status"], "fail")
        self.assertIn("outside any text field", r["evidence"]["text"])

    def test_fewer_fields_than_before_is_cannot_judge(self):
        # Subject D after the fold shows one empty field. If two fields had
        # been on screen when the token was typed, the empty one may be the
        # other field, with the typed one scrolled out or covered.
        nodes = ui("subject_d_after_fold_state_lost.xml")
        self.assertEqual(len(p.editable_nodes(nodes)), 1)
        r = o.continuity_oracle(dict(self.SEED, field_count=2, field_rid=""), nodes)
        self.assertEqual(r["evidence"]["text_status"], "cannot-judge")
        self.assertIn("1 of the 2", r["evidence"]["text"])
        r = o.continuity_oracle(dict(self.SEED, field_count=1, field_rid=""), nodes)
        self.assertEqual(r["evidence"]["text_status"], "fail")

    def test_field_with_another_resource_id_is_not_blamed(self):
        nodes = ui("subject_d_after_fold_state_lost.xml")
        p.editable_nodes(nodes)[0]["rid"] = "app:id/search"
        r = o.continuity_oracle(dict(self.SEED, field_count=1, field_rid="app:id/note"), nodes)
        self.assertEqual(r["evidence"]["text_status"], "cannot-judge")
        r = o.continuity_oracle(dict(self.SEED, field_count=1, field_rid="app:id/search"), nodes)
        self.assertEqual(r["evidence"]["text_status"], "fail")

    def test_field_gone_is_cannot_judge(self):
        # the Settings window has no trace of our token or field
        nodes = p.parse_ui(fx("ui", "windows_dump_two_apps.xml"), "com.android.settings")
        r = o.continuity_oracle(dict(self.SEED, scroll_ok=False, anchors=[]), nodes)
        self.assertEqual(r["evidence"]["text_status"], "cannot-judge")


class Helpers(unittest.TestCase):
    def test_sw_dp(self):
        s = snap("window_displays_folded_rot0.txt", "activity_fullscreen_c.txt")
        self.assertAlmostEqual(o.display_sw_dp(s), 443.1, places=1)

    def test_container_prefers_task(self):
        s = snap("window_displays_unfolded_rot0.txt", "activity_split_c.txt", stack="am_stack_list_split.txt")
        self.assertEqual(o.container_bounds(s), (1048, 0, 2076, 2152))
        s["task"] = None
        self.assertEqual(o.container_bounds(s), (0, 0, 2076, 2152))


if __name__ == "__main__":
    unittest.main()
