import os
import sys
import unittest

import numpy as np
import pygame

sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))

from rov import render                      # noqa: E402
from rov.confetti import LIFETIME, Confetti, FrameConfetti  # noqa: E402
from rov.physics import Rov                 # noqa: E402


class FakeWorld:
    retrieved = 0


class ConfettiTests(unittest.TestCase):
    def test_fires_once_per_retrieval(self):
        fx, w = Confetti(count=50, seed=1), FakeWorld()
        fx.watch(w, (0, 0, 0))
        self.assertEqual(len(fx), 0)                       # nothing retrieved yet
        w.retrieved = 1
        fx.watch(w, (0, 0, 0))
        fx.watch(w, (0, 0, 0))                             # same retrieval seen again: no second burst
        self.assertEqual(len(fx), 50)
        w.retrieved = 2
        fx.watch(w, (0, 0, 0))
        self.assertEqual(len(fx), 100)

    def test_reset_to_zero_rearms_the_cannon(self):
        fx, w = Confetti(count=10, seed=1), FakeWorld()
        w.retrieved = 1
        fx.watch(w, (0, 0, 0))
        w.retrieved = 0
        fx.watch(w, (0, 0, 0))
        w.retrieved = 1
        fx.watch(w, (0, 0, 0))
        self.assertEqual(len(fx), 20)

    def test_pieces_shoot_up_then_come_down_and_expire(self):
        fx = Confetti(count=100, seed=2)
        fx.burst((1.0, 2.0, 0.0))
        top = 0.0
        for _ in range(60):
            fx.step(0.02)
            top = max(top, float(fx.pos[:, 2].max()))
        self.assertGreater(top, 0.8)                       # a real cannon shot, not a puff
        self.assertLess(top, 4.0)
        for _ in range(int(LIFETIME / 0.05) + 5):
            fx.step(0.05)
            self.assertTrue((fx.pos[:, 2] >= -1e-9).all())  # floats on the surface, never sinks through it
        self.assertEqual(len(fx), 0)

    def test_draws_onto_the_scene_without_error(self):
        fx = Confetti(count=80, seed=3)
        fx.burst((0.0, 0.0, 0.0))
        for _ in range(15):
            fx.step(0.02)
        surf = pygame.Surface((400, 300))
        cam = render.Camera()
        cam.setup(Rov().p, 0.0, surf.get_size())
        before = pygame.surfarray.array3d(surf).copy()
        fx.draw(surf, cam)
        self.assertFalse(np.array_equal(before, pygame.surfarray.array3d(surf)))   # something got painted


class FrameConfettiTests(unittest.TestCase):
    def test_fires_once_fills_the_window_and_expires(self):
        fx, w = FrameConfetti(count=300, seed=1), FakeWorld()
        fx.size = (800, 600)
        fx.watch(w, None)
        self.assertEqual(len(fx), 0)
        w.retrieved = 1
        fx.watch(w, None)
        fx.watch(w, None)
        self.assertEqual(len(fx), 300)
        for _ in range(10):
            fx.step(0.02)
        self.assertGreater(fx.pos[:, 0].max() - fx.pos[:, 0].min(), 500)      # spread across the width
        self.assertGreater(fx.pos[:, 1].max() - fx.pos[:, 1].min(), 350)      # and the height
        surf = pygame.Surface((800, 600))
        fx.draw(surf)
        self.assertGreater(int(pygame.surfarray.array3d(surf).sum()), 0)
        for _ in range(int(LIFETIME / 0.05) + 5):
            fx.step(0.05)
        self.assertEqual(len(fx), 0)


if __name__ == "__main__":
    unittest.main()
