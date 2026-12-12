import os
import sys
import unittest

sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))

from rov.controller_map import LOGITECH_AXIS_MAP, axis_map_for  # noqa: E402


class AxisMapTests(unittest.TestCase):
    def test_logitech_is_remapped_and_the_triggers_are_swapped_from_the_first_guess(self):
        m = axis_map_for("Logitech Dual Action")
        self.assertEqual(m, LOGITECH_AXIS_MAP)
        self.assertEqual((m[3], m[4]), (2, 3))                       # right stick -> the script's axes 2, 3
        self.assertEqual((m[2], m[5]), (5, 4))                       # triggers swapped after the claw came out reversed
        self.assertEqual(sorted(m.values()), [2, 3, 4, 5])           # a permutation: no axis is lost or doubled

    def test_xbox_style_pads_get_no_remap(self):
        for name in ("Xbox One Controller", "Xbox Series X Controller", "Controller (XBOX 360 For Windows)", "", None):
            self.assertEqual(axis_map_for(name), {})

    def test_flags_override_the_name(self):
        self.assertEqual(axis_map_for("Xbox One Controller", force_logitech=True), LOGITECH_AXIS_MAP)
        self.assertEqual(axis_map_for("Logitech Dual Action", disabled=True), {})


if __name__ == "__main__":
    unittest.main()
