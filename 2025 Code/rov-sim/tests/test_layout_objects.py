import os
import sys
import tempfile
import unittest

import numpy as np

sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))

from rov import config as C                       # noqa: E402
from rov import model as M                        # noqa: E402
from rov.layout import Layout                     # noqa: E402
from rov.objects import World                     # noqa: E402
from rov.physics import Rov                       # noqa: E402


class FakeArduino:
    def __init__(self, claw_open=1.0):
        self.claw_open = claw_open


def run(rov, pulses, seconds, dt=0.01):
    for _ in range(int(seconds / dt)):
        rov.step(dt, pulses)


class LayoutTests(unittest.TestCase):
    def setUp(self):
        self.path = os.path.join(tempfile.mkdtemp(), "layout.json")

    def tearDown(self):
        M.apply_layout(Layout())

    def test_defaults_match_mockup(self):
        lay = Layout()
        self.assertEqual(lay.letters, {"LF": "a", "LR": "e", "RF": "b", "RR": "f", "UL": "d", "UR": "c"})
        self.assertEqual(lay.cw, {"LF": True, "LR": False, "RF": False, "RR": True, "UL": True, "UR": False})

    def test_assign_swaps_to_keep_letters_unique(self):
        lay = Layout()
        lay.assign("LF", "c")                      # c was on UR; a moves there
        self.assertEqual((lay.letters["LF"], lay.letters["UR"]), ("c", "a"))
        self.assertEqual(sorted(lay.letters.values()), list("abcdef"))

    def test_saved_and_reloaded(self):
        lay = Layout(self.path)
        lay.assign("RF", "a")
        lay.toggle_reverse("UL")
        again = Layout(self.path)
        self.assertEqual(again.letters, lay.letters)
        self.assertTrue(again.reversed["UL"])

    def test_corrupt_file_falls_back_to_defaults(self):
        with open(self.path, "w") as fh:
            fh.write('{"letters": {"LF": "a", "LR": "a", "RF": "a", "RR": "a", "UL": "a", "UR": "a"}}')
        self.assertEqual(Layout(self.path).letters["LR"], "e")

    def test_reverse_flips_thrust_direction(self):
        lay = Layout()
        M.apply_layout(lay)
        r = Rov()
        run(r, {"c": 1400, "d": 1600}, 2)              # forward: c has a CCW prop, so the mirror pulse
        forward_y = r.p[1]
        lay.toggle_reverse("UL")
        lay.toggle_reverse("UR")
        M.apply_layout(lay)
        r2 = Rov()
        run(r2, {"c": 1400, "d": 1600}, 2)
        self.assertGreater(forward_y, 0.05)
        self.assertLess(r2.p[1], -0.05)

    def test_ccw_prop_pushes_the_other_way_for_the_same_pulse(self):
        lay = Layout()
        M.apply_layout(lay)
        r = Rov()
        run(r, {"a": 1600}, 2)                         # a: CW prop
        lay.toggle_cw("LF")                            # now a CCW prop on the same motor
        M.apply_layout(lay)
        r2 = Rov()
        run(r2, {"a": 1600}, 2)
        self.assertLess(r.depth, C.START_DEPTH - 0.01)     # CW: up
        self.assertGreater(r2.depth, C.START_DEPTH + 0.01) # CCW: down
        M.apply_layout(Layout())

    def test_prop_direction_saved_and_reloaded(self):
        lay = Layout(self.path)
        lay.toggle_cw("UL")
        self.assertFalse(Layout(self.path).cw["UL"])

    def test_relabel_moves_which_thruster_a_letter_drives(self):
        lay = Layout()
        lay.assign("UL", "d")                      # now d is the under-left thruster, c the under-right
        M.apply_layout(lay)
        self.assertEqual(M.THRUSTERS["d"]["slot"], "UL")
        r = Rov()
        run(r, {"d": 1600}, 3)                     # only the left one pushes -> turns right (heading up)
        self.assertGreater(r.heading, 3.0)
        self.assertLess(r.heading, 180.0)


PAD = np.array([0.0, C.L / 2 + 0.17, 0.0])          # body frame: middle of the claw's gripping pads


