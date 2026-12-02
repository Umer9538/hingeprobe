"""Screenshot tests. The PNG fixtures are the downscaled screenshots the
tool itself saved during real runs (tests/fixtures/screens)."""

import os
import struct
import tempfile
import unittest

from hingeprobe import image

FIX = os.path.join(os.path.dirname(__file__), "fixtures", "screens")


class RawScreencap(unittest.TestCase):
    def test_header_as_recorded(self):
        # screencap_header_16bytes.bin holds the first 16 bytes of a real
        # `adb exec-out screencap -d <id>` capture. The pixel body (17.8 MB)
        # is not committed; the test fills it with zeros of the right length.
        with open(os.path.join(FIX, "screencap_header_16bytes.bin"), "rb") as f:
            header = f.read()
        w, h, fmt = struct.unpack_from("<III", header, 0)
        self.assertEqual((w, h, fmt), (2076, 2152, 1))
        parsed = image.parse_raw_screencap(header + bytes(w * h * 4))
        self.assertEqual(parsed[:2], (2076, 2152))
        self.assertEqual(len(parsed[2]), w * h * 4)

    def test_warning_text_is_rejected(self):
        # what screencap printed on the two-display emulator without -d
        with open(os.path.join(FIX, "screencap_no_display_id_first300bytes.bin"), "rb") as f:
            self.assertIsNone(image.parse_raw_screencap(f.read()))

    def test_truncated(self):
        self.assertIsNone(image.parse_raw_screencap(struct.pack("<IIII", 10, 10, 1, 0) + b"\x00" * 10))


class Downsample(unittest.TestCase):
    def test_every_nth_pixel(self):
        w, h = 8, 4
        rgba = bytearray()
        for y in range(h):
            for x in range(w):
                rgba += bytes((x * 10, y * 10, 7, 255))
        img = image.downsample(w, h, bytes(rgba), 2)
        self.assertEqual((img.width, img.height), (4, 2))
        self.assertEqual(img.pixel(1, 1), (20, 20, 7))

    def test_png_round_trip(self):
        img = image.downsample(4, 2, bytes(range(32)), 1)
        with tempfile.TemporaryDirectory() as d:
            path = os.path.join(d, "x.png")
            image.write_png(img, path)
            back = image.read_png(path)
        self.assertEqual(back.rows, img.rows)


class Bars(unittest.TestCase):
    def test_pillarboxed_screenshot(self):
        # subject B, landscape on the inner display, orientation lock honoured
        bars = image.detect_bars(image.read_png(os.path.join(FIX, "subject_b_pillarboxed_compat.png")))
        self.assertTrue(bars["pillarbox_suspected"])
        self.assertGreater(bars["left"], 0.10)
        self.assertGreater(bars["right"], 0.10)
        self.assertFalse(bars["blank"])

    def test_same_app_filling_the_display(self):
        # same app and orientation, lock not applied: plain background with
        # an app bar, which must not look like bars
        bars = image.detect_bars(image.read_png(os.path.join(FIX, "subject_b_unfolded_landscape_fills.png")))
        self.assertFalse(bars["pillarbox_suspected"])
        self.assertFalse(bars["letterbox_suspected"])

    def test_page_margins_are_not_bars(self):
        # default React Native start screen: adaptive three-column layout
        # with about 8% plain margin on each side
        bars = image.detect_bars(image.read_png(os.path.join(FIX, "subject_e_rn_default_unfolded_landscape.png")))
        self.assertGreater(bars["left"], 0.05)
        self.assertLess(bars["left"], image.BAR_MIN)
        self.assertFalse(bars["pillarbox_suspected"])

    def test_list_screen(self):
        bars = image.detect_bars(image.read_png(os.path.join(FIX, "subject_c_unfolded.png")))
        self.assertFalse(bars["pillarbox_suspected"])
        self.assertFalse(bars["letterbox_suspected"])

    def test_white_screen_is_nearly_blank(self):
        bars = image.detect_bars(image.read_png(os.path.join(FIX, "headroom_never_drawn_white.png")))
        self.assertTrue(bars["blank"] or bars["nearly_blank"])

    def test_flat_image_is_blank_not_bars(self):
        img = image.Image(20, 20, [bytes([9, 9, 9] * 20)] * 20)
        bars = image.detect_bars(img)
        self.assertTrue(bars["blank"])
        self.assertFalse(bars["pillarbox_suspected"])


if __name__ == "__main__":
    unittest.main()
