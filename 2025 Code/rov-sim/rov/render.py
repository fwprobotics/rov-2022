"""Small software 3D renderer (pygame + numpy): pool, robot model, thrust arrows, HUD."""
import math

import numpy as np
import pygame

from . import config as C
from . import model as M

from collections import deque

INPUT_EVENTS = deque(maxlen=12)   # filled by sim_main: recent raw joystick events for the HUD
LIGHT = np.array([0.3, -0.4, 0.86])
LIGHT /= np.linalg.norm(LIGHT)
PERP = {0: ((0, 1, 0), (0, 0, 1)), 1: ((1, 0, 0), (0, 0, 1)), 2: ((1, 0, 0), (0, 1, 0))}


class _View:
    """Shared projection: a camera is an eye plus right/forward/up unit vectors and a focal length in pixels."""

    def project(self, p):
        d = p - self.eye
        z = float(d @ self.f)
        if z < 0.05:
            return None
        return (self.cx + self.focal * float(d @ self.r) / z, self.cy - self.focal * float(d @ self.u) / z, z)


class Camera(_View):
    """Orbit camera looking at the robot from outside. Yaw/pitch/distance are changed by mouse, keys and buttons."""
    DIST_MIN, DIST_MAX = 0.5, 10.0

    def __init__(self):
        self.yaw, self.pitch, self.dist = 0.9, 0.35, 2.2
        self.follow = False
        self.cx_frac = 0.58            # the HUD panel covers the left of the window, so centre in the rest

    def reset(self):
        self.yaw, self.pitch, self.dist = 0.9, 0.35, 2.2

    def zoom(self, factor):
        self.dist = max(self.DIST_MIN, min(self.DIST_MAX, self.dist * factor))

    def rotate(self, dyaw, dpitch):
        self.yaw += dyaw
        self.pitch = max(-1.2, min(1.45, self.pitch + dpitch))

    def setup(self, target, heading_rad, size):
        yaw = self.yaw + (heading_rad if self.follow else 0.0)
        cp = math.cos(self.pitch)
        eye = target + self.dist * np.array([cp * math.sin(yaw), -cp * math.cos(yaw), math.sin(self.pitch)])
        f = target - eye
        f /= np.linalg.norm(f)
        r = np.cross(f, [0.0, 0.0, 1.0])
        r /= np.linalg.norm(r)
        self.eye, self.f, self.r, self.u = eye, f, r, np.cross(r, f)
        self.focal = 0.95 * size[1]
        self.cx, self.cy = size[0] * self.cx_frac, size[1] * 0.5


class FrontCamera(_View):
    """The camera bolted to the front of the robot: looks along the robot's nose, tilted down toward the claw."""
    cx_frac = 0.5

    def setup(self, rov, size):
        pitch = math.radians(C.CAM_PITCH_DEG)
        fb = np.array([0.0, math.cos(pitch), math.sin(pitch)])          # forward in the body frame
        rb = np.array([1.0, 0.0, 0.0])
        self.eye = rov.p + rov.R @ np.array(C.CAM_POS)
        self.f, self.r = rov.R @ fb, rov.R @ rb
        self.u = np.cross(self.r, self.f)
        self.focal = 0.62 * size[0]                                       # ~80 degree wide-angle lens
        self.cx, self.cy = size[0] * 0.5, size[1] * 0.5


def _shade(color, normal_world):
    lam = abs(float(normal_world @ LIGHT))
    k = 0.42 + 0.58 * lam
    return tuple(min(255, int(c * k)) for c in color)


