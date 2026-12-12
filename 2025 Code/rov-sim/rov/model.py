"""Robot geometry in the body frame (x right, y forward, z up), shared by physics and renderer.

Thrusters come from the saved Layout (which letter is on which slot, CW or CCW prop, which have swapped wires). Everything else is
plain data so the robot can be refined as we learn more about it.
"""
import numpy as np

from . import config as C
from .layout import SLOTS, Layout

W, L, H = C.W, C.L, C.H

# Thruster colour = propeller: CW blue, CCW orange (the same colours as thrusterlayout.pdf and the Lab)
CW_COLOR, CCW_COLOR = (90, 160, 255), (255, 150, 60)

THRUSTERS = {}      # letter -> dict; updated IN PLACE by apply_layout so importers keep a live reference


def apply_layout(layout):
    THRUSTERS.clear()
    for slot, info in SLOTS.items():
        # Above 1500, a CW prop pushes along the thruster's direction; a CCW prop (mirror-image blades) pushes the
        # other way. Swapped motor wires ("reversed") make the motor spin the other way, which flips it again.
        sign = (1.0 if layout.cw[slot] else -1.0) * (-1.0 if layout.reversed[slot] else 1.0)
        if info["kind"] == "vertical":
            direction = np.array([0.0, 0.0, (1.0 if C.VERTICAL_POSITIVE_IS_UP else -1.0) * sign])
            axis, radius, length = 2, 0.045, 0.08
        else:
            direction = np.array([0.0, (1.0 if C.HORIZ_POSITIVE_IS_FORWARD else -1.0) * sign, 0.0])
            axis, radius, length = 1, 0.045, 0.11
        color = CW_COLOR if layout.cw[slot] else CCW_COLOR
        THRUSTERS[layout.letters[slot]] = dict(
            slot=slot, label=info["label"], kind=info["kind"], pos=np.array(info["pos"]), dir=direction,
            axis=axis, color=color, radius=radius, length=length, reversed=layout.reversed[slot], cw=layout.cw[slot],
            flip=sign < 0)                                 # its strong (full-thrust) direction is below 1500


apply_layout(Layout())   # defaults until sim_main applies the saved layout

# Electronics tubes (Arduino / RPi), lying fore-aft
TUBES = [dict(pos=np.array([sx * C.TUBE_X, 0.0, C.TUBE_Z]), axis=1, radius=C.TUBE_R, length=C.TUBE_LEN,
              color=(200, 220, 255)) for sx in (-1, 1)]


def _frame_lines():
    lines = []
    for x in (-W / 2, W / 2):
        for y in (-L / 2, L / 2):
            lines.append(((x, y, -H / 2), (x, y, H / 2)))
    for z in (-H / 2, H / 2):
        for x in (-W / 2, W / 2):
            lines.append(((x, -L / 2, z), (x, L / 2, z)))
        for y in (-L / 2, L / 2):
            lines.append(((-W / 2, y, z), (W / 2, y, z)))
    for y in (-L / 4, L / 4):
        lines.append(((-W / 2, y, -H / 2), (W / 2, y, -H / 2)))
    return lines


FRAME_LINES = _frame_lines()

CLAW_BODY = dict(pos=np.array([0.0, L / 2 + 0.04, 0.0]), size=(0.12, 0.08, 0.09), color=(255, 209, 102))


def claw_jaws(openness):
    """Two polylines (-x side, +x side) for the claw fingers; openness 0 closed .. 1 open.

    Each finger is a flared entry (base->elbow) leading into a straight pad (elbow->tip) parallel to the other one.
    Closed, the pads' centre lines are 2.4 cm apart (inner faces ~8 mm), so a ~1 inch (3.2 cm) pipe lying anywhere
    along the 10 cm pads stops them at about 17% open and is pinched.
    """
    o = float(openness)
    jaws = []
    for s in (-1, 1):
        base = (s * (0.045 + 0.040 * o), L / 2 + 0.07, 0.0)
        elbow = (s * (0.012 + 0.070 * o), L / 2 + 0.12, 0.0)
        tip = (s * (0.012 + 0.070 * o), L / 2 + 0.22, 0.0)
        jaws.append([np.array(base), np.array(elbow), np.array(tip)])
    return jaws


# Solid boxes (centre, half-extents) that objects cannot pass through. Jaws and the grip zone are left clear.
COLLISION_BOXES = [
    (np.array([0.0, 0.0, 0.0]), np.array([W / 2, L / 2, H / 2])),
    (np.array([0.0, 0.0, C.TUBE_Z]), np.array([C.TUBE_X + C.TUBE_R, C.TUBE_LEN / 2, C.TUBE_R])),
    (CLAW_BODY["pos"], np.array(CLAW_BODY["size"]) / 2),
]
for _info in SLOTS.values():
    _half = (0.045, 0.045, 0.04) if _info["kind"] == "vertical" else (0.045, 0.055, 0.045)
    COLLISION_BOXES.append((np.array(_info["pos"]), np.array(_half)))
