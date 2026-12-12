import os
import sys
import tempfile
import time
import unittest

os.environ.setdefault("SDL_VIDEODRIVER", "dummy")
sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))

import pygame  # noqa: E402

from lab.code_panel import CodePanel, SourceFile, condition_lines, sketch_lines_for  # noqa: E402
from rov import linetrace, telemetry  # noqa: E402
from rov.scriptrun import ReloadScript, ScriptRunner  # noqa: E402


def write(path, text):
    with open(path, "w") as fh:
        fh.write(text)
    os.utime(path, None)


class Tmp(unittest.TestCase):
    def setUp(self):
        self.dir = tempfile.TemporaryDirectory()
        self.addCleanup(self.dir.cleanup)
        self.script = os.path.join(self.dir.name, "script.py")


class HelperTests(unittest.TestCase):
    def test_condition_lines_cover_multiline_tests_only(self):
        src = "x = 1\nif (x > 0\n    and x < 5):\n    y = 2\nelif x:\n    y = 3\n"
        self.assertEqual(condition_lines(src), {2, 3, 5})
        self.assertEqual(condition_lines("def broken(:"), set())

    def test_sketch_lines_ignore_commented_out_handlers(self):
        ino = ["if(ch=='a'){", "  x();", "}", "// if (ch=='e'){", "if (ch =='z'){ // ch=='e'"]
        self.assertEqual(sketch_lines_for("a", ino), [1])
        self.assertEqual(sketch_lines_for("e", ino), [])           # only in comments: the sketch does not handle e
        self.assertEqual(sketch_lines_for("z", ino), [5])


@unittest.skipUnless(linetrace.available(), "needs Python 3.12 sys.monitoring")
class LineTraceTests(Tmp):
    def test_records_only_the_script_lines_that_ran(self):
        write(self.script, "a = 1\nif a > 5:\n    b = 2\nelse:\n    b = 3\n")
        trace = linetrace.LineTrace()
        trace.start(self.script)
        with open(self.script) as fh:
            exec(compile(fh.read(), self.script, "exec"), {})
        self.assertEqual(set(trace.hits), {1, 2, 5})                # the branch not taken (line 3) never lit
        recent = trace.recent(time.time())
        self.assertEqual(set(recent), {1, 2, 5})
        self.assertTrue(all(0 <= age < 1 for age in recent.values()))
        self.assertEqual(trace.recent(time.time() + 10), {})        # old lines drop out of the window


class RunnerTests(Tmp):
    def test_reloads_when_the_file_is_saved(self):
        write(self.script, "import time\nwhile True:\n    pass\n")
        runner = ScriptRunner(self.script, poll_every=0)
        runner.running, runner._sig = True, runner._signature()
        runner.poll()                                               # unchanged: nothing happens
        write(self.script, "import time\nwhile True:\n    time.sleep(0)\n")
        os.utime(self.script, (time.time() + 5, time.time() + 5))
        with self.assertRaises(ReloadScript):
            runner.poll()

    def test_run_restarts_on_save_and_reports_errors_then_recovers(self):
        write(self.script, "import time\nwith open(%r, 'a') as f:\n    f.write('v1 ')\nwhile True:\n    time.sleep(0.001)\n" % (self.script + ".log"))
        starts, ticks = [], [0]
        runner = ScriptRunner(self.script, poll_every=0)

        def idle():
            ticks[0] += 1
            if ticks[0] == 1:                                       # while a syntax error is showing, save a good version
                write(self.script, "with open(%r, 'a') as f:\n    f.write('v3 ')\nraise SystemExit\n" % (self.script + ".log"))
                os.utime(self.script, (time.time() + 20, time.time() + 20))

        def on_start(n):
            starts.append(n)
            if n == 1:                                              # first version running: save one that does not compile
                write(self.script, "def broken(:\n")
                os.utime(self.script, (time.time() + 10, time.time() + 10))

        # patch the running script's pygame-free loop: poll from a thread-free hook by wrapping exec time.sleep
        import builtins
        real_sleep = time.sleep
        time.sleep = lambda s: (runner.poll(), real_sleep(0))[1]
        try:
            with self.assertRaises(SystemExit):
                runner.run(idle, on_start)
        finally:
            time.sleep = real_sleep
        self.assertEqual(starts, [1, 2])                            # v1, (v2 did not compile), v3
        self.assertIsNone(runner.error)
        with open(self.script + ".log") as fh:
            self.assertEqual(fh.read().split(), ["v1", "v3"])

    def test_a_crashing_script_is_reported_with_its_line_and_waits_for_a_fix(self):
        write(self.script, "x = 1\ny = undefined_name\n")
        runner = ScriptRunner(self.script, poll_every=0)
        seen = []

        def idle():
            seen.append(dict(runner.error))
            write(self.script, "raise SystemExit\n")
            os.utime(self.script, (time.time() + 30, time.time() + 30))

        with self.assertRaises(SystemExit):
            runner.run(idle)
        self.assertEqual(seen[0]["line"], 2)
        self.assertIn("NameError", seen[0]["text"])


