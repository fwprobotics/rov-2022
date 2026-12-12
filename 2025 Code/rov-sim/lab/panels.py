"""The Lab app's panels: follow one stick push all the way to a thruster.

    1 JOYSTICK  ->  2 SERIAL  ->  3 ARDUINO  ->  4 ROBOT

  1  what the pad reports (after the macOS remap), and which stick the script is actually acting on
  2  the commands the script wrote to the serial port ("1400a"), latest value per letter
  3  the Arduino's pins and the pulse each ESC is being given
  4  the thrusters on the robot, seen from above, with the direction and strength of each one

Everything is drawn from a telemetry snapshot sent by the simulator (see rov/telemetry.py): read-only, so the Lab
cannot change or slow the simulator.
"""
import math
import re

import pygame

from rov import config as C
from rov.model import CCW_COLOR, CW_COLOR, claw_jaws

# Pins from the committed sketch (2025 Code/current_six_thruster_test.ino). It only attaches a-d; the lines for
# e and f are commented out there (up2 on pin 8, "down2" on pin 9), so those two are a guess from the comments.
PINS = {"a": 5, "b": 3, "c": 7, "d": 4, "e": 8, "f": 9}
PIN_KNOWN = {"a": True, "b": True, "c": True, "d": True, "e": False, "f": False}
SKETCH_NAME = {"a": "up", "b": "down", "c": "forward", "d": "backward", "e": "up2", "f": "down2"}

BG = (10, 18, 32)
PANEL = (16, 26, 42)
EDGE = (60, 90, 120)
TEXT = (225, 232, 245)
DIM = (130, 150, 175)
GOLD = (255, 209, 102)
CYAN = (110, 200, 255)
GREEN = (120, 235, 150)
RED = (255, 120, 120)

# What each stick does in the script (see rov/help_ui.py for the sources). Keys are the old script's names
# (x_position, y_position, p_position, s_position); the rewrite calls them right_x, right_y, left_y, left_x.
BRANCH_NAME = {"x": "forward / back: right_x", "y": "rise / sink: right_y",
               "p": "tilt: left_y", "s": "turn: left_x"}
# The four stick axes: (axis number, name in the rewrite, what it does, flipped so pushing up is positive).
STICK_AXES = {"left": ((0, "left_x", "turn", False), (1, "left_y", "tilt", True)),
              "right": ((2, "right_x", "fwd", False), (3, "right_y", "rise", True))}
SEND_WINDOW = 1.0

_CMD = re.compile(r"(-?\d+)([a-z])")


def winner(axes, max_joy=False):
    """Which branch of the script runs, given the last value of each axis: 'x' (axis 2), 'y' (axis 3), 'p' (axis 1),
    's' (axis 0), or None (everything stops).
    max_joy=False copies the old script's if/elif chain: strictly bigger than the other three, and only p and s have
    the 0.05 deadzone. max_joy=True copies the rewrite's max_joy(): more than 0.05 and bigger than every other stick
    (a tie means nobody)."""
    x, y, p, s = (abs(axes.get(a, 0.0)) for a in (2, 3, 1, 0))
    if max_joy:
        vals = {"x": x, "y": y, "p": p, "s": s}
        for k, v in vals.items():
            if v > 0.05 and sum(1 for o in vals.values() if o >= v) == 1:
                return k
        return None
    if x > y and x > p and x > s:
        return "x"
    if y > x and y > p and y > s:
        return "y"
    if p > s and p > x and p > y and p > 0.05:
        return "p"
    if s > p and s > x and s > y and s > 0.05:
        return "s"
    return None


class SerialTrace:
    """Keeps the latest value (and when it arrived) per command letter, from the new commands in each snapshot."""

    def __init__(self):
        self.last = {}                # letter -> (value, time since boot)
        self.recent = []              # (time, text) of every command, kept for the rate display and the log lines

    def update(self, cmds):
        """cmds: [[time since boot, "1400a"], ...], each command exactly once."""
        for t, text in cmds:
            for value, letter in _CMD.findall(text):
                self.last[letter] = (int(value), t)
                self.recent.append((t, f"{value}{letter}"))
        del self.recent[:-60]

    def rate(self, now_since_boot):
        return sum(1 for t, _ in self.recent if now_since_boot - t <= SEND_WINDOW)


