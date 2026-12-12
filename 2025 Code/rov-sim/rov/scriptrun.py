"""Runs the team's script, and runs it again when the file is saved.

The script is `while True:` at module level and calls pygame.event.get() on every pass. The simulator hooks that
call, so it can ask the runner whether the file changed (poll). If it did, ReloadScript is raised out of
the hooked call, unwinds the script's loop, and run() starts the new version. A script that does not compile, or
crashes, is reported (the Lab shows it) and the runner waits for the next save instead of taking the simulator down.
"""
import os
import time
import traceback


class ReloadScript(BaseException):
    """BaseException so the script's own `except Exception` blocks cannot swallow it."""


def describe(exc, path):
    line = getattr(exc, "lineno", None) if isinstance(exc, SyntaxError) else None
    if line is None:
        for fr in reversed(traceback.extract_tb(exc.__traceback__)):
            if fr.filename == path:
                line = fr.lineno
                break
    text = (exc.msg if isinstance(exc, SyntaxError) else f"{type(exc).__name__}: {exc}")
    return {"text": text, "line": line}


class ScriptRunner:
    def __init__(self, path, trace=None, poll_every=0.5, clock=time.time):
        self.path, self.trace, self.poll_every, self.clock = path, trace, poll_every, clock
        self.runs = 0                  # how many times the script has been started
        self.error = None              # {"text", "line"} or None
        self.running = False
        self.namespace = {}            # the running script's globals (live), e.g. for reading its cw_ flags
        self._sig = None
        self._next = 0.0

    def _signature(self):
        try:
            st = os.stat(self.path)
            return (st.st_mtime_ns, st.st_size)
        except OSError:
            return None

    def changed(self):
        return self._signature() != self._sig

    def poll(self):
        """Call from the hooked pygame.event.get(): raises ReloadScript if the file was saved while the script runs."""
        if self.running:
            now = self.clock()
            if now >= self._next:
                self._next = now + self.poll_every
                if self.changed():
                    raise ReloadScript()

    def _wait(self, idle):
        while not self.changed():
            idle()

    def run(self, idle, on_start=None):
        """Run the script forever, reloading on every save. `idle()` is called repeatedly while waiting for a save."""
        while True:
            self._sig = self._signature()
            try:
                with open(self.path) as fh:
                    code = compile(fh.read(), self.path, "exec")
            except (OSError, SyntaxError, ValueError) as exc:
                self.error = describe(exc, self.path)
                print(f"script error: {self.error['text']} (line {self.error['line']})", flush=True)
                self._wait(idle)
                continue
            self.error = None
            self.runs += 1
            if on_start:
                on_start(self.runs)
            if self.trace:
                self.trace.start(self.path)
            self._next = self.clock() + self.poll_every
            self.running = True
            try:
                self.namespace = {"__name__": "__main__", "__file__": self.path}
                exec(code, self.namespace)
            except ReloadScript:
                self.running = False
                print("script saved: reloading", flush=True)
                continue
            except Exception as exc:                                    # the script crashed: show it, wait for a fix
                self.running = False
                traceback.print_exc()
                self.error = describe(exc, self.path)
                self._wait(idle)
                continue
            self.running = False                                         # the script ended by itself
            self._wait(idle)
