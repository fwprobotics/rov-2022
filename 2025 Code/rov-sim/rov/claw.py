"""Claw contact physics: the jaws are solid finger plates, and a pipe is held only if it is squeezed between BOTH.

Everything here works in the robot's body frame. Each finger is a capsule (a thick line) in the horizontal plane,
extruded 6 cm tall. A pipe is a set of sample points with radius PIPE_R, so a point touches a finger when its
horizontal distance to the finger's centre line is below PIPE_R + JAW_R and it is within the finger's height.

For a point near a finger, v = (point - nearest finger point) says which side of the finger the pipe is on:
  * pipe on the INNER side of both fingers (v pointing toward the midline for each)  -> pinched, can be held
  * pipe on both sides of one finger, i.e. the finger is "skewered" on a pipe lying along the closing direction
    -> not a grip; the finger cannot close on it and the pipe just gets shoved
"""
import numpy as np

from . import config as C
from . import model as M

REACH = C.PIPE_R + C.JAW_R


def _nearest_on_polyline(P, poly):
    """For points P (N,2) and a polyline of 2D vertices: (distance, vector point-from-nearest) to the closest part."""
    best_d = np.full(len(P), np.inf)
    best_v = np.zeros_like(P)
    for a, b in zip(poly, poly[1:]):
        ab = b - a
        t = np.clip(((P - a) @ ab) / float(ab @ ab), 0.0, 1.0)
        v = P - (a + t[:, None] * ab)
        d = np.linalg.norm(v, axis=1)
        closer = d < best_d
        best_d = np.where(closer, d, best_d)
        best_v = np.where(closer[:, None], v, best_v)
    return best_d, best_v


def finger_contacts(q, openness, margin=0.0):
    """q: points (N,3) in the body frame. Returns, per finger (-x then +x): (touching mask, v (N,2), distance (N,))."""
    out = []
    in_height = np.abs(q[:, 2]) < C.JAW_H + C.PIPE_R
    for jaw in M.claw_jaws(openness):
        poly = [p[:2] for p in jaw]
        d, v = _nearest_on_polyline(q[:, :2], poly)
        out.append(((d < REACH + margin) & in_height, v, d))
    return out


def pinched(q, openness):
    """True if the pipe points q are squeezed between the two fingers (each from its inner side, none skewered)."""
    for (touch, v, d), side in zip(finger_contacts(q, openness, C.JAW_TOUCH), (-1.0, 1.0)):
        if not touch.any():
            return False
        vx, dist = v[touch, 0] * side, d[touch] + 1e-9
        inner = vx < -0.5 * dist                  # finger pushes the pipe toward the midline
        outer = vx > 0.5 * dist                   # pipe is on the finger's far side: it is skewered
        if not inner.any() or outer.any():
            return False
    return True


def penetration(q, openness):
    """Largest overlap (m) of any pipe point with either finger; 0 if none."""
    worst = 0.0
    for touch, v, d in finger_contacts(q, openness):
        if touch.any():
            worst = max(worst, float(np.max(REACH - d[touch])))
    return worst


# the six body-frame axis directions, tried when shoving a pipe clear of the fingers
_DIRS = [np.array(v, dtype=float) for v in ((0, 1, 0), (0, -1, 0), (1, 0, 0), (-1, 0, 0), (0, 0, 1), (0, 0, -1))]


def shove_clear(q, openness, max_shift=0.12, step=0.006):
    """Smallest body-frame shift (3,) that gets every pipe point out of the fingers (zero if already clear).

    Tries straight out along each axis and along the push-away direction of the deepest contact, and takes the
    shortest one that clears. Returns None if nothing clears within max_shift (caller then does nothing).
    """
    if penetration(q, openness) <= 1e-6:
        return np.zeros(3)
    dirs = list(_DIRS)
    for touch, v, d in finger_contacts(q, openness):
        if touch.any():
            i = int(np.argmax(np.where(touch, REACH - d, -1.0)))
            if d[i] > 1e-4:
                dirs.append(np.array([v[i, 0], v[i, 1], 0.0]) / d[i])
    best = None
    for direction in dirs:
        s = step
        while s <= max_shift:
            if penetration(q + direction * s, openness) <= 1e-6:
                if best is None or s < best[0]:
                    best = (s, direction)
                break
            s += step
    return None if best is None else best[1] * best[0]
