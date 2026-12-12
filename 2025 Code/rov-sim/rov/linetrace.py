"""Which lines of the team's script ran, and when: the Lab uses this to light up the code as it executes.

Uses Python 3.12's sys.monitoring, which is built for this: a line event costs about a microsecond, and every
location outside the script is switched off after its first hit, so the simulator's own code and pygame pay once
and then nothing. Without 3.12 the highlighting is simply off (available() is False); nothing else changes.
"""
import sys
import time

TOOL_ID = 3                      # sys.monitoring tool ids 0-5 are free for tools; 0, 1, 2 and 5 are taken by convention
_active = None                   # the LineTrace currently listening
_registered = False


def available():
    return hasattr(sys, "monitoring")


def _on_line(code, line):
    t = _active
    if t is None or code.co_filename != t.path:
        return sys.monitoring.DISABLE                                  # not the script: never ask about this line again
    t.hits[line] = time.time()


class LineTrace:
    def __init__(self):
        self.path = None
        self.hits = {}                                                 # line number -> time it last ran

    @property
    def enabled(self):
        return self.path is not None and available()

    def start(self, path):
        """Watch code compiled with this exact filename. Safe to call again after the script is reloaded."""
        global _active, _registered
        self.path, self.hits = path, {}
        if not available():
            return
        mon = sys.monitoring
        if not _registered:
            mon.use_tool_id(TOOL_ID, "rov-lab")
            mon.register_callback(TOOL_ID, mon.events.LINE, _on_line)
            _registered = True
        mon.set_events(TOOL_ID, mon.events.LINE)
        mon.restart_events()                                           # lines disabled earlier may belong to the new code
        _active = self

    def recent(self, now, window=3.0):
        """{line: seconds since it last ran} for lines that ran within `window` seconds."""
        out = {ln: now - t for ln, t in self.hits.items() if now - t <= window}
        for ln in [ln for ln, t in self.hits.items() if now - t > 30.0]:
            del self.hits[ln]                                          # keep the table small
        return out
