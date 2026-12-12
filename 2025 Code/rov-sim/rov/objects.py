"""PVC tubing structures in the pool: they sink, get pushed by the robot, can be grabbed and brought up.

Each object is a set of pipe segments in its own local frame, plus a pose (position + rotation) in the world.
States: "free" (sinking / resting), "held" (rigidly attached to the claw), "respawn" (retrieved; waiting to reappear),
"gone" (retrieved in a game, where nothing comes back).
"""
import math

import numpy as np

from . import claw
from . import config as C
from . import model as M

R_PIPE = C.PIPE_R


def _yaw(a):
    c, s = math.cos(a), math.sin(a)
    return np.array([[c, -s, 0.0], [s, c, 0.0], [0.0, 0.0, 1.0]])


def _seg(a, b):
    return np.array(a, dtype=float), np.array(b, dtype=float)


def _shapes():
    """Upright PVC structures: each has bars well off the floor for the claw. Local z = 0 is the floor-level base."""
    def feet(x, half=0.12):                       # a base pipe along y so the structure stands on its own
        return _seg((x, -half, 0), (x, half, 0))
    h = 0.26
    cube = []
    for x in (-h / 2, h / 2):
        for y in (-h / 2, h / 2):
            cube.append(_seg((x, y, 0), (x, y, h)))
    for z in (0, h):
        for x in (-h / 2, h / 2):
            cube.append(_seg((x, -h / 2, z), (x, h / 2, z)))
        for y in (-h / 2, h / 2):
            cube.append(_seg((-h / 2, y, z), (h / 2, y, z)))
    return {
        "goalpost": [_seg((-0.15, 0, 0), (-0.15, 0, 0.35)), _seg((0.15, 0, 0), (0.15, 0, 0.35)),
                     _seg((-0.15, 0, 0.35), (0.15, 0, 0.35)), feet(-0.15), feet(0.15)],
        "standing T": [_seg((-0.14, 0, 0), (0.14, 0, 0)), _seg((0, -0.14, 0), (0, 0.14, 0)),
                       _seg((0, 0, 0), (0, 0, 0.40)), _seg((-0.12, 0, 0.40), (0.12, 0, 0.40))],
        "L bracket": [_seg((-0.12, 0, 0), (0.12, 0, 0)), _seg((0, 0, 0), (0, 0, 0.35)),
                      _seg((0, 0, 0.35), (0, 0.25, 0.35))],
        "cube frame": cube,
        "ladder": [_seg((-0.07, 0, 0), (-0.07, 0, 0.42)), _seg((0.07, 0, 0), (0.07, 0, 0.42)),
                   feet(-0.07, 0.10), feet(0.07, 0.10)]
        + [_seg((-0.07, 0, z), (0.07, 0, z)) for z in (0.12, 0.24, 0.36)],
        "pipe on stand": [_seg((-0.15, 0, 0), (-0.15, 0, 0.25)), _seg((0.15, 0, 0), (0.15, 0, 0.25)),
                          feet(-0.15, 0.08), feet(0.15, 0.08), _seg((-0.22, 0, 0.25), (0.22, 0, 0.25))],
    }


START = {   # name -> (x, y, yaw radians) on the pool floor
    "goalpost": (-0.9, 1.4, 0.5),
    "standing T": (0.8, 0.9, 1.2),
    "L bracket": (0.0, 2.0, 0.0),
    "cube frame": (-0.6, -1.0, 0.3),
    "ladder": (0.9, -1.4, 2.0),
    "pipe on stand": (-1.0, -0.2, 0.0),
}


class PipeObject:
    def __init__(self, name, pipes, x, y, yaw):
        self.name, self.pipes = name, pipes
        self.home = (x, y, yaw)
        self.respawn_at = 0.0
        self.reset()

    def reset(self):
        x, y, yaw = self.home
        self.R = _yaw(yaw)
        self.p = np.array([x, y, 0.0])
        self.state = "free"
        self.off_p = np.zeros(3)
        self.off_R = np.eye(3)
        self.rest_on_floor()

    def _min_local_z(self):
        return min(float((self.R @ q)[2]) for a, b in self.pipes for q in (a, b))

    def rest_on_floor(self):
        self.p[2] = -C.POOL_DEPTH + R_PIPE - self._min_local_z()

    def sample_points(self, step=0.03):
        pts = []
        for a, b in self.pipes:
            n = max(2, int(np.linalg.norm(b - a) / step) + 1)
            for t in np.linspace(0.0, 1.0, n):
                pts.append(self.p + self.R @ (a + (b - a) * t))
        return np.array(pts)

    def endpoints_world(self):
        return [(self.p + self.R @ a, self.p + self.R @ b) for a, b in self.pipes]


