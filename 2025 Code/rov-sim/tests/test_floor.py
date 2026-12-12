import os
import sys
import unittest

import numpy as np

sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))

from rov import config as C            # noqa: E402
from rov.physics import Rov, _rodrigues   # noqa: E402


def run(r, pulses, seconds, dt=0.01):
    for _ in range(int(seconds / dt)):
        r.step(dt, pulses)


class FloorAndWallTests(unittest.TestCase):
    def test_diving_stops_with_the_robot_resting_on_the_floor(self):
        r = Rov()
        run(r, {"a": 1100, "f": 1100, "b": 1900, "e": 1900}, 8)   # all four hard down (CCW props get the mirror pulse)
        low = r.hull_world()[:, 2].min()
        self.assertAlmostEqual(low, -C.POOL_DEPTH, places=3)  # touching, not hovering and not through
        self.assertAlmostEqual(r.v[2], 0.0, places=2)

    def test_tilted_robot_does_not_sink_a_corner_into_the_floor(self):
        r = Rov()
        r.R = _rodrigues(np.array([0.0, 1.1, 0.0]))          # rolled ~63 degrees, like the forward-drive roll
        r.p = np.array([0.0, 0.0, -C.POOL_DEPTH + 0.05])     # centre only 5 cm up: corners are well below the floor
        r.step(0.01, {})
        self.assertGreaterEqual(r.hull_world()[:, 2].min(), -C.POOL_DEPTH - 1e-6)

    def test_rolled_robot_resting_on_the_floor_stays_above_it_while_righting(self):
        r = Rov()
        r.R = _rodrigues(np.array([0.0, 1.3, 0.0]))
        r.p = np.array([0.0, 0.0, -C.POOL_DEPTH + 0.3])
        worst = 0.0
        for _ in range(500):
            r.step(0.01, {})
            worst = min(worst, r.hull_world()[:, 2].min() + C.POOL_DEPTH)
        self.assertGreaterEqual(worst, -1e-6)

    def test_side_walls_stop_the_whole_robot(self):
        r = Rov()
        run(r, {"c": 1300, "d": 1700}, 25)                    # forward into the far wall (c is a CCW prop)
        self.assertLessEqual(r.hull_world()[:, 1].max(), C.POOL_Y / 2 + 1e-6)
        self.assertGreater(r.hull_world()[:, 1].max(), C.POOL_Y / 2 - 0.01)   # and it actually reached it

    def test_floor_is_nearer_than_the_old_centre_clamp_only_by_the_hull_depth(self):
        r = Rov()
        run(r, {"a": 1100, "f": 1100, "b": 1900, "e": 1900}, 8)
        self.assertLess(r.p[2] + C.POOL_DEPTH, 0.2)          # centre is within ~20 cm of the floor, not floating 15+


if __name__ == "__main__":
    unittest.main()
