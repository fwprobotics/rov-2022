import json
import os
import socket
import sys
import unittest

os.environ.setdefault("SDL_VIDEODRIVER", "dummy")
sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))

import pygame  # noqa: E402

from lab.panels import SerialTrace, draw_chain, winner  # noqa: E402
from rov import model, telemetry  # noqa: E402
from rov.arduino import ArduinoEmu  # noqa: E402
from rov.physics import Rov  # noqa: E402


def make_snapshot(axes=None, buttons=None, feed=b"1590c1410a"):
    ard = ArduinoEmu(0.0, arm_delay=0)
    ard.feed(feed, 1.0)
    return telemetry.snapshot(1.1, ard, Rov(), model.THRUSTERS, axes or {}, buttons or {})


class WinnerTests(unittest.TestCase):
    """winner() must agree with the script's own if/elif chain (x=axis 2, y=axis 3, p=axis 1, s=axis 0)."""

    def test_each_stick_wins_when_pushed_furthest(self):
        self.assertEqual(winner({2: 0.9}), "x")
        self.assertEqual(winner({3: -0.9}), "y")
        self.assertEqual(winner({1: 0.6}), "p")
        self.assertEqual(winner({0: -0.6}), "s")

    def test_only_the_furthest_stick_acts(self):
        self.assertEqual(winner({2: 0.5, 0: 0.9}), "s")
        self.assertEqual(winner({2: 0.9, 3: 0.5, 1: 0.8, 0: 0.7}), "x")

    def test_rest_and_ties_do_nothing(self):
        self.assertIsNone(winner({}))
        self.assertIsNone(winner({0: 0.04, 1: 0.03}))            # inside the script's 0.05 dead zone
        self.assertIsNone(winner({2: 0.5, 3: 0.5}))              # an exact tie: no branch claims it


class SerialTraceTests(unittest.TestCase):
    def test_keeps_latest_value_per_letter(self):
        trace = SerialTrace()
        trace.update([[1.0, "1600c"], [1.1, "1400a"]])
        trace.update([[2.0, "1500c"]])
        trace.update([])                                         # nothing new
        self.assertEqual(trace.last["c"][0], 1500)
        self.assertEqual(trace.last["a"][0], 1400)
        self.assertEqual(len(trace.recent), 3)
        self.assertEqual(trace.rate(2.5), 1)                     # at 2.5 s only the 2.0 s command is within the last second


class TelemetryTests(unittest.TestCase):
    def test_snapshot_is_plain_json_and_round_trips(self):
        snap, n = make_snapshot(axes={2: 0.9, 0: -0.1}, buttons={0: 0.5})
        out = telemetry.decode(json.dumps(snap).encode())
        self.assertEqual(out["axes"], {2: 0.9, 0: -0.1})          # axis numbers come back as ints
        self.assertAlmostEqual(out["buttons"][0], 0.6)             # pressed at 0.5 s, snapshot taken at 1.1 s: 0.6 s ago
        self.assertEqual(set(out["thrusters"]), set("abcdef"))
        self.assertEqual(out["pulses"]["c"], 1590)
        self.assertEqual(n, 1)

    def test_each_command_is_sent_once(self):
        ard = ArduinoEmu(0.0, arm_delay=0)
        ard.feed(b"1590c", 1.0)
        s1, i = telemetry.snapshot(1.1, ard, Rov(), model.THRUSTERS, {}, {}, 0)
        ard.feed(b"1410a", 1.2)
        s2, i = telemetry.snapshot(1.3, ard, Rov(), model.THRUSTERS, {}, {}, i)
        s3, i = telemetry.snapshot(1.4, ard, Rov(), model.THRUSTERS, {}, {}, i)
        self.assertEqual([c[1] for c in s1["cmds"]], ["1590c"])
        self.assertEqual([c[1] for c in s2["cmds"]], ["1410a"])
        self.assertEqual(s3["cmds"], [])

    def test_publisher_reaches_a_listener_and_survives_having_none(self):
        listener = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
        listener.bind(("127.0.0.1", 0))
        listener.settimeout(2)
        port = listener.getsockname()[1]
        ard = ArduinoEmu(0.0, arm_delay=0)
        pub = telemetry.Publisher(port=port)
        self.assertTrue(pub.due(1.0))
        pub.send(1.0, ard, Rov(), model.THRUSTERS, {1: 0.5}, {})
        self.assertFalse(pub.due(1.01))                          # throttled to 20 a second
        self.assertEqual(telemetry.decode(listener.recvfrom(65535)[0])["axes"], {1: 0.5})
        listener.close()
        pub.send(2.0, ard, Rov(), model.THRUSTERS, {}, {})         # nobody listening any more: must not raise
        self.assertFalse(telemetry.Publisher(enabled=False).due(1.0))


class DrawTests(unittest.TestCase):
    def test_all_four_panels_draw_at_a_small_and_a_normal_size(self):
        pygame.font.init()
        f = pygame.font.SysFont("menlo,monaco,courier", 13)
        fonts = (f, f, f, f)
        for size in ((640, 700), (520, 560)):
            surf = pygame.Surface(size)
            snap, _ = make_snapshot(axes={2: 0.9}, buttons={0: 0.1})
            trace = SerialTrace()
            trace.update(snap["cmds"])
            rects = draw_chain(surf, pygame.Rect(0, 0, *size), fonts, telemetry.decode(json.dumps(snap).encode()), trace)
            self.assertEqual(len(rects), 4)
            self.assertTrue(all(surf.get_rect().contains(r) for r in rects))


if __name__ == "__main__":
    unittest.main()
