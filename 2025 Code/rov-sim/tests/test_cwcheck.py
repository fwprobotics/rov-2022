import os
import sys
import unittest

sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))

from rov import model as M                        # noqa: E402
from rov.cwcheck import mismatches                # noqa: E402
from rov.layout import Layout                     # noqa: E402

RIGHT = {"cw_a": True, "cw_b": False, "cw_c": False, "cw_d": True, "cw_e": False, "cw_f": True}


class CwCheckTests(unittest.TestCase):
    def tearDown(self):
        M.apply_layout(Layout())

    def test_confirmed_flags_match_the_default_props(self):
        M.apply_layout(Layout())
        self.assertEqual(mismatches(RIGHT, M.THRUSTERS), [])

    def test_a_wrong_flag_is_reported(self):
        M.apply_layout(Layout())
        out = mismatches(dict(RIGHT, cw_c=True), M.THRUSTERS)
        self.assertEqual(len(out), 1)
        self.assertIn("cw_c = True", out[0])
        self.assertIn("CCW", out[0])

    def test_script_without_flags_gets_no_warnings(self):
        M.apply_layout(Layout())
        self.assertEqual(mismatches({"left_x": 0.0}, M.THRUSTERS), [])
        self.assertEqual(mismatches(None, M.THRUSTERS), [])

    def test_swapped_wires_change_which_flag_is_right(self):
        lay = Layout()
        lay.toggle_reverse("UR")                   # c: CCW prop with swapped wires -> no mirroring needed
        M.apply_layout(lay)
        self.assertEqual(mismatches(dict(RIGHT, cw_c=True), M.THRUSTERS), [])
        out = mismatches(RIGHT, M.THRUSTERS)
        self.assertIn("wires swapped", out[0])


if __name__ == "__main__":
    unittest.main()
