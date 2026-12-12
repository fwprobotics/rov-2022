import json
import os
import sys
import tempfile
import unittest

import pygame

sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))

from rov.game import GOAL, MAX_ROWS, Game, Leaderboard, fmt   # noqa: E402
from rov.objects import World                                  # noqa: E402

IDLE = {k: 1500 for k in "abcdef"}


class FakeWorld:
    retrieved = 0


def key(k, ch=""):
    return pygame.event.Event(pygame.KEYDOWN, key=k, unicode=ch)


class LeaderboardTests(unittest.TestCase):
    def setUp(self):
        self.path = os.path.join(tempfile.mkdtemp(), "lb.json")

    def test_fastest_first_and_persisted(self):
        b = Leaderboard(self.path)
        b.add("slow", 90.0)
        self.assertEqual(b.add("fast", 40.0), 1)
        again = Leaderboard(self.path)
        self.assertEqual([r[0] for r in again.rows], ["fast", "slow"])
        self.assertEqual(again.last_name, "fast")

    def test_only_top_ten_kept(self):
        b = Leaderboard()
        for i in range(MAX_ROWS):
            b.add(f"p{i}", 10.0 + i)
        self.assertFalse(b.qualifies(30.0))
        self.assertTrue(b.qualifies(15.5))
        self.assertIsNone(b.add("late", 99.0))
        self.assertEqual(len(b.rows), MAX_ROWS)
        self.assertEqual(b.add("new", 10.5), 2)
        self.assertEqual(len(b.rows), MAX_ROWS)
        self.assertNotIn("p9", [r[0] for r in b.rows])

    def test_corrupt_file_starts_empty_and_in_memory_never_writes(self):
        with open(self.path, "w") as fh:
            fh.write("{nope")
        self.assertEqual(Leaderboard(self.path).rows, [])
        Leaderboard(None).add("x", 1.0)                  # no path: nothing to write, nothing to crash

    def test_format(self):
        self.assertEqual(fmt(83.04), "1:23.0")
        self.assertEqual(fmt(5.5), "0:05.5")


class GameTests(unittest.TestCase):
    def setUp(self):
        self.g, self.w = Game(Leaderboard(), mode="game"), FakeWorld()

    def test_clock_waits_for_arming_and_the_first_push(self):
        self.g.update(5.0, self.w, IDLE, True)
        self.assertEqual(self.g.state, "ready")
        self.g.update(6.0, self.w, {**IDLE, "c": 1600}, False)           # not armed yet: pulses do nothing
        self.assertEqual(self.g.state, "ready")
        self.g.update(7.0, self.w, {**IDLE, "c": 1510}, True)            # inside the deadband: not a push
        self.assertEqual(self.g.state, "ready")
        self.g.update(8.0, self.w, {**IDLE, "c": 1600}, True)
        self.assertEqual(self.g.state, "running")
        self.assertAlmostEqual(self.g.elapsed(10.5), 2.5)

    def test_finishes_on_the_last_structure_and_freezes_the_clock(self):
        self.g.update(1.0, self.w, {**IDLE, "a": 1700}, True)
        self.w.retrieved = GOAL - 1
        self.g.update(20.0, self.w, IDLE, True)
        self.assertEqual(self.g.state, "running")
        self.w.retrieved = GOAL
        self.g.update(31.0, self.w, IDLE, True)
        self.assertEqual(self.g.state, "finished")
        self.assertAlmostEqual(self.g.elapsed(999.0), 30.0)

    def test_naming_saves_to_the_board_and_reset_clears_the_run(self):
        self.g.update(0.0, self.w, {**IDLE, "a": 1700}, True)
        self.w.retrieved = GOAL
        self.g.update(42.0, self.w, IDLE, True)
        self.assertTrue(self.g.naming)
        for ch in "Ana":
            self.g.key(key(ord(ch), ch))
        self.g.key(key(pygame.K_BACKSPACE))
        self.g.key(key(ord("m"), "m"))
        self.g.key(key(pygame.K_RETURN))
        self.assertFalse(self.g.naming)
        self.assertEqual(self.g.board.rows, [("Anm", 42.0)])
        self.assertEqual(self.g.rank, 1)
        self.g.reset()
        self.assertEqual(self.g.state, "ready")

    def test_esc_skips_saving(self):
        self.g.update(0.0, self.w, {**IDLE, "a": 1700}, True)
        self.w.retrieved = GOAL
        self.g.update(9.0, self.w, IDLE, True)
        self.g.key(key(pygame.K_ESCAPE))
        self.assertFalse(self.g.naming)
        self.assertEqual(self.g.board.rows, [])

    def test_panel_and_timer_draw(self):
        pygame.font.init()
        f = pygame.font.Font(None, 30)
        surf = pygame.Surface((1000, 700))
        self.g.board.add("Zed", 50.0)
        self.g.update(0.0, self.w, {**IDLE, "a": 1700}, True)
        self.g.draw(surf, (f, f, f, f), 290, 48)
        self.g.draw_header(surf, 3.0, (f, f, f, f), 2)
        self.g.show_board = True
        self.g.draw(surf, (f, f, f, f), 290, 48)
        self.g.draw_header(surf, 3.0, (f, f, f, f), 2)