class Scene:
    """Collects drawable items for one frame, sorted back-to-front (painter's algorithm)."""

    def __init__(self, cam, R, p):
        self.cam, self.R, self.p, self.items = cam, R, p, []

    def w(self, pb):  # body -> world
        return self.p + self.R @ np.asarray(pb, dtype=float)

    def poly(self, pts_world, color, normal_world=None, bias=0.0):
        proj = [self.cam.project(q) for q in pts_world]
        if any(q is None for q in proj):
            return
        if normal_world is not None:
            color = _shade(color, normal_world)
        depth = sum(q[2] for q in proj) / len(proj) + bias
        self.items.append((depth, "poly", color, [(q[0], q[1]) for q in proj]))

    def line(self, a, b, color, width, bias=0.0):
        pa, pb = self.cam.project(a), self.cam.project(b)
        if pa is None or pb is None:
            return
        self.items.append(((pa[2] + pb[2]) / 2 + bias, "line", color, (pa[:2], pb[:2]), width))

    def box(self, center, size, color):
        sx, sy, sz = (s / 2 for s in size)
        c = np.asarray(center, dtype=float)
        v = [c + np.array([x * sx, y * sy, z * sz]) for z in (-1, 1) for y in (-1, 1) for x in (-1, 1)]
        faces = [((0, 1, 3, 2), (0, 0, -1)), ((4, 5, 7, 6), (0, 0, 1)), ((0, 1, 5, 4), (0, -1, 0)),
                 ((2, 3, 7, 6), (0, 1, 0)), ((0, 2, 6, 4), (-1, 0, 0)), ((1, 3, 7, 5), (1, 0, 0))]
        for idx, n in faces:
            self.poly([self.w(v[i]) for i in idx], color, self.R @ np.array(n, dtype=float))

    def cylinder(self, center, axis, radius, length, color, n=14):
        a = np.zeros(3)
        a[axis] = 1.0
        u, v = (np.array(x, dtype=float) for x in PERP[axis])
        c = np.asarray(center, dtype=float)
        ang = [2 * math.pi * i / n for i in range(n)]
        rim = [radius * (math.cos(t) * u + math.sin(t) * v) for t in ang]
        for i in range(n):
            j = (i + 1) % n
            quad = [c + rim[i] - a * length / 2, c + rim[j] - a * length / 2,
                    c + rim[j] + a * length / 2, c + rim[i] + a * length / 2]
            mid = (rim[i] + rim[j]) / 2
            self.poly([self.w(q) for q in quad], color, self.R @ (mid / (np.linalg.norm(mid) + 1e-9)))
        for s in (-1, 1):
            self.poly([self.w(c + r + a * s * length / 2) for r in rim], color, self.R @ (a * s))

    def pipe_world(self, a, b, radius, color, n=10, caps=True):
        """A cylinder between two WORLD points (used for the free-floating PVC objects), with end caps."""
        d = b - a
        length = float(np.linalg.norm(d))
        if length < 1e-6:
            return
        ax = d / length
        t = np.array([0.0, 0.0, 1.0]) if abs(ax[2]) < 0.9 else np.array([1.0, 0.0, 0.0])
        u = np.cross(ax, t)
        u /= np.linalg.norm(u)
        v = np.cross(ax, u)
        rim = [radius * (math.cos(2 * math.pi * i / n) * u + math.sin(2 * math.pi * i / n) * v) for i in range(n)]
        for i in range(n):
            j = (i + 1) % n
            mid = rim[i] + rim[j]
            self.poly([a + rim[i], a + rim[j], b + rim[j], b + rim[i]], color, mid / (np.linalg.norm(mid) + 1e-9))
        if caps:
            self.poly([a + r for r in rim], color, -ax)
            self.poly([b + r for r in rim], color, ax)

    def draw(self, surf):
        for item in sorted(self.items, key=lambda it: -it[0]):
            if item[1] == "poly":
                pygame.draw.polygon(surf, item[2], item[3])
            else:
                pygame.draw.line(surf, item[2], item[3][0], item[3][1], item[4])


def _draw_pool(surf, cam):
    hx, hy, d = C.POOL_X / 2, C.POOL_Y / 2, C.POOL_DEPTH
    corners = lambda z: [np.array(p) for p in ((-hx, -hy, z), (hx, -hy, z), (hx, hy, z), (-hx, hy, z))]
    top, bot = corners(0.0), corners(-d)
    def seg(a, b, col, w=1):
        pa, pb = cam.project(a), cam.project(b)
        if pa and pb:
            pygame.draw.line(surf, col, pa[:2], pb[:2], w)
    for i in range(4):
        seg(top[i], top[(i + 1) % 4], (90, 150, 200), 2)
        seg(bot[i], bot[(i + 1) % 4], (60, 100, 140), 2)
        seg(top[i], bot[i], (60, 100, 140), 1)
    for k in range(-int(hx), int(hx) + 1):
        seg(np.array([k, -hy, -d]), np.array([k, hy, -d]), (40, 70, 100))
    for k in range(-int(hy), int(hy) + 1):
        seg(np.array([-hx, k, -d]), np.array([hx, k, -d]), (40, 70, 100))