def _title(surf, rect, number, text, small, font):
    pygame.draw.rect(surf, PANEL, rect, border_radius=8)
    pygame.draw.rect(surf, EDGE, rect, 1, border_radius=8)
    badge = pygame.Rect(rect.x + 8, rect.y + 7, 20, 20)
    pygame.draw.rect(surf, GOLD, badge, border_radius=10)
    n = small.render(str(number), True, (20, 20, 20))
    surf.blit(n, (badge.centerx - n.get_width() // 2, badge.centery - n.get_height() // 2))
    surf.blit(font.render(text, True, GOLD), (rect.x + 36, rect.y + 7))


def _arrow_down(surf, x, y):
    pygame.draw.polygon(surf, EDGE, [(x - 8, y), (x + 8, y), (x, y + 8)])


# -- 1: joystick ----------------------------------------------------------------------------------------
def _stick(surf, center, r, vx, vy, active, label, small):
    cx, cy = center
    pygame.draw.circle(surf, (24, 34, 54), center, r)
    pygame.draw.circle(surf, GOLD if active else (70, 90, 120), center, r, 3 if active else 1)
    pygame.draw.line(surf, (50, 66, 90), (cx - r, cy), (cx + r, cy))
    pygame.draw.line(surf, (50, 66, 90), (cx, cy - r), (cx, cy + r))
    dot = (int(cx + vx * (r - 6)), int(cy + vy * (r - 6)))
    pygame.draw.circle(surf, GOLD if active else DIM, dot, 6)
    img = small.render(label, True, TEXT if active else DIM)
    surf.blit(img, (cx - img.get_width() // 2, cy + r + 3))


def _bar(surf, rect, frac, color):
    pygame.draw.rect(surf, (24, 34, 54), rect, border_radius=3)
    w = int(rect.w * max(0.0, min(1.0, frac)))
    if w:
        pygame.draw.rect(surf, color, (rect.x, rect.y, w, rect.h), border_radius=3)
    pygame.draw.rect(surf, (70, 90, 120), rect, 1, border_radius=3)


def draw_joystick(surf, rect, fonts, axes, buttons, max_joy=False):
    huge, big, font, small = fonts
    _title(surf, rect, 1, "JOYSTICK   what the pad reports", small, font)
    note = small.render("y flipped: up = +", True, DIM)
    surf.blit(note, (rect.right - note.get_width() - 10, rect.y + 9))
    win = winner(axes, max_joy)
    r = max(16, min(26, (rect.h - 36 - 24 - 18) // 2))
    cy = rect.y + 34 + r + 2
    x = rect.x + 18 + r
    for side, active, label in (("left", ("s", "p"), "LEFT"), ("right", ("x", "y"), "RIGHT")):
        (ax_x, *_), (ax_y, *_) = STICK_AXES[side]
        on = win in active
        _stick(surf, (x, cy), r, axes.get(ax_x, 0.0), axes.get(ax_y, 0.0), on, label, small)
        width = 0
        for i, (ax, name, job, flip) in enumerate(STICK_AXES[side]):
            value = axes.get(ax, 0.0) * (-1 if flip else 1) + 0.0       # + 0.0: no "-0.00"
            mine = on and win == {0: "s", 1: "p", 2: "x", 3: "y"}[ax]
            img = small.render(f"{ax} {name:<7} {job:<4} {value:+.2f}", True, GOLD if mine else DIM)
            surf.blit(img, (x + r + 8, cy - 14 + i * 16))
            width = max(width, img.get_width())
        x += r + 8 + width + 14 + r
    tx = x - r                                                       # triggers (both rest at -1), then the buttons
    for i, (ax, name) in enumerate(((4, "open"), (5, "close"))):
        y = cy - 26 + i * 15
        surf.blit(small.render(f"{ax} {name}", True, DIM), (tx, y))
        _bar(surf, pygame.Rect(tx + 66, y + 4, 34, 7), (axes.get(ax, -1.0) + 1) / 2, CYAN)
    for i, (num, name) in enumerate(((0, "stop"), (10, "laser"))):
        y = cy + 4 + i * 15
        lit = buttons.get(num, 9.0) < 0.35                           # buttons: seconds since last pressed
        pygame.draw.circle(surf, RED if lit else (70, 46, 46), (tx + 5, y + 7), 5)
        surf.blit(small.render(f"btn {num} {name}", True, TEXT if lit else DIM), (tx + 14, y))
    msg = f"script is acting on: {BRANCH_NAME[win]}" if win else "no stick pushed: everything is told to stop"
    surf.blit(small.render(msg, True, GOLD if win else DIM), (rect.x + 10, rect.bottom - 19))


# -- 2: serial ------------------------------------------------------------------------------------------
def draw_serial(surf, rect, fonts, trace, since_boot):
    huge, big, font, small = fonts
    _title(surf, rect, 2, "SERIAL   what the script writes", small, font)
    rate = small.render(f"{trace.rate(since_boot)} sent in last 1 s", True, DIM)
    surf.blit(rate, (rect.right - rate.get_width() - 10, rect.y + 9))
    col_w = (rect.w - 20) // 6
    for i, letter in enumerate("abcdef"):
        x, y = rect.x + 10, rect.y + 34
        x += i * col_w
        value, t = trace.last.get(letter, (None, 0.0))
        age = since_boot - t if value is not None else None
        fresh = age is not None and age < 0.4
        box = pygame.Rect(x, y, col_w - 6, 46)
        pygame.draw.rect(surf, (24, 34, 54), box, border_radius=6)
        pygame.draw.rect(surf, GOLD if fresh else (70, 90, 120), box, 2 if fresh else 1, border_radius=6)
        surf.blit(font.render(letter, True, GOLD), (x + 6, y + 3))
        col = DIM if value is None or abs(value - C.PULSE_STOP) <= C.PULSE_DEADBAND else TEXT
        surf.blit(font.render("-" if value is None else str(value), True, col), (x + 24, y + 3))
        if value is not None:
            half = int((value - C.PULSE_STOP) / C.PULSE_MAX_DELTA * ((box.w - 12) // 2))
            bar = pygame.Rect(box.x + 6, box.y + 23, box.w - 12, 6)
            mid = bar.centerx
            pygame.draw.rect(surf, (14, 22, 36), bar)
            pygame.draw.rect(surf, GREEN if half >= 0 else RED, (min(mid, mid + half), bar.y, abs(half), bar.h))
            pygame.draw.line(surf, (150, 165, 190), (mid, bar.y - 2), (mid, bar.bottom + 2))
            surf.blit(small.render(f"{age:.1f}s ago", True, DIM), (x + 6, y + 30))
    log = "  ".join(text for _, text in trace.recent[-8:])
    surf.blit(small.render(("latest: " + log) if log else "nothing sent yet", True, DIM), (rect.x + 10, rect.bottom - 19))


# -- 3: arduino -----------------------------------------------------------------------------------------
def draw_arduino(surf, rect, fonts, snap, trace, since_boot):
    huge, big, font, small = fonts
    _title(surf, rect, 3, "ARDUINO   pins and ESC pulses", small, font)
    armed = snap["armed"]
    status = "armed" if armed else f"booting: ignoring serial for {snap['arm_left']:.1f} s more"
    img = small.render(status, True, GREEN if armed else GOLD)
    surf.blit(img, (rect.right - img.get_width() - 10, rect.y + 9))
    col_w = (rect.w - 20) // 6
    for i, letter in enumerate("abcdef"):
        x, y = rect.x + 10 + i * col_w, rect.y + 34
        pulse = snap["pulses"].get(letter, C.PULSE_STOP)
        d = pulse - C.PULSE_STOP
        live = abs(d) > C.PULSE_DEADBAND
        box = pygame.Rect(x, y, col_w - 6, 58)
        pygame.draw.rect(surf, (24, 34, 54), box, border_radius=6)
        pygame.draw.rect(surf, GREEN if live and d > 0 else (RED if live else (70, 90, 120)), box, 2 if live else 1, border_radius=6)
        known = PIN_KNOWN[letter]
        surf.blit(font.render(f"pin {PINS[letter]}{'' if known else '?'}", True, TEXT if known else DIM), (x + 6, y + 3))
        surf.blit(small.render(f"{letter}: {SKETCH_NAME[letter]}", True, GOLD if known else DIM), (x + 6, y + 22))
        word = ("fwd" if d > 0 else "rev") if live else "idle"
        surf.blit(small.render(f"{pulse} {word}", True, (GREEN if d > 0 else RED) if live else DIM), (x + 6, y + 38))
    # second row: the two things that are not thrusters. Claw: servo on A9, "y" writes 0 and "z" writes 180 (the number
    # in the command is ignored by the sketch). Laser: "l" toggles pin 6 (debounced to 500 ms).
    y2 = rect.y + 34 + 58 + 8
    def fresh(*letters):
        return any(trace.last.get(l, (None, -9.0))[1] > since_boot - 0.4 for l in letters)
    angle = snap["servo"]
    for x, w, title, sub, on in ((rect.x + 10, col_w * 3 - 6, "claw servo  pin A9", "y: servo 0   z: servo 180", fresh("y", "z")),
                                 (rect.x + 10 + col_w * 3, col_w * 3 - 6, "laser  pin 6", "l: toggle (500 ms debounce)", fresh("l"))):
        box = pygame.Rect(x, y2, w, 58)
        pygame.draw.rect(surf, (24, 34, 54), box, border_radius=6)
        pygame.draw.rect(surf, GOLD if on else (70, 90, 120), box, 2 if on else 1, border_radius=6)
        surf.blit(font.render(title, True, TEXT), (x + 6, y2 + 3))
        surf.blit(small.render(sub, True, GOLD if on else DIM), (x + 6, y2 + 22))
        if title.startswith("claw"):
            bar = pygame.Rect(x + 6, y2 + 42, w - 150, 8)
            _bar(surf, bar, angle / 180.0, CYAN)
            state = "servo 0 (y)" if angle < 5 else ("servo 180 (z)" if angle > 175 else f"servo {angle:3.0f} deg")
            surf.blit(small.render(state, True, TEXT), (bar.right + 8, y2 + 38))
        else:
            pygame.draw.circle(surf, GREEN if snap["laser"] else (50, 70, 50), (x + 14, y2 + 46), 6)
            surf.blit(small.render("ON" if snap["laser"] else "off", True, GREEN if snap["laser"] else DIM), (x + 28, y2 + 39))
    surf.blit(small.render("pins 8, 9 (e, f) guessed from commented-out lines in the sketch", True, DIM), (rect.x + 10, rect.bottom - 19))


# -- 4: robot -------------------------------------------------------------------------------------------
def draw_robot(surf, rect, fonts, snap):
    huge, big, font, small = fonts
    _title(surf, rect, 4, "ROBOT   thrusters, seen from above", small, font)
    img = small.render("layout confirmed on the robot", True, DIM)
    surf.blit(img, (rect.right - img.get_width() - 10, rect.y + 9))
    # the robot's nose points up the panel; the claw sticks out 0.22 m past the front, so leave room for it above
    avail = rect.h - 44 - 24 - 14
    scale = min(avail / (C.L / 2 + 0.22 + C.L / 2 + 0.06), (rect.w - 40) / 1.9)
    cx, cy = rect.centerx, rect.y + 44 + 24 + int((C.L / 2 + 0.22) * scale)
    px = lambda x, y: (int(cx + x * scale), int(cy - y * scale))
    body = pygame.Rect(0, 0, int(C.W * scale), int(C.L * scale))
    body.center = (cx, cy)
    pygame.draw.rect(surf, (30, 44, 66), body, border_radius=6)
    pygame.draw.rect(surf, (110, 130, 160), body, 2, border_radius=6)
    # claw: its body, then the two fingers, drawn open or closed from the servo (angle 0 = open, 180 = closed)
    openness = 1.0 - snap["servo"] / 180.0
    cb = pygame.Rect(0, 0, int(0.12 * scale), int(0.08 * scale))
    cb.center = px(0.0, C.L / 2 + 0.04)
    pygame.draw.rect(surf, GOLD, cb, border_radius=3)
    for jaw in claw_jaws(openness):
        pts = [px(v[0], v[1]) for v in jaw]
        pygame.draw.lines(surf, GOLD, False, pts, max(4, int(scale * 0.028)))
        for pt in pts:
            pygame.draw.circle(surf, GOLD, pt, max(3, int(scale * 0.016)))
    state = "OPEN" if openness > 0.95 else ("CLOSED" if openness < 0.05 else f"{openness * 100:.0f}% open")
    lab = small.render(f"claw {state}", True, GOLD)
    surf.blit(lab, (cx - lab.get_width() // 2, px(0.0, C.L / 2 + 0.22)[1] - 18))
    ring = max(14, int(scale * 0.075))
    for letter, t in snap["thrusters"].items():
        thrust = snap["thrust"].get(letter, 0.0)
        thrust = 0.0 if abs(thrust) < 0.05 else thrust            # no "-0.0 N"
        mag = min(1.0, abs(thrust) / C.F_MAX)
        on = mag > 0.03
        p = px(t["pos"][0], t["pos"][1])
        side = -1 if t["pos"][0] < 0 else 1
        spin = "CW" if t.get("cw", True) else "CCW"                 # the sim's propeller setting (Settings, S)
        spin_col = CW_COLOR if t.get("cw", True) else CCW_COLOR     # ring + label colour = propeller
        # signed as the robot feels it: + = up (corners) or forward (c, d), whichever way the prop is mounted
        push = thrust * (t["dir"][2] if t["kind"] == "vertical" else t["dir"][1]) + 0.0
        n = small.render(f"{push:+5.1f} N", True, TEXT if on else DIM)
        if t["kind"] == "vertical":
            up = thrust * t["dir"][2] > 0
            col = (60, 200, 120) if up else (230, 100, 100)
            if on:
                pygame.draw.circle(surf, col, p, ring + int(8 * mag))
            pygame.draw.circle(surf, spin_col, p, ring, 3)
            word = font.render(("UP" if up else "DOWN") if on else "off", True, col if on else DIM)
            tx = p[0] + side * (ring + 14)
            surf.blit(word, (tx - (word.get_width() if side < 0 else 0), p[1] - 14))
            surf.blit(n, (tx - (n.get_width() if side < 0 else 0), p[1] + 3))
            sp = small.render(spin, True, spin_col)              # beside UP/DOWN/off, on the outside
            surf.blit(sp, (tx - word.get_width() - 6 - sp.get_width() if side < 0 else tx + word.get_width() + 6, p[1] - 11))
        else:
            fwd = thrust * t["dir"][1] > 0
            col = (60, 200, 120) if fwd else (230, 100, 100)
            if on:
                length = int(ring + 8 + 0.5 * scale * mag)
                tip = (p[0], p[1] - length if fwd else p[1] + length)
                pygame.draw.line(surf, col, p, tip, 8)
                pygame.draw.circle(surf, col, tip, 7)
            pygame.draw.circle(surf, spin_col, p, ring - 3, 3)
            nn = small.render((("fwd " if fwd else "back ") if on else "") + f"{push:+.1f} N", True, TEXT if on else DIM)
            tx = p[0] - nn.get_width() - ring - 4 if side < 0 else p[0] + ring + 4      # beside it, clear of the corner thrusters
            surf.blit(nn, (tx, p[1] - 6))
            sp = small.render(spin, True, spin_col)              # same line as the force, on the outside
            surf.blit(sp, (tx - 6 - sp.get_width() if side < 0 else tx + nn.get_width() + 6, p[1] - 6))
        ltr = font.render(letter, True, (255, 255, 255))
        surf.blit(ltr, (p[0] - ltr.get_width() // 2, p[1] - ltr.get_height() // 2))
    lines = (f"pitch {snap['pitch']:+5.1f} deg", f"roll  {snap['roll']:+5.1f} deg",
             f"yaw rate {math.degrees(snap['yaw_rate']):+5.1f} deg/s")
    for i, line in enumerate(lines):
        surf.blit(small.render(line, True, TEXT), (rect.x + 12, rect.y + 40 + i * 16))
    surf.blit(small.render("green = pushing up / forward", True, GREEN), (rect.x + 12, rect.bottom - 36))
    surf.blit(small.render("red = pushing down / back", True, RED), (rect.x + 12, rect.bottom - 20))

def draw_chain(surf, rect, fonts, snap, trace, max_joy=False):
    """Draw the four panels top to bottom inside `rect` with arrows between them. snap: a telemetry snapshot;
    trace: the SerialTrace the caller feeds with snap["cmds"]; max_joy: the script picks its stick with max_joy()
    (the rewrite) rather than the old if/elif chain. Returns the four panel rects."""
    pygame.draw.rect(surf, BG, rect)
    gap = 12
    total = rect.h - 3 * gap - 12
    heights = [int(total * f) for f in (0.18, 0.16, 0.27)]
    heights.append(total - sum(heights))                       # the robot gets the rest: it needs the room
    rects, y = [], rect.y + 6
    for h in heights:
        rects.append(pygame.Rect(rect.x + 6, y, rect.w - 12, h))
        y += h + gap
    draw_joystick(surf, rects[0], fonts, snap["axes"], snap["buttons"], max_joy)
    draw_serial(surf, rects[1], fonts, trace, snap["t"])
    draw_arduino(surf, rects[2], fonts, snap, trace, snap["t"])
    draw_robot(surf, rects[3], fonts, snap)
    for r in rects[:3]:
        _arrow_down(surf, r.centerx, r.bottom + 2)
    return rects
