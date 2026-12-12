"""Rigid-body physics for the ROV: thrusters + drag + righting moment, neutral buoyancy.

State: position p (world), rotation R (body->world), body-frame linear velocity v and angular velocity w.
"""
import math

import numpy as np

from . import config as C
from .model import COLLISION_BOXES, THRUSTERS, claw_jaws

_I = C.ADDED_MASS_FACTOR * C.MASS / 12.0
INERTIA = np.array([_I * (C.L ** 2 + C.H ** 2),    # about x (pitch)
                    _I * (C.W ** 2 + C.H ** 2),    # about y (roll)
                    _I * (C.W ** 2 + C.L ** 2)])   # about z (yaw)
M_EFF = C.MASS * C.ADDED_MASS_FACTOR


def _hull_points():
    """Body-frame points that outline the whole robot: every corner of its solid boxes plus the claw fingertips."""
    pts = []
    for center, half in COLLISION_BOXES:
        for sx in (-1, 1):
            for sy in (-1, 1):
                for sz in (-1, 1):
                    pts.append(center + half * np.array([sx, sy, sz]))
    for jaw in claw_jaws(1.0):                      # fully open fingers reach furthest out to the sides
        for v in jaw:
            for sz in (-1, 1):
                pts.append(v + np.array([0.0, 0.0, sz * C.JAW_H]))
    return np.array(pts)


HULL = _hull_points()


def pulse_to_thrust(pulse):
    """ESC pulse width (us) -> signed thrust (N). Deadband, saturation, weaker reverse."""
    d = max(-C.PULSE_MAX_DELTA, min(C.PULSE_MAX_DELTA, pulse - C.PULSE_STOP))
    if abs(d) <= C.PULSE_DEADBAND:
        return 0.0
    frac = (abs(d) - C.PULSE_DEADBAND) / (C.PULSE_MAX_DELTA - C.PULSE_DEADBAND)
    return math.copysign(frac * C.F_MAX * (1.0 if d > 0 else C.REVERSE_RATIO), d)


def _rodrigues(w_dt):
    angle = np.linalg.norm(w_dt)
    if angle < 1e-9:
        return np.eye(3)
    k = w_dt / angle
    K = np.array([[0, -k[2], k[1]], [k[2], 0, -k[0]], [-k[1], k[0], 0]])
    return np.eye(3) + math.sin(angle) * K + (1 - math.cos(angle)) * (K @ K)


class Rov:
    def __init__(self):
        self.reset()

    def reset(self):
        self.p = np.array([0.0, 0.0, -C.START_DEPTH])
        self.R = np.eye(3)
        self.v = np.zeros(3)
        self.w = np.zeros(3)
        self.thrust = {k: 0.0 for k in THRUSTERS}

    # -- readouts ------------------------------------------------------------
    @property
    def depth(self):
        return -self.p[2]

    @property
    def heading(self):
        f = self.R @ np.array([0.0, 1.0, 0.0])
        return math.degrees(math.atan2(f[0], f[1])) % 360.0

    @property
    def pitch(self):
        """Degrees, nose up positive."""
        return math.degrees(math.asin(max(-1, min(1, (self.R @ np.array([0.0, 1.0, 0.0]))[2]))))

    @property
    def roll(self):
        """Degrees, right side down positive."""
        return math.degrees(math.asin(max(-1, min(1, -(self.R @ np.array([1.0, 0.0, 0.0]))[2]))))

    # -- dynamics ----------------------------------------------------------
    def step(self, dt, pulses, external=None):
        """external = (force_body, torque_body) from e.g. a held object's weight."""
        # thruster lag
        alpha = 1.0 - math.exp(-dt / C.THRUSTER_LAG) if C.THRUSTER_LAG > 0 else 1.0
        F = np.zeros(3)
        tau = np.zeros(3)
        for name, t in THRUSTERS.items():
            pulse = pulses.get(name, C.PULSE_STOP)
            if t.get("flip"):
                # CCW prop (or swapped wires): its strong direction is below 1500, so mirror the pulse for the
                # strength. dir is already flipped, so this pushes the same way as before, just at the right strength.
                target = -pulse_to_thrust(2 * C.PULSE_STOP - pulse)
            else:
                target = pulse_to_thrust(pulse)
            self.thrust[name] += (target - self.thrust[name]) * alpha
            f = t["dir"] * self.thrust[name]
            F += f
            tau += np.cross(t["pos"], f)

        if external is not None:
            F += external[0]
            tau += external[1]

        # drag (body frame)
        F -= np.array(C.DRAG_LIN) * self.v + np.array(C.DRAG_QUAD) * np.abs(self.v) * self.v
        # net buoyancy (world up) expressed in the body frame
        F += self.R.T @ np.array([0.0, 0.0, C.NET_BUOYANCY])

        # righting moment: pulls the body z axis back toward world up
        up_body = self.R.T @ np.array([0.0, 0.0, 1.0])
        tau += C.RIGHTING * np.cross(np.array([0.0, 0.0, 1.0]), up_body)
        tau -= np.array(C.ANG_DRAG_LIN) * self.w + np.array(C.ANG_DRAG_QUAD) * np.abs(self.w) * self.w
        tau -= np.cross(self.w, INERTIA * self.w)

        self.v += (F / M_EFF - np.cross(self.w, self.v)) * dt
        self.w += (tau / INERTIA) * dt
        self.R = self.R @ _rodrigues(self.w * dt)
        u, _, vt = np.linalg.svd(self.R)         # keep R a proper rotation
        self.R = u @ vt
        self.p = self.p + (self.R @ self.v) * dt
        self._collide()

    def hull_world(self):
        return self.p + HULL @ self.R.T

    def _collide(self):
        """Keep the WHOLE robot inside the pool, not just its centre: a tilted robot must not sink corners into the floor.

        Floor and walls act on the lowest / outermost point of the hull. The surface limit still acts on the centre
        (the robot is kept submerged: the real one is not meant to broach).
        """
        vw = self.R @ self.v
        pts = self.hull_world()
        bounds = ((-C.POOL_X / 2, C.POOL_X / 2), (-C.POOL_Y / 2, C.POOL_Y / 2), (-C.POOL_DEPTH, None))
        for i, (lo, hi) in enumerate(bounds):
            if lo is not None and pts[:, i].min() < lo:
                self.p[i] += lo - pts[:, i].min()
                vw[i] = max(0.0, vw[i])
            if hi is not None and pts[:, i].max() > hi:
                self.p[i] -= pts[:, i].max() - hi
                vw[i] = min(0.0, vw[i])
        if self.p[2] > -0.15:
            self.p[2], vw[2] = -0.15, min(0.0, vw[2])
        self.v = self.R.T @ vw