def draw_world(surf, cam, rov, ard, world=None, label_font=None, front=False, fx=None):
    """Draw the pool and robot from `cam`. front=True is the robot's own camera: no labels or debug arrows."""
    w, h = surf.get_size()
    for y in range(0, h, 6):                                    # water gradient
        t = y / h
        pygame.draw.rect(surf, (int(8 + 14 * t), int(28 + 40 * t), int(52 + 40 * t)), (0, y, w, 6))
    if front:
        cam.setup(rov, (w, h))
    else:
        cam.setup(rov.p, math.radians(rov.heading), (w, h))
    _draw_pool(surf, cam)

    # shadow + plumb line to the floor
    floor = -C.POOL_DEPTH
    ring = []
    for i in range(20):
        t = 2 * math.pi * i / 20
        q = cam.project(np.array([rov.p[0] + 0.28 * math.cos(t), rov.p[1] + 0.34 * math.sin(t), floor]))
        if q:
            ring.append(q[:2])
    if len(ring) > 3:
        pygame.draw.polygon(surf, (12, 28, 44), ring)
    a, b = cam.project(rov.p), cam.project(np.array([rov.p[0], rov.p[1], floor]))
    if a and b:
        pygame.draw.line(surf, (70, 110, 150), a[:2], b[:2], 1)

    sc = Scene(cam, rov.R, rov.p)
    for a_, b_ in M.FRAME_LINES:
        sc.line(sc.w(a_), sc.w(b_), (200, 215, 90), 5)
    for tube in M.TUBES:
        sc.cylinder(tube["pos"], tube["axis"], tube["radius"], tube["length"], tube["color"])
    for name, t in M.THRUSTERS.items():
        sc.cylinder(t["pos"], t["axis"], t["radius"], t["length"], t["color"], n=12)
        n = rov.thrust[name] / C.F_MAX                           # arrow: where the water goes is opposite
        if abs(n) > 0.02 and not front:
            tip = t["pos"] + t["dir"] * n * 0.30
            col = (90, 255, 130) if n > 0 else (255, 90, 90)
            sc.line(sc.w(t["pos"]), sc.w(tip), col, 4, bias=-1.0)
    sc.box(M.CLAW_BODY["pos"], M.CLAW_BODY["size"], M.CLAW_BODY["color"])
    jaw_open = world.jaw_open if world is not None else ard.claw_open
    for jaw in M.claw_jaws(jaw_open):
        for p0, p1 in zip(jaw, jaw[1:]):
            sc.line(sc.w(p0), sc.w(p1), (235, 235, 235), 7)
    if ard.laser_on:
        nose = sc.w(np.array([0.0, C.L / 2 + 0.26, 0.0]))
        far = sc.w(np.array([0.0, C.L / 2 + 3.0, 0.0]))
        sc.line(nose, far, (255, 40, 40), 3, bias=-1.0)
    if world is not None:
        for o in world.objects:
            if o.state in ("respawn", "gone"):
                continue
            held = o.state == "held"
            col = (255, 214, 90) if held else (236, 236, 228)           # white PVC
            fit = (255, 170, 40) if held else (70, 130, 215)            # blue fittings where pipes join
            segs = o.endpoints_world()
            ends = {}
            for a_, b_ in segs:
                for e_ in (a_, b_):
                    ends[tuple(np.round(e_, 3))] = ends.get(tuple(np.round(e_, 3)), 0) + 1
            for a_, b_ in segs:
                sc.pipe_world(a_, b_, C.PIPE_R, col)
                d_ = (b_ - a_) / (np.linalg.norm(b_ - a_) + 1e-9)
                for e_, sgn in ((a_, 1.0), (b_, -1.0)):                  # collar sits just inside each joined end
                    if ends[tuple(np.round(e_, 3))] >= 2:
                        sc.pipe_world(e_ - sgn * d_ * 0.012, e_ + sgn * d_ * 0.030, C.PIPE_R * 1.55, fit)
    sc.draw(surf)
    if fx is not None:
        fx.draw(surf, cam)                                       # confetti: drawn over the scene, it is mostly above the water
    if label_font is not None and not front:                   # letter of each thruster, floating over it
        for name, t in M.THRUSTERS.items():
            q = cam.project(sc.w(t["pos"] + np.array([0.0, 0.0, 0.07])))
            if q:
                img = label_font.render(name + ("*" if t["reversed"] else ""), True, (255, 255, 255))
                box = img.get_rect(center=(int(q[0]), int(q[1])))
                pygame.draw.rect(surf, (10, 16, 28), box.inflate(8, 4), border_radius=4)
                surf.blit(img, box)


