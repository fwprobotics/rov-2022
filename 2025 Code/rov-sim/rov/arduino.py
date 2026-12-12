"""Emulates current_six_thruster_test.ino, quirks included.

Wire format from the Python side: "<int><letter>", e.g. "1550c".
  a,b,c,d (and e,f)  -> ESC pulse width in microseconds
  y -> claw servo write(0)      z -> claw servo write(180)   (the number is ignored)
  l -> laser toggle, debounced 500 ms

Quirks reproduced on purpose:
  * setup() does delay(7000): nothing is processed for 7 s; only the first 64 bytes
    sent during that time survive (hardware serial buffer), the rest are dropped.
  * Serial.parseInt() skips junk before the number; the letter is read after it.
  * The servo only ever goes to 0 or 180.
"""
from collections import deque

from . import config as C


class ArduinoEmu:
    def __init__(self, now, arm_delay=None, ef_enabled=None):
        self.boot = now
        self.arm_delay = C.ARM_DELAY if arm_delay is None else arm_delay
        self.ef_enabled = C.EF_ENABLED if ef_enabled is None else ef_enabled
        self.buf = bytearray()
        self.dropped = 0
        self.pulses = {k: C.PULSE_STOP for k in "abcdef"}
        self.servo_target = 90.0       # unknown until the first y/z
        self.servo_angle = 90.0
        self.laser_on = False
        self._laser_time = now         # mytime = millis() at global init
        self.log = deque(maxlen=14)    # (time, text) of what arrived (for the HUD)
        self.history = []              # full (time, text) record, for offline analysis

    # -- serial in -------------------------------------------------------------
    def armed(self, now):
        return now - self.boot >= self.arm_delay

    def feed(self, data: bytes, now):
        for byte in data:
            if not self.armed(now) and len(self.buf) >= C.SERIAL_BUF:
                self.dropped += 1
                continue
            self.buf.append(byte)
        self.log.append((now - self.boot, data.decode(errors="replace")))
        self.history.append((now - self.boot, data.decode(errors="replace")))
        self.update(now)

    def update(self, now, dt=0.0):
        if self.armed(now):
            self._drain(now)
        if dt:
            step = C.SERVO_SPEED_DEG_S * dt
            delta = self.servo_target - self.servo_angle
            self.servo_angle += max(-step, min(step, delta))

    # -- Serial.parseInt() + Serial.read() ----------------------------------------
    def _drain(self, now):
        buf = self.buf
        while buf:
            i = 0
            while i < len(buf) and not (48 <= buf[i] <= 57 or buf[i] == 45):
                i += 1                              # parseInt skips non-numeric junk
            if i >= len(buf):
                del buf[:]
                return
            j = i + 1 if buf[i] == 45 else i
            k = j
            while k < len(buf) and 48 <= buf[k] <= 57:
                k += 1
            if k >= len(buf):
                return                              # number (or its letter) not complete yet
            value = int(buf[i:k]) if k > j else 0
            ch = chr(buf[k])
            del buf[: k + 1]
            self._dispatch(value, ch, now)

    def _dispatch(self, value, ch, now):
        if ch == "y":
            self.servo_target = 0.0
        elif ch == "z":
            self.servo_target = 180.0
        elif ch == "l":
            if not self.laser_on and now - self._laser_time > C.LASER_DEBOUNCE:
                self.laser_on, self._laser_time = True, now
            if self.laser_on and now - self._laser_time > C.LASER_DEBOUNCE:
                self.laser_on, self._laser_time = False, now
        elif ch in "abcd" or (ch in "ef" and self.ef_enabled):
            self.pulses[ch] = max(544, min(2400, value))   # Servo::writeMicroseconds clamps

    @property
    def claw_open(self):
        """0.0 = closed (servo 180) .. 1.0 = open (servo 0)."""
        return 1.0 - self.servo_angle / 180.0