class TelemetryScriptTests(unittest.TestCase):
    def test_snapshot_carries_script_info_and_lines(self):
        from rov import model
        from rov.arduino import ArduinoEmu
        from rov.physics import Rov
        snap, _ = telemetry.snapshot(1.0, ArduinoEmu(0.0, arm_delay=0), Rov(), model.THRUSTERS, {}, {},
                                     script={"path": "/x/s.py", "error": None, "run": 2}, lines={141: 0.05, 90: 1.2})
        import json
        out = telemetry.decode(json.dumps(snap).encode())
        self.assertEqual(out["lines"], {141: 0.05, 90: 1.2})
        self.assertEqual(out["script"]["run"], 2)


class CodePanelTests(Tmp):
    def test_split_panes_follow_highlight_and_reload(self):
        write(self.script, "a = 1\nif a:\n    b = 2\n" + "pass\n" * 80)
        write(os.path.join(self.dir.name, "robot.ino"), "if(ch=='a'){\n  motor();\n}\n// if (ch=='e'){\n")
        panel = CodePanel()
        snap = {"script": {"path": self.script, "error": None, "run": 1}, "lines": {2: 0.0, 3: 0.0},
                "cmds": [[1.0, "1400a"], [1.1, "1500e"]]}
        panel.feed(snap, 100.0)
        self.assertEqual([f.name for f in panel.files], ["script.py", "robot.ino"])
        self.assertEqual(set(panel.files[0].hot), {2, 3})
        self.assertEqual(set(panel.files[1].hot), {1, 2})         # the `a` handler and the line that does the work flashed; the commented-out e did not
        self.assertIn(2, panel.files[0].cond)
        pygame.font.init()
        f = pygame.font.SysFont("menlo,monaco,courier", 13)
        surf = pygame.Surface((600, 400))
        panel.draw(surf, surf.get_rect(), (f, f, f, f), 100.2)
        self.assertEqual([i for _, i in panel.panes], [0, 1])        # script on top, sketch below, both visible
        top, bottom = (r for r, _ in panel.panes)
        self.assertLess(top.y, bottom.y)
        panel.wheel(-2, bottom.center)                                # scrolling the sketch pane leaves the script following
        self.assertFalse(panel.files[1].follow)
        self.assertTrue(panel.files[0].follow)
        self.assertTrue(panel.click(panel.follow_rects[1].center))   # the follow button turns it back on
        self.assertTrue(panel.files[1].follow)
        panel.draw(surf, surf.get_rect(), (f, f, f, f), 100.3)
        write(self.script, "a = 2\n")                                # saved elsewhere: the panel picks it up
        os.utime(self.script, (time.time() + 50, time.time() + 50))
        self.assertTrue(panel.refresh(101.0))
        self.assertEqual(panel.files[0].lines[0], "a = 2")

    def test_pane_follows_the_deepest_line_that_ran_even_when_nothing_is_sent(self):
        write(self.script, "a = 1\nif a:\n    b = 2\n" + "pass\n" * 200)
        panel = CodePanel()
        pygame.font.init()
        f = pygame.font.SysFont("menlo,monaco,courier", 13)
        surf = pygame.Surface((600, 400))
        run = {"path": self.script, "error": None, "run": 1}
        # a branch that sends nothing (e.g. `continue`): lines 3 (top of the loop) and 150 ran, no command went out
        panel.feed({"script": run, "lines": {3: 0.05, 150: 0.05}, "cmds": []}, 100.0)
        panel.draw(surf, surf.get_rect(), (f, f, f, f), 100.0)
        scrolled = panel.files[0].top
        self.assertGreater(scrolled, 100)                           # followed the deep line, not the top of the loop
        # a line that ran a while ago (0.5 s) does not count: only the latest pass does
        for i in range(1, 20):
            panel.feed({"script": run, "lines": {3: 0.01, 150: 0.5}, "cmds": []}, 100.0 + i)
            panel.draw(surf, surf.get_rect(), (f, f, f, f), 100.0 + i)
        self.assertLess(panel.files[0].top, scrolled)               # back to where the script is now

    def test_error_banner_and_missing_file_draw(self):
        panel = CodePanel()
        pygame.font.init()
        f = pygame.font.SysFont("menlo,monaco,courier", 13)
        panel.feed({"script": {"path": "/nonexistent/s.py", "error": {"text": "boom", "line": 3}, "run": 1}}, 1.0)
        surf = pygame.Surface((600, 400))
        panel.draw(surf, surf.get_rect(), (f, f, f, f), 1.0)         # must not raise


if __name__ == "__main__":
    unittest.main()
