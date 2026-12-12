"""Does the script's idea of each propeller match the simulated robot?

The rewrite (send_if_changed) has flags cw_a .. cw_f: False makes it mirror that thruster's pulse around 1500. The
simulator knows what is really fitted (Settings: CW/CCW prop, and whether the motor wires are swapped). The two are
kept apart on purpose -- the sim is the hardware, the flags are what the code believes -- and this module only
compares them, so a wrong flag shows up as a warning instead of being quietly corrected.

A thruster needs mirroring when its full-thrust direction is below 1500: a CCW prop, or a CW prop whose motor wires
are swapped (both: no mirroring). So the right flag is `not flip`, which for normal wiring is simply "CW prop".
"""


def mismatches(namespace, thrusters):
    """Warning lines for every cw_<letter> flag in the script's globals that disagrees with the simulated thruster.
    Scripts without the flags (like the original) get none."""
    out = []
    for letter in sorted(thrusters):
        name = f"cw_{letter}"
        value = (namespace or {}).get(name)
        if not isinstance(value, bool):
            continue
        t = thrusters[letter]
        needed = not t.get("flip", False)
        if value != needed:
            prop = "CW" if t.get("cw", True) else "CCW"
            wires = ", wires swapped" if t.get("reversed") else ""
            out.append(f"{name} = {value}, but {letter} has a {prop} prop{wires}: needs {needed}")
    return out