def draw_hud(surf, font, small, rov, ard, now, extra, world=None, top=0):
    """The left-hand readout panel, starting `top` px down (below the header bar)."""
    pad = 14
    pygame.draw.rect(surf, (8, 14, 24), (0, top, 290, surf.get_height() - top))
    pygame.draw.line(surf, (60, 90, 120), (290, top), (290, surf.get_height()))

    def text(s, x, y, col=(215, 225, 240), f=font):
        surf.blit(f.render(s, True, col), (x, y))
        return y + f.get_height() + 2

    y = top + pad
    if not ard.armed(now):
        y = text(f"Arduino ARMING... {ard.arm_delay - (now - ard.boot):.1f}s", pad, y, (255, 160, 60))
        y = text(f"buffered {len(ard.buf)}B  dropped {ard.dropped}B", pad, y, (200, 140, 80), small)
    else:
        y = text("Arduino ready", pad, y, (120, 220, 150))
    y += 6
    sp = rov.v
    for label, val in (("depth", f"{rov.depth:5.2f} m"), ("heading", f"{rov.heading:5.0f} deg"),
                       ("pitch", f"{rov.pitch:+5.1f} deg"), ("roll", f"{rov.roll:+5.1f} deg"),
                       ("fwd speed", f"{sp[1]:+5.2f} m/s"), ("vert speed", f"{(rov.R @ sp)[2]:+5.2f} m/s")):
        y = text(f"{label:<11}{val}", pad, y)
    y += 8
    y = text("THRUSTERS (pulse us)", pad, y, (150, 180, 210), small)
    from . import model as _M
    names = {k: f"{k} {t['label'].replace('left ', 'L-').replace('right ', 'R-').replace('under ', 'U-')}"
             + ("*" if t["reversed"] else "") for k, t in _M.THRUSTERS.items()}
    for k in "abcdef":
        p = ard.pulses[k]
        y = text(f"{names[k]:<12}{p}", pad, y)
        n = rov.thrust[k] / C.F_MAX
        bx, bw = pad + 222, 56
        pygame.draw.rect(surf, (30, 45, 65), (bx - bw // 2, y - 15, bw, 10))
        col = (90, 220, 120) if n >= 0 else (240, 100, 100)
        pygame.draw.rect(surf, col, (bx if n >= 0 else bx + n * bw / 2, y - 15, abs(n) * bw / 2, 10))
    y += 8
    jaw = world.jaw_open if world is not None else ard.claw_open
    gap = "HOLDING" if (world is not None and world.held) else ("OPEN" if jaw > 0.5 else "CLOSED")
    y = text(f"claw   {gap}  jaws {jaw * 100:3.0f}%  servo {ard.servo_angle:3.0f}", pad, y)
    y = text(f"laser  {'ON' if ard.laser_on else 'off'}", pad, y, (255, 90, 90) if ard.laser_on else (215, 225, 240))
    if world is not None:
        held = world.held.name if world.held else "nothing"
        y = text(f"holding: {held}", pad, y, (255, 214, 90) if world.held else (215, 225, 240))
        y = text(f"RETRIEVED: {world.retrieved}", pad, y, (120, 230, 150))
    y += 8
    y = text("SERIAL RX (newest last)", pad, y, (150, 180, 210), small)
    for t, s in list(ard.log)[-7:]:
        y = text(f"{t:6.1f}s {s.strip()[:22]}", pad, y, (170, 190, 215), small)
    y += 6
    y = text("CONTROLLER INPUT (raw)", pad, y, (150, 180, 210), small)
    for s in list(INPUT_EVENTS)[-5:]:
        y = text(s, pad, y, (200, 200, 140), small)
    for line in extra:
        y = text(line, pad, y, (150, 160, 180), small)
    help_lines = ("drag/arrows: rotate  wheel/+/-: zoom", "C: front camera  V: swap views", "0: reset view  F: follow heading",
                  "L: laser  S: settings  H: how to drive")
    help_y = surf.get_height() - len(help_lines) * (small.get_height() + 2) - pad
    for s_ in help_lines:
        help_y = text(s_, pad, help_y, (120, 140, 165), small)


def draw_frame(surf, rect, title, font, color=(90, 130, 170)):
    """Border + title strip for a picture-in-picture view."""
    pygame.draw.rect(surf, color, rect.inflate(4, 4), 2)
    tag = font.render(title, True, (235, 240, 250))
    box = pygame.Rect(rect.x, rect.y, tag.get_width() + 14, tag.get_height() + 6)
    pygame.draw.rect(surf, (10, 16, 28), box)
    surf.blit(tag, (box.x + 7, box.y + 3))


def draw_crosshair(surf, rect):
    cx, cy = rect.center
    for a, b in (((cx - 14, cy), (cx - 4, cy)), ((cx + 4, cy), (cx + 14, cy)), ((cx, cy - 14), (cx, cy - 4)), ((cx, cy + 4), (cx, cy + 14))):
        pygame.draw.line(surf, (255, 255, 255), a, b, 1)


VIEW_BUTTONS = (("-", "zoom_out"), ("+", "zoom_in"), ("<", "rot_left"), (">", "rot_right"), ("^", "tilt_up"), ("v", "tilt_down"),
                ("reset", "reset_view"))


def draw_view_buttons(surf, font, origin):
    """Row of small view-control buttons whose top-left is `origin`. Returns [(rect, action)]."""
    out, x = [], origin[0]
    for label, action in VIEW_BUTTONS:
        r = pygame.Rect(x, origin[1], 28 if len(label) == 1 else 56, 26)
        pygame.draw.rect(surf, (30, 50, 78), r, border_radius=5)
        pygame.draw.rect(surf, (90, 130, 170), r, 1, border_radius=5)
        img = font.render(label, True, (215, 225, 240))
        surf.blit(img, img.get_rect(center=r.center))
        out.append((r, action))
        x = r.right + 4
    return out