class ObjectTests(unittest.TestCase):
    def setUp(self):
        M.apply_layout(Layout())
        self.w = World()
        self.rov = Rov()

    def obj(self, name):
        return [x for x in self.w.objects if x.name == name][0]

    def leg_in_pads(self, o, offset=(0.0, 0.0, 0.0)):
        """Place the structure so a point halfway up one of its vertical pipes sits between the jaw pads."""
        a, b = next((a, b) for a, b in o.pipes if a[0] == b[0] and a[1] == b[1] and a[2] != b[2])
        o.R = self.rov.R.copy()
        o.p = self.rov.p + self.rov.R @ (PAD + np.array(offset)) - o.R @ ((a + b) / 2)
        o.state = "free"

    def close_claw(self, steps=1):
        for _ in range(steps):
            self.w.step(0.01, self.rov, FakeArduino(0.0))

    def grab(self, name="goalpost"):
        o = self.obj(name)
        self.leg_in_pads(o)
        self.close_claw(40)                                  # fingers travel at servo speed: ~0.2 s to close
        self.assertIs(self.w.held, o)
        return o

    def test_objects_start_resting_on_the_floor(self):
        for o in self.w.objects:
            low = min(p[2] for p in o.sample_points())
            self.assertAlmostEqual(low - C.PIPE_R, -C.POOL_DEPTH, places=2)

    # -- the gripper must actually pinch a pipe -----------------------------------------------------
    def test_open_claw_around_a_pipe_does_not_grab(self):
        o = self.obj("goalpost")
        self.leg_in_pads(o)
        self.w.step(0.01, self.rov, FakeArduino(1.0))
        self.assertIsNone(self.w.held)

    def test_closing_on_a_pipe_grabs_it_and_stops_at_its_width(self):
        self.grab()
        self.assertGreater(self.w.jaw_open, 0.08)          # jaws could not close past the pipe
        self.assertLess(self.w.jaw_open, 0.30)             # but they did squeeze it

    def test_closing_on_nothing_closes_fully_and_holds_nothing(self):
        self.obj("goalpost").p = np.array([1.5, 1.5, -1.8])         # far away
        self.close_claw(60)
        self.assertIsNone(self.w.held)
        self.assertAlmostEqual(self.w.jaw_open, 0.0, places=2)

    def test_pipe_beside_the_claw_is_not_grabbed(self):
        o = self.obj("goalpost")
        self.leg_in_pads(o, offset=(0.20, 0.0, 0.0))                # 20 cm to the side of the jaws
        self.close_claw(40)
        self.assertIsNone(self.w.held)

    def test_pipe_lying_along_the_closing_direction_is_not_gripped(self):
        """A crossbar running through the open claw sideways skewers the fingers; it cannot be pinched."""
        o = self.obj("goalpost")
        bar = next((a, b) for a, b in o.pipes if a[2] == b[2] == 0.35 and a[0] != b[0])
        o.R = self.rov.R.copy()
        o.p = self.rov.p + self.rov.R @ PAD - o.R @ ((bar[0] + bar[1]) / 2)
        o.state = "free"
        self.close_claw(60)
        self.assertIsNone(self.w.held)

    def test_one_finger_pushes_a_pipe_instead_of_passing_through_it(self):
        o = self.obj("goalpost")
        self.leg_in_pads(o, offset=(0.075, 0.0, 0.0))               # touching the +x finger of the open claw
        for _ in range(60):
            self.w.step(0.01, self.rov, FakeArduino(1.0))
        q = (o.sample_points(0.02) - self.rov.p) @ self.rov.R
        from rov import claw
        self.assertLess(claw.penetration(q, self.w.jaw_open), 1e-4)

    def test_closing_jaws_sweep_an_off_centre_pipe_into_a_pinch(self):
        o = self.obj("goalpost")
        self.w.step(0.01, self.rov, FakeArduino(1.0))               # claw fully open
        self.leg_in_pads(o, offset=(0.03, 0.0, 0.0))                # between the open fingers but off to one side
        self.assertIsNone(self.w.held)
        self.close_claw(80)
        self.assertIs(self.w.held, o)

    def test_release_needs_the_claw_to_open_clearly_wider_than_the_pipe(self):
        o = self.grab()
        self.w.step(0.01, self.rov, FakeArduino(self.w.grip_open + 0.03))
        self.assertIs(self.w.held, o)                               # barely loosened: still held
        self.w.step(0.01, self.rov, FakeArduino(1.0))
        self.assertIsNone(self.w.held)
        self.assertEqual(o.state, "free")

    def test_held_object_follows_robot(self):
        o = self.grab()
        before = o.p - self.rov.p
        self.rov.p = self.rov.p + np.array([0.3, 0.2, 0.0])
        self.w.step(0.01, self.rov, FakeArduino(0.0))
        np.testing.assert_allclose(o.p - self.rov.p, before, atol=1e-9)

    # -- retrieval ------------------------------------------------------------------------------------
    def test_surface_counts_as_retrieved_then_respawns(self):
        o = self.grab()
        self.rov.p = np.array([0.0, 0.0, -0.05])            # robot near the surface
        self.w.step(0.01, self.rov, FakeArduino(0.0))
        self.assertEqual(self.w.retrieved, 1)
        self.assertEqual(o.state, "respawn")
        for _ in range(int((C.RESPAWN_S + 0.5) / 0.05)):
            self.w.step(0.05, self.rov, FakeArduino(1.0))
        self.assertEqual(o.state, "free")

    def test_object_hanging_below_claw_still_scores_at_robots_surface_limit(self):
        self.grab("standing T")
        self.rov.p = np.array([0.0, 0.0, -0.15])             # the shallowest the robot can get
        self.w.step(0.01, self.rov, FakeArduino(0.0))
        self.assertEqual(self.w.retrieved, 1)

    def test_deep_object_does_not_score(self):
        self.grab()
        self.assertEqual(self.w.retrieved, 0)

    # -- objects in the pool ------------------------------------------------------------------------------
    def test_free_object_sinks_to_floor(self):
        o = self.w.objects[0]
        o.p = np.array([0.0, 2.0, -0.5])
        for _ in range(int(25 / 0.05)):
            self.w.step(0.05, self.rov, FakeArduino(1.0))
        low = min(p[2] for p in o.sample_points())
        self.assertAlmostEqual(low - C.PIPE_R, -C.POOL_DEPTH, places=2)

    def test_robot_pushes_object_it_overlaps(self):
        o = self.w.objects[0]
        o.p = self.rov.p + np.array([0.0, 0.1, 0.0])       # object centre inside the frame
        o.state = "free"
        for _ in range(60):                                  # push-out is capped at 4 cm per step
            self.w.step(0.01, self.rov, FakeArduino(1.0))
        pts = (o.sample_points() - self.rov.p) @ self.rov.R
        half = M.COLLISION_BOXES[0][1]
        self.assertFalse(bool(np.any(np.all(np.abs(pts) < half, axis=1))))

    def test_structure_straddling_the_frame_is_pushed_clear(self):
        """Regression: a goalpost centred exactly across the frame has parts on both sides and got stuck."""
        o = self.obj("goalpost")
        for dx in (0.0, 0.01, 0.05):
            o.p = self.rov.p + np.array([dx, 0.1, 0.0])
            o.R = np.eye(3)
            o.state = "free"
            for _ in range(80):
                self.w.step(0.01, self.rov, FakeArduino(1.0))
            pts = (o.sample_points() - self.rov.p) @ self.rov.R
            self.assertFalse(World._overlaps(pts), f"still overlapping the robot at offset {dx}")

    def test_every_object_has_a_bar_well_off_the_floor(self):
        for o in self.w.objects:
            top = max(p[2] for p in o.sample_points())
            low = min(p[2] for p in o.sample_points())
            self.assertGreater(top - low, 0.2, o.name)   # robot cannot get lower than 0.15 m above the floor

    def test_released_structure_settles_upright(self):
        o = self.grab()
        self.rov.R = np.array([[1, 0, 0], [0, 0.8, -0.6], [0, 0.6, 0.8]], dtype=float)   # tilt the robot ~37 deg
        self.w.step(0.01, self.rov, FakeArduino(0.0))
        self.w.step(0.01, self.rov, FakeArduino(1.0))             # release while tilted
        for _ in range(200):
            self.w.step(0.01, self.rov, FakeArduino(1.0))
        self.assertAlmostEqual(float(o.R[2, 2]), 1.0, places=2)

    def test_held_weight_pulls_nose_down(self):
        self.grab()
        ext = self.w.external_load(self.rov)
        self.assertIsNotNone(ext)
        for _ in range(100):
            self.rov.step(0.01, {}, ext)
        self.assertLess(self.rov.pitch, -0.2)               # weight at the claw tips the nose down
        self.assertIsNone(World().external_load(self.rov))


if __name__ == "__main__":
    unittest.main()
