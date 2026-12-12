import math
import os
import sys
import unittest

import numpy as np

sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))

from rov import config as C            # noqa: E402
from rov.physics import Rov            # noqa: E402
from rov.render import Camera, FrontCamera   # noqa: E402


class OrbitCameraTests(unittest.TestCase):
    def test_zoom_in_and_out_are_clamped(self):
        cam = Camera()
        for _ in range(100):
            cam.zoom(0.5)
        self.assertAlmostEqual(cam.dist, Camera.DIST_MIN)
        for _ in range(100):
            cam.zoom(2.0)
        self.assertAlmostEqual(cam.dist, Camera.DIST_MAX)

    def test_zoom_in_makes_the_robot_bigger_on_screen(self):
        cam, rov = Camera(), Rov()
        a, b = rov.p + np.array([0.2, 0, 0]), rov.p - np.array([0.2, 0, 0])
        def width():
            cam.setup(rov.p, 0.0, (1200, 760))
            return abs(cam.project(a)[0] - cam.project(b)[0])
        before = width()
        cam.zoom(0.5)
        self.assertGreater(width(), before * 1.5)

    def test_rotate_moves_the_eye_around_the_robot_at_constant_distance(self):
        cam, rov = Camera(), Rov()
        cam.setup(rov.p, 0.0, (1200, 760))
        eye0, d0 = cam.eye.copy(), np.linalg.norm(cam.eye - rov.p)
        cam.rotate(1.0, 0.2)
        cam.setup(rov.p, 0.0, (1200, 760))
        self.assertGreater(np.linalg.norm(cam.eye - eye0), 0.5)
        self.assertAlmostEqual(float(np.linalg.norm(cam.eye - rov.p)), float(d0), places=6)

    def test_pitch_is_limited_so_the_view_cannot_flip(self):
        cam = Camera()
        cam.rotate(0.0, 50.0)
        self.assertLessEqual(cam.pitch, 1.45)
        cam.rotate(0.0, -100.0)
        self.assertGreaterEqual(cam.pitch, -1.2)

    def test_reset_restores_the_default_view(self):
        cam = Camera()
        cam.rotate(2.0, 0.5)
        cam.zoom(0.3)
        cam.reset()
        self.assertEqual((cam.yaw, cam.pitch, cam.dist), (0.9, 0.35, 2.2))


class FrontCameraTests(unittest.TestCase):
    def setUp(self):
        self.rov = Rov()
        self.cam = FrontCamera()
        self.cam.setup(self.rov, (400, 300))

    def ahead(self, forward, right=0.0, up=0.0):
        """A world point `forward` metres in front of the robot's nose (level with the camera)."""
        return self.rov.p + np.array([right, C.L / 2 + 0.03 + forward, C.CAM_POS[2] + up])

    def test_sees_what_is_in_front_and_not_what_is_behind(self):
        self.assertIsNotNone(self.cam.project(self.ahead(1.0)))
        self.assertIsNone(self.cam.project(self.rov.p - np.array([0.0, 2.0, 0.0])))

    def test_things_to_the_right_appear_on_the_right_of_the_picture(self):
        left, right = self.cam.project(self.ahead(1.0, right=-0.3)), self.cam.project(self.ahead(1.0, right=0.3))
        self.assertLess(left[0], 200)
        self.assertGreater(right[0], 200)

    def test_tilted_down_so_the_claw_is_in_view(self):
        jaw_tip = self.rov.p + np.array([0.0, C.L / 2 + 0.22, 0.0])      # tip of a closed claw, at robot level
        x, y, _ = self.cam.project(jaw_tip)
        self.assertGreater(y, 150)                                       # below the picture centre
        self.assertLess(y, 300)                                          # but still on screen

    def test_camera_turns_with_the_robot(self):
        self.rov.R = np.array([[0, -1, 0], [1, 0, 0], [0, 0, 1.0]])     # robot yawed 90 degrees left: nose points -x
        self.cam.setup(self.rov, (400, 300))
        self.assertGreater(float(self.cam.f @ np.array([-1.0, 0.0, 0.0])), 0.9)


if __name__ == "__main__":
    unittest.main()