class SecretResetTests(unittest.TestCase):
    def setUp(self):
        self.path = os.path.join(tempfile.mkdtemp(), "lb.json")
        self.g = Game(Leaderboard(self.path), mode="game")
        self.g.board.add("Ann", 50.0)
        self.g.show_board = True

    def test_needs_two_presses_within_three_seconds(self):
        self.assertFalse(self.g.secret_reset(10.0))
        self.assertEqual(len(self.g.board.rows), 1)
        self.assertIn("again", self.g.notice)
        self.assertTrue(self.g.secret_reset(11.0))
        self.assertEqual(self.g.board.rows, [])
        self.assertEqual(Leaderboard(self.path).rows, [])               # and it is saved

    def test_a_slow_second_press_just_re_arms(self):
        self.g.secret_reset(10.0)
        self.assertFalse(self.g.secret_reset(20.0))
        self.assertEqual(len(self.g.board.rows), 1)

    def test_does_nothing_unless_the_board_is_showing(self):
        self.g.show_board = False
        self.g.secret_reset(1.0)
        self.assertFalse(self.g.secret_reset(1.5))
        self.assertEqual(len(self.g.board.rows), 1)

    def test_draws_the_notice(self):
        pygame.font.init()
        f = pygame.font.Font(None, 20)
        self.g.secret_reset(5.0)
        self.g.draw(pygame.Surface((1000, 700)), (f, f, f, f), 290, 48, 5.5)


class HelpTests(unittest.TestCase):
    def test_help_overlay_draws_and_stays_inside_its_area(self):
        from rov.help_ui import draw_help
        pygame.font.init()
        f = pygame.font.SysFont("menlo,monaco,courier", 15)
        for size in ((1200, 712), (700, 500)):
            surf = pygame.Surface((1200, 760))
            area = pygame.Rect(290, 48, size[0] - 290, size[1] - 48)
            box = draw_help(surf, area, (f, f, f, f))
            self.assertTrue(area.contains(box))


class IntroTests(unittest.TestCase):
    def test_what_counts_as_joystick_motion(self):
        from rov.help_ui import is_driving_input
        self.assertFalse(is_driving_input(2, 0.02))          # stick jitter
        self.assertTrue(is_driving_input(3, -0.6))           # stick pushed
        self.assertFalse(is_driving_input(4, -1.0))          # trigger at rest
        self.assertTrue(is_driving_input(5, 0.8))            # trigger pulled
        self.assertFalse(is_driving_input(9, 1.0))           # unknown axis

    def test_intro_draws_inside_its_area(self):
        from rov.help_ui import draw_intro
        pygame.font.init()
        f = pygame.font.SysFont("menlo,monaco,courier", 15)
        area = pygame.Rect(290, 48, 910, 712)
        self.assertTrue(area.contains(draw_intro(pygame.Surface((1200, 760)), area, (f, f, f, f))))


class ModeTests(unittest.TestCase):
    def test_practice_is_the_default_and_never_starts_a_clock_or_finishes(self):
        g, w = Game(Leaderboard()), FakeWorld()
        self.assertEqual(g.mode, "practice")
        g.update(1.0, w, {**IDLE, "a": 1700}, True)
        w.retrieved = GOAL + 3
        g.update(50.0, w, IDLE, True)
        self.assertEqual(g.state, "ready")
        self.assertFalse(g.naming)
        self.assertEqual(g.board.rows, [])

    def test_toggle_switches_mode_and_restarts_the_run(self):
        g, w = Game(Leaderboard(), mode="game"), FakeWorld()
        g.update(0.0, w, {**IDLE, "a": 1700}, True)
        self.assertEqual(g.state, "running")
        g.toggle_mode()
        self.assertEqual((g.mode, g.state), ("practice", "ready"))
        g.toggle_mode()
        self.assertEqual((g.mode, g.state), ("game", "ready"))

    def test_header_buttons_cover_every_action_without_overlap_and_stay_in_the_header(self):
        pygame.font.init()
        f = pygame.font.Font(None, 20)
        for mode in ("practice", "game"):
            g = Game(Leaderboard(), mode=mode)
            btns = g.draw_header(pygame.Surface((1200, 300)), 5.0, (f, f, f, f), 2)
            self.assertEqual(sorted(a for _, a in btns), ["board", "game", "help", "practice", "reload", "restart", "settings"])
            rects = [r for r, _ in btns]
            self.assertFalse(any(a.colliderect(b) for i, a in enumerate(rects) for b in rects[i + 1:]))
            self.assertTrue(all(r.bottom <= Game.HEADER_H and r.right <= 1200 for r in rects))

    def test_practice_draws(self):
        pygame.font.init()
        f = pygame.font.Font(None, 30)
        g = Game(Leaderboard())
        g.draw(pygame.Surface((900, 600)), (f, f, f, f), 290, 48)
        g.draw_header(pygame.Surface((900, 600)), 1.0, (f, f, f, f), 2)


class WorldGameTests(unittest.TestCase):
    def test_retrieved_structure_stays_gone_in_a_game(self):
        w = World(["goalpost", "ladder"], respawn=False)
        self.assertEqual(len(w.objects), 2)
        o = w.objects[0]
        w.held, o.state = o, "held"
        o.p[2] = 1.0                                     # above the surface line
        class Ard: claw_open = 0.0
        class R:
            import numpy as np
            p, R = np.zeros(3), np.eye(3)
        w.step(0.01, R, Ard)
        self.assertEqual(w.retrieved, 1)
        self.assertEqual(o.state, "gone")
        for _ in range(int(4 / 0.05)):
            w.step(0.05, R, Ard)
        self.assertEqual(o.state, "gone")
        w.reset()
        self.assertEqual(o.state, "free")


if __name__ == "__main__":
    unittest.main()