class World:
    def __init__(self, names=None, respawn=True):
        """names: which structures to put in the pool (default all). respawn=False: a retrieved one is gone for good."""
        self.respawn = respawn
        self.objects = [PipeObject(n, p, *START[n]) for n, p in _shapes().items() if names is None or n in names]
        self.held = None
        self.retrieved = 0
        self.t = 0.0
        self.jaw_open = 0.5          # where the fingers physically are (0 closed..1 open); may differ from the servo
        self.grip_open = 0.0         # jaw opening at the moment the held object was gripped

    def reset(self):
        for o in self.objects:
            o.reset()
        self.held = None
        self.retrieved = 0
        self.jaw_open = 0.5

    # -- helpers ---------------------------------------------------------------
    @staticmethod
    def _settle_upright(o, dt):
        """A released structure tips back onto its feet (keeps its heading, loses any tilt)."""
        target = _yaw(math.atan2(o.R[1, 0], o.R[0, 0]))
        k = min(1.0, dt * 3.0)
        u, _, vt = np.linalg.svd((1 - k) * o.R + k * target)
        o.R = u @ vt

    @staticmethod
    def _body_points(o, rov, step=0.015):
        return (o.sample_points(step) - rov.p) @ rov.R         # world -> body for every sample point

    def _pinched_object(self, rov, openness):
        for o in self.objects:
            if o.state == "free" and float(np.linalg.norm(o.p - rov.p)) < 1.5 and claw.pinched(self._body_points(o, rov), openness):
                return o
        return None

    def _grab(self, o, rov):
        o.state, self.held = "held", o
        o.off_p = rov.R.T @ (o.p - rov.p)
        o.off_R = rov.R.T @ o.R
        self.grip_open = self.jaw_open

    def _step_claw(self, dt, rov, ard):
        """Move the fingers toward what the servo wants. They stop where a pipe is squeezed between them (a grip)."""
        want = ard.claw_open
        if self.held is not None:
            if want > self.grip_open + C.JAW_RELEASE_MARGIN:           # opened clearly wider than the pipe: let go
                self.held.state, self.held = "free", None
                self.jaw_open = want
            else:
                self.jaw_open = max(want, self.grip_open)             # cannot close further than the pipe allows
            return
        if want >= self.jaw_open:
            self.jaw_open = want
        else:
            o = self.jaw_open
            floor = max(want, o - dt * C.SERVO_SPEED_DEG_S / 180.0)    # fingers travel at the servo's speed, not instantly
            while o > floor + 1e-9:
                o = max(floor, o - 0.02)                               # small steps so a pipe cannot be skipped over
                self.jaw_open = o
                hit = self._pinched_object(rov, o)
                if hit is not None:
                    self._grab(hit, rov)
                    return
        if want <= self.jaw_open + 0.005:                              # closed on something that drifted in
            hit = self._pinched_object(rov, self.jaw_open)
            if hit is not None:
                self._grab(hit, rov)

    def _push_out_of_jaws(self, o, rov):
        """Fingers are solid: shove a free pipe structure clear of them by the shortest move."""
        q = self._body_points(o, rov, 0.02)
        near = (q[:, 1] > C.L / 2) & (q[:, 1] < C.L / 2 + 0.35) & (np.abs(q[:, 0]) < 0.2)
        if not near.any():
            return
        shift = claw.shove_clear(q, self.jaw_open)
        if shift is not None and shift.any():
            o.p = o.p + rov.R @ np.clip(shift, -0.04, 0.04)

    @staticmethod
    def _overlaps(pts):
        return any(bool(np.any(np.all(np.abs(pts - c) < h + R_PIPE, axis=1))) for c, h in M.COLLISION_BOXES)

    def _push_out_of_robot(self, o, rov):
        """Shift the object by the smallest single move that clears the WHOLE object of EVERY robot box.

        Candidates come from each overlapped box (out through any of its 6 faces); the first one, smallest first,
        that leaves no point inside any box wins. One move for the whole object (a structure straddling the frame
        has parts that would each push opposite ways and cancel), and checked against all boxes (escaping the frame
        must not shove it into the tubes).
        """
        pts = (o.sample_points() - rov.p) @ rov.R
        if not self._overlaps(pts):
            return
        cands = []
        for center, half in M.COLLISION_BOXES:
            reach = half + R_PIPE
            rel = pts - center
            inside = np.all(np.abs(rel) < reach, axis=1)
            if not inside.any():
                continue
            rel = rel[inside]
            for i in range(3):
                for sign in (1.0, -1.0):
                    v = np.zeros(3)
                    v[i] = sign * (float(np.max(reach[i] - sign * rel[:, i])) + 1e-3)
                    cands.append(v)
        cands.sort(key=np.linalg.norm)
        best = next((v for v in cands if not self._overlaps(pts + v)), cands[0])
        o.p = o.p + rov.R @ np.clip(best, -0.04, 0.04)

    # -- per-frame update ------------------------------------------------------------
    def step(self, dt, rov, ard):
        self.t += dt
        self._step_claw(dt, rov, ard)

        for o in self.objects:
            if o.state == "held":
                o.p = rov.p + rov.R @ o.off_p
                o.R = rov.R @ o.off_R
            elif o.state == "free":
                self._settle_upright(o, dt)
                o.p[2] -= C.OBJECT_SINK_SPEED * dt
                self._push_out_of_robot(o, rov)
                self._push_out_of_jaws(o, rov)
                o.p[0] = float(np.clip(o.p[0], -C.POOL_X / 2 + 0.2, C.POOL_X / 2 - 0.2))
                o.p[1] = float(np.clip(o.p[1], -C.POOL_Y / 2 + 0.2, C.POOL_Y / 2 - 0.2))
                floor_z = -C.POOL_DEPTH + R_PIPE - o._min_local_z()
                o.p[2] = max(o.p[2], floor_z)
            elif o.state == "respawn" and self.t >= o.respawn_at:
                o.reset()

        h = self.held
        if h is not None and float(h.sample_points()[:, 2].max()) > C.RETRIEVE_Z:   # brought to the surface
            self.retrieved += 1
            h.state, h.respawn_at, self.held = ("respawn" if self.respawn else "gone"), self.t + C.RESPAWN_S, None

    def external_load(self, rov):
        """(force, torque) in the robot's body frame from the held object's weight, or None if nothing is held."""
        if self.held is None:
            return None
        f_body = rov.R.T @ np.array([0.0, 0.0, -C.OBJECT_WEIGHT_N])
        return f_body, np.cross(self.held.off_p, f_body)
