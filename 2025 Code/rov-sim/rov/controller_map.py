"""Which joystick axes get renumbered before the team's script sees them.

The script expects the layout it was written for (almost certainly this same Logitech on Windows, where it opens
COM6):  left stick = axes 0, 1   right stick = axes 2, 3   triggers = axes 4, 5 (both rest at -1).

Logitech Dual Action on macOS (measured with the mapper script, 2026-12-01):
    left stick  = axes 0, 1       (same as the script expects)
    right stick = axes 3, 4       (script expects 2, 3)
    triggers    = axes 2, 5       (script expects 4, 5)
Which physical trigger the script treats as "open" (axis 4) and which as "close" (axis 5) was a guess. The first
guess had the claw reversed, so on 2026-12-04 the two trigger axes were swapped: 2 -> 5 and 5 -> 4.

Xbox-style pads (Xbox One / Series, and anything else that is not this Logitech) already number their axes the way
the script expects (left stick 0, 1, right stick 2, 3, triggers 4, 5), so they get NO remap. Remapping them would break
them. The choice is made per pad from its name; see axis_map_for(). This is untested on a real Xbox pad.
"""
LOGITECH_AXIS_MAP = {3: 2, 4: 3, 2: 5, 5: 4}


def axis_map_for(name, force_logitech=False, disabled=False):
    """The axis renumbering for the pad with this name: the Logitech table for a Logitech, nothing for anything else."""
    if disabled:
        return {}
    if force_logitech or "logitech" in (name or "").lower():
        return LOGITECH_AXIS_MAP
    return {}
