"""Which letter (a-f) is on which physical thruster slot, and which thrusters are reversed. Saved as JSON.

A "slot" is one of the six places on the robot where a thruster is mounted. Slot positions and orientation
(vertical / horizontal) are fixed; what you can change is the LETTER the Arduino uses for it and whether its
direction is reversed.
"""
import json
import os

from . import config as C

Z_VERT = C.H / 2 + 0.07
SLOTS = {
    "LF": dict(label="left front", kind="vertical", pos=(-(C.W / 2 + 0.05), C.L / 4, Z_VERT)),
    "LR": dict(label="left rear", kind="vertical", pos=(-(C.W / 2 + 0.05), -C.L / 4, Z_VERT)),
    "RF": dict(label="right front", kind="vertical", pos=((C.W / 2 + 0.05), C.L / 4, Z_VERT)),
    "RR": dict(label="right rear", kind="vertical", pos=((C.W / 2 + 0.05), -C.L / 4, Z_VERT)),
    "UL": dict(label="under left", kind="horizontal", pos=(-C.HORIZ_X, 0.0, C.HORIZ_Z)),
    "UR": dict(label="under right", kind="horizontal", pos=(C.HORIZ_X, 0.0, C.HORIZ_Z)),
}
LETTERS = "abcdef"
DEFAULT_LETTERS = {"LF": "a", "LR": "e", "RF": "b", "RR": "f", "UL": "d", "UR": "c"}   # confirmed on the robot
# Propeller on each thruster: True = CW, False = CCW (confirmed on the robot). The blades of a CCW prop are a mirror
# image of a CW prop's, so spinning the same way it pushes water the other way.
DEFAULT_CW = {"LF": True, "LR": False, "RF": False, "RR": True, "UL": True, "UR": False}

DEFAULT_PATH = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "layout.json")


class Layout:
    def __init__(self, path=None):
        self.path = path
        self.letters = dict(DEFAULT_LETTERS)
        self.reversed = {s: False for s in SLOTS}       # motor wires swapped: the motor spins the other way
        self.cw = dict(DEFAULT_CW)
        if path:
            self.load()

    # -- editing -----------------------------------------------------------
    def slot_of(self, letter):
        return next(s for s, l in self.letters.items() if l == letter)

    def assign(self, slot, letter):
        """Give `slot` this letter. The slot that had it gets the old letter (letters stay unique)."""
        if letter not in LETTERS or slot not in SLOTS:
            return
        other = self.slot_of(letter)
        if other != slot:
            self.letters[other] = self.letters[slot]
            self.letters[slot] = letter
        self.save()

    def toggle_reverse(self, slot):
        self.reversed[slot] = not self.reversed[slot]
        self.save()

    def toggle_cw(self, slot):
        self.cw[slot] = not self.cw[slot]
        self.save()

    def reset(self):
        self.letters = dict(DEFAULT_LETTERS)
        self.reversed = {s: False for s in SLOTS}
        self.cw = dict(DEFAULT_CW)
        self.save()

    # -- persistence -------------------------------------------------------------
    def save(self):
        if self.path:
            with open(self.path, "w") as fh:
                json.dump({"letters": self.letters, "reversed": self.reversed, "cw": self.cw}, fh, indent=1)

    def load(self):
        try:
            with open(self.path) as fh:
                data = json.load(fh)
            letters = {s: data["letters"][s] for s in SLOTS}
            if sorted(letters.values()) == sorted(LETTERS):      # ignore a corrupt/duplicate file
                self.letters = letters
            self.reversed = {s: bool(data.get("reversed", {}).get(s, False)) for s in SLOTS}
            self.cw = {s: bool(data.get("cw", {}).get(s, DEFAULT_CW[s])) for s in SLOTS}   # older files: the defaults
        except (OSError, ValueError, KeyError):
            pass
