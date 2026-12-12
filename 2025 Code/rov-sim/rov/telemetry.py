"""What the simulator tells the Lab app: a small JSON snapshot sent over UDP to localhost, about 20 times a second.

UDP on purpose: sending never blocks and never fails if the Lab is not running, so the simulator (whose script loop
is timing-sensitive) cannot be slowed or broken by it. The Lab only ever reads; it cannot change the simulator.
"""
import json
import socket

PORT = 47800
SEND_EVERY = 0.05


def snapshot(now, ard, rov, thrusters, axes, buttons, cmd_from=0, script=None, lines=None):
    """Plain-data picture of the whole chain. Returns (snapshot, new_cmd_index): `cmds` holds only the serial
    commands that arrived since index `cmd_from` of ard.history, so the Lab sees each one exactly once."""
    hist = ard.history
    snap = {
        "t": now - ard.boot,                                       # seconds since the Arduino booted
        "armed": ard.armed(now),
        "arm_left": max(0.0, ard.arm_delay - (now - ard.boot)),
        "axes": {str(a): float(v) for a, v in axes.items()},       # script axis numbers, after the macOS remap
        "buttons": {str(b): now - t for b, t in buttons.items()},  # seconds since each button was last pressed
        "cmds": [[t, text] for t, text in hist[cmd_from:]],
        "pulses": dict(ard.pulses),
        "laser": bool(ard.laser_on),
        "servo": float(ard.servo_angle),
        "thrust": {k: float(v) for k, v in rov.thrust.items()},
        "thrusters": {k: {"kind": v["kind"], "pos": [float(x) for x in v["pos"]], "dir": [float(x) for x in v["dir"]],
                          "cw": bool(v.get("cw", True))}
                      for k, v in thrusters.items()},
        "pitch": float(rov.pitch),
        "roll": float(rov.roll),
        "yaw_rate": float(rov.w[2]),
        # the script being run: {"path", "error": {"text", "line"} | None, "run": how many times started}
        "script": script or {"path": None, "error": None, "run": 0},
        "lines": {str(ln): age for ln, age in (lines or {}).items()},   # script lines that ran recently -> seconds ago
    }
    return snap, len(hist)


def decode(data):
    snap = json.loads(data.decode())
    snap["axes"] = {int(a): v for a, v in snap["axes"].items()}
    snap["buttons"] = {int(b): v for b, v in snap["buttons"].items()}
    snap["lines"] = {int(ln): age for ln, age in snap.get("lines", {}).items()}
    return snap


class Publisher:
    def __init__(self, port=PORT, enabled=True):
        self.addr = ("127.0.0.1", port)
        self.enabled = enabled
        self.sock = socket.socket(socket.AF_INET, socket.SOCK_DGRAM) if enabled else None
        self.last = 0.0
        self.cmd_index = 0

    def due(self, now):
        return self.enabled and now - self.last >= SEND_EVERY

    def send(self, now, ard, rov, thrusters, axes, buttons, script=None, lines=None):
        self.last = now
        snap, self.cmd_index = snapshot(now, ard, rov, thrusters, axes, buttons, self.cmd_index, script, lines)
        try:
            self.sock.sendto(json.dumps(snap).encode(), self.addr)
        except OSError:
            pass                                                   # nobody listening, or the buffer is full: never matters
