import os
import sys
import unittest

sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))

from rov import config as C                      # noqa: E402
from rov.arduino import ArduinoEmu               # noqa: E402
from rov.physics import Rov, pulse_to_thrust     # noqa: E402


def run(pulses, seconds=3.0, dt=0.01):
    r = Rov()
    for _ in range(int(seconds / dt)):
        r.step(dt, pulses)
    return r


class ArduinoTests(unittest.TestCase):
    def test_parses_commands(self):
        a = ArduinoEmu(0, arm_delay=0)
        a.feed(b"1550c1450d", 1.0)
        self.assertEqual((a.pulses["c"], a.pulses["d"]), (1550, 1450))

    def test_split_across_writes(self):
        a = ArduinoEmu(0, arm_delay=0)
        a.feed(b"15", 1.0)
        a.feed(b"60a", 1.0)
        self.assertEqual(a.pulses["a"], 1560)

    def test_servo_snaps_and_ignores_number(self):
        a = ArduinoEmu(0, arm_delay=0)
        a.feed(b"123y", 1.0)
        self.assertEqual(a.servo_target, 0.0)
        a.feed(b"77z", 1.0)
        self.assertEqual(a.servo_target, 180.0)

    def test_laser_debounce(self):
        a = ArduinoEmu(0, arm_delay=0)
        a.feed(b"10l", 1.0)
        self.assertTrue(a.laser_on)
        a.feed(b"10l", 1.2)          # inside 500 ms: ignored
        self.assertTrue(a.laser_on)
        a.feed(b"10l", 2.0)
        self.assertFalse(a.laser_on)

    def test_arming_delay_buffers_64_bytes_then_runs(self):
        a = ArduinoEmu(0, arm_delay=7.0)
        for _ in range(30):
            a.feed(b"1600a", 1.0)    # 150 bytes sent during arming
        self.assertEqual(a.pulses["a"], 1500)
        self.assertGreater(a.dropped, 0)
        a.update(8.0)
        self.assertEqual(a.pulses["a"], 1600)

    def test_ef_ignored_when_disabled(self):
        a = ArduinoEmu(0, arm_delay=0, ef_enabled=False)
        a.feed(b"1600e", 1.0)
        self.assertEqual(a.pulses["e"], 1500)


class PhysicsTests(unittest.TestCase):
    def test_thrust_curve(self):
        self.assertEqual(pulse_to_thrust(1500), 0.0)
        self.assertEqual(pulse_to_thrust(1510), 0.0)           # deadband
        self.assertAlmostEqual(pulse_to_thrust(1900), C.F_MAX)
        self.assertAlmostEqual(pulse_to_thrust(1100), -C.F_MAX * C.REVERSE_RATIO)

    def test_idle_stays_put(self):
        r = run({}, 3)
        self.assertLess(abs(r.p[1]), 1e-6)

    def test_forward_moves_nose_direction(self):
        r = run({"c": 1400, "d": 1600}, 3)          # c has a CCW prop, so it gets the mirror pulse
        self.assertGreater(r.p[1], 0.2)

    def test_equal_differential_on_cd_yaws_right(self):
        r = run({"c": 1600, "d": 1600}, 3)          # same pulse, opposite props: d (left) forward, c (right) back
        self.assertGreater(r.heading, 5.0)
        self.assertLess(r.heading, 180.0)

    def test_all_vertical_equal_rises(self):
        r = run({"a": 1600, "f": 1600, "b": 1400, "e": 1400}, 3)   # CCW props (b, e) get the mirror pulse
        self.assertLess(r.depth, C.START_DEPTH - 0.05)

    def test_mirrored_pulses_on_cw_and_ccw_props_rise_level(self):
        # a, f are CW and b, e are CCW: each prop pushing in its strong direction, so all four push equally hard
        r = run({"a": 1700, "f": 1700, "b": 1300, "e": 1300}, 3)
        self.assertLess(r.depth, C.START_DEPTH - 0.05)
        self.assertLess(abs(r.roll), 1.0)
        self.assertLess(abs(r.pitch), 1.0)

    def test_vertical_differential_tilts(self):
        r = run({"a": 1600, "e": 1400, "b": 1600, "f": 1400}, 2)   # left side (a CW, e CCW) up, right side down
        self.assertGreater(abs(r.roll), 3.0)       # vertical pairs are on the left/right sides -> roll

    def test_stays_in_pool(self):
        r = run({"c": 1100, "d": 1900}, 20)
        self.assertLess(r.p[1], C.POOL_Y / 2)


if __name__ == "__main__":
    unittest.main()
