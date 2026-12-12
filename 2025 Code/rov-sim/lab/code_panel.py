"""The Lab's code panel: the joystick script on top and the Arduino sketch below it, with line numbers, and the
lines that are running right now lit up.

  * Python script: the simulator reports which lines ran (rov/linetrace.py). Blue = a test (if/elif) that was
    evaluated, gold = a statement that ran. They fade over a couple of seconds.
  * Arduino sketch: a line flashes when a command for its letter reaches the Arduino (`ch=='a'` when "1400a" arrives).
    Lines that are commented out never flash, so you can see which thrusters the sketch really handles.
  * Saving the file in any editor reloads it here (and restarts the script in the simulator).
"""
import ast
import os
import re

import pygame

BG = (12, 20, 34)
TEXT = (214, 222, 238)
COMMENT = (110, 150, 125)
NUM = (90, 108, 135)
GOLD = (255, 209, 102)
BLUE = (80, 150, 230)
RED = (255, 120, 120)
EDGE = (60, 90, 120)
FADE = 2.5                         # seconds for a lit line to fade out
TAB_H = 28
LINE_H = 16


def condition_lines(source):
    """Line numbers that belong to an if/elif/while test: those light up blue instead of gold."""
    try:
        tree = ast.parse(source)
    except (SyntaxError, ValueError):
        return set()
    out = set()
    for node in ast.walk(tree):
        if isinstance(node, (ast.If, ast.While)):
            out.update(range(node.test.lineno, (node.test.end_lineno or node.test.lineno) + 1))
    return out


def sketch_lines_for(letter, lines):
    """Line numbers (1-based) of an Arduino sketch that handle a serial command letter, ignoring commented-out code."""
    pat = re.compile(r"ch\s*==\s*'" + re.escape(letter) + "'")
    out = []
    for i, text in enumerate(lines, 1):
        code = text.split("//", 1)[0]
        if pat.search(code):
            out.append(i)
    return out


def ellipsize(text, font, width):
    if font.size(text)[0] <= width:
        return text
    while len(text) > 4 and font.size("…" + text + "")[0] > width:
        text = text[1:]
    return "…" + text


class SourceFile:
    def __init__(self, path):
        self.path = path
        self.name = os.path.basename(path)
        self.is_python = path.endswith(".py")
        self.mtime = None
        self.lines = []
        self.cond = set()
        self.hot = {}              # line -> time it last lit up
        self.cache = {}
        self.missing = False
        self.top = 0.0             # first visible line (0-based)
        self.follow = True         # keep the running code in view; the mouse wheel turns it off
        self.moved = 0.0
        self.target = None         # script: the deepest line that ran on the latest pass; the pane keeps it in view
        self.reload()

    def reload(self):
        """Read the file if it changed since the last read. Returns True when new text was loaded."""
        try:
            mtime = os.stat(self.path).st_mtime_ns
        except OSError:
            self.missing, changed = True, self.mtime is not None
            self.mtime = None
            return changed
        self.missing = False
        if mtime == self.mtime:
            return False
        try:
            with open(self.path, errors="replace") as fh:
                text = fh.read()
        except OSError:
            return False
        self.mtime = mtime
        self.lines = text.split("\n")
        self.cond = condition_lines(text) if self.is_python else set()
        self.cache.clear()
        self.target = None
        return True


SPLIT = 0.6                    # the script gets this share of the height; the sketch gets the rest


class CodePanel:
    def __init__(self):
        self.files = []            # [script, sketch, ...]; the script first
        self.panes = []            # [(rect, file index)] from the last draw, for the wheel and clicks
        self.follow_rects = {}
        self.script_path = None
        self.run = 0
        self.error = None
        self.notice, self.notice_until = "", 0.0

    # -- data -------------------------------------------------------------------------------------------
    def set_script(self, path):
        """The script, plus the first Arduino sketch (.ino) in the same folder."""
        if not path or path == self.script_path:
            return
        self.script_path = path
        folder = os.path.dirname(path)
        sketches = sorted(os.path.join(folder, n) for n in os.listdir(folder) if n.endswith(".ino")) if os.path.isdir(folder) else []
        self.files = [SourceFile(p) for p in [path] + sketches[:1]]

    def refresh(self, now):
        """Pick up saved edits. Returns True if any file was re-read."""
        changed = any([f.reload() for f in self.files])          # a list, so every file is checked
        if changed:
            self.notice, self.notice_until = "file saved: reloaded", now + 2.5
        return changed

    def feed(self, snap, now):
        """Take one telemetry snapshot: script lines that ran and Arduino commands that arrived."""
        sc = snap.get("script") or {}
        self.set_script(sc.get("path"))
        self.error = sc.get("error")
        if sc.get("run", 0) != self.run:
            if self.run:
                self.notice, self.notice_until = f"script restarted (run {sc.get('run')})", now + 3.0
            self.run = sc.get("run", 0)
            for f in self.files:
                f.hot.clear()
        if not self.files:
            return
        script = self.files[0]
        for ln, age in snap.get("lines", {}).items():
            script.hot[ln] = max(script.hot.get(ln, 0.0), now - age)
        # Follow the deepest line that ran just now (a test or a statement): that is where the script got to on its
        # latest pass, whether or not it sent anything. A branch that sends nothing (or a `continue`) still shows.
        ran = [ln for ln, age in snap.get("lines", {}).items() if age < 0.2]
        if ran:
            script.target = max(ran)
        for sketch in self.files[1:]:
            for _, text in snap.get("cmds", []):
                letter = text[-1:] if text else ""
                for ln in sketch_lines_for(letter, sketch.lines):
                    sketch.hot[ln] = now
                    if ln < len(sketch.lines) and not sketch.lines[ln].strip().startswith("}"):
                        sketch.hot[ln + 1] = now                 # and the line that does the work, e.g. writeMicroseconds

    # -- input ------------------------------------------------------------------------------------------
    def wheel(self, dy, pos):
        """Scroll whichever pane the mouse is over (and stop that pane following the running code)."""
        for rect, i in self.panes:
            if rect.collidepoint(pos):
                f = self.files[i]
                f.follow = False
                f.top = max(0.0, min(max(0, len(f.lines) - 5), f.top - dy * 3))
                return

    def click(self, pos):
        for i, r in self.follow_rects.items():
            if r.collidepoint(pos):
                self.files[i].follow = not self.files[i].follow
                return True
        return False

    # -- drawing ----------------------------------------------------------------------------------------
    @staticmethod
    def _strength(f, ln, now):
        t = f.hot.get(ln)
        return 0.0 if t is None else max(0.0, 1.0 - (now - t) / FADE)

    @staticmethod
    def _autoscroll(f, rows, now):
        """Keep the code that last ran in view. Script: the deepest line that ran on the latest pass (see feed).
        Sketch: the handler that flashed most recently."""
        if not f.follow or now - f.moved < 0.4:
            return
        if f.is_python:
            ln = f.target
        else:
            live = {ln: t for ln, t in f.hot.items() if now - t < FADE}
            ln = max(live, key=live.get) if live else None
        if ln is None:
            return
        if not (f.top + 2 <= ln - 1 <= f.top + rows - 3):
            f.top = max(0.0, ln - 1 - rows // 2)
            f.moved = now

    def draw(self, surf, rect, fonts, now):
        huge, big, font, small = fonts
        pygame.draw.rect(surf, BG, rect)
        pygame.draw.line(surf, EDGE, (rect.right - 1, rect.y), (rect.right - 1, rect.bottom))
        self.panes, self.follow_rects = [], {}
        if not self.files:
            msg = font.render("code appears here once the simulator is running", True, (150, 165, 190))
            surf.blit(msg, (rect.x + 20, rect.y + 20))
            return
        if len(self.files) == 1:
            self._pane(surf, rect, 0, fonts, now)
            return
        cut = rect.y + int(rect.h * SPLIT)
        self._pane(surf, pygame.Rect(rect.x, rect.y, rect.w, cut - rect.y), 0, fonts, now)
        self._pane(surf, pygame.Rect(rect.x, cut, rect.w, rect.bottom - cut), 1, fonts, now)
        pygame.draw.line(surf, GOLD, (rect.x, cut), (rect.right - 1, cut), 2)

    def _pane(self, surf, rect, i, fonts, now):
        huge, big, font, small = fonts
        f = self.files[i]
        # title bar: the file's name, a hint of what lights it up, and the follow switch
        bar = pygame.Rect(rect.x, rect.y, rect.w, TAB_H)
        pygame.draw.rect(surf, (20, 34, 56), bar)
        what = "joystick script (Python)" if f.is_python else "Arduino sketch (C++)"
        surf.blit(small.render(what, True, GOLD), (rect.x + 8, rect.y + 6))
        fr = pygame.Rect(rect.right - 92, rect.y + 4, 84, TAB_H - 8)
        pygame.draw.rect(surf, (30, 50, 78) if f.follow else (16, 26, 42), fr, border_radius=5)
        pygame.draw.rect(surf, (120, 235, 150) if f.follow else EDGE, fr, 1, border_radius=5)
        surf.blit(small.render("follow " + ("on" if f.follow else "off"), True, TEXT), (fr.x + 8, fr.y + 3))
        self.follow_rects[i] = fr
        name_x = rect.x + 8 + small.size(what)[0] + 14
        name = ellipsize(f.name, small, fr.x - name_x - 8)
        surf.blit(small.render(name, True, (190, 205, 230)), (name_x, rect.y + 6))
        y0 = rect.y + TAB_H
        banner_h = 0
        if f.is_python and self.error:
            line = f" (line {self.error['line']})" if self.error.get("line") else ""
            banner_h = 22
            pygame.draw.rect(surf, (70, 24, 28), (rect.x, y0, rect.w, banner_h))
            surf.blit(small.render(ellipsize("ERROR  " + self.error["text"] + line, small, rect.w - 16), True, (255, 190, 190)), (rect.x + 8, y0 + 4))
        status_h = 20
        body = pygame.Rect(rect.x, y0 + banner_h, rect.w - 1, rect.bottom - y0 - banner_h - status_h)
        self.panes.append((pygame.Rect(rect.x, rect.y, rect.w, rect.h), i))
        rows = max(1, body.h // LINE_H)
        if f.missing:
            surf.blit(font.render("file not found: " + f.path, True, RED), (body.x + 12, body.y + 12))
            return
        self._autoscroll(f, rows, now)
        first = int(f.top)
        gutter = 44
        clip = surf.get_clip()
        surf.set_clip(body)
        err = self.error["line"] if (f.is_python and self.error) else None
        for r in range(rows + 1):
            ln = first + r + 1
            if ln > len(f.lines):
                break
            y = body.y + r * LINE_H
            k = self._strength(f, ln, now)
            err_line = err == ln
            if k > 0.02 or err_line:
                color = RED if err_line else (BLUE if ln in f.cond else GOLD)
                strength = 1.0 if err_line else k
                shade = tuple(int(BG[c] + (color[c] - BG[c]) * 0.32 * strength) for c in range(3))
                pygame.draw.rect(surf, shade, (body.x, y, body.w, LINE_H))
                pygame.draw.rect(surf, color, (body.x, y, 3, LINE_H))
            surf.blit(small.render(f"{ln:>4}", True, NUM if k < 0.02 else TEXT), (body.x + 6, y + 1))
            img = f.cache.get(ln)
            if img is None:
                text = f.lines[ln - 1].replace("\t", "    ")
                marker = "#" if f.is_python else "//"
                idx = text.find(marker)
                code, comment = (text, "") if idx < 0 else (text[:idx], text[idx:])
                img = pygame.Surface((max(1, small.size(text)[0] + 4), LINE_H), pygame.SRCALPHA)
                if code.strip():
                    img.blit(small.render(code, True, TEXT), (0, 1))
                if comment:
                    img.blit(small.render(comment, True, COMMENT), (small.size(code)[0], 1))
                f.cache[ln] = img
            surf.blit(img, (body.x + gutter, y))
        surf.set_clip(clip)
        last = rect.bottom - status_h
        pygame.draw.line(surf, EDGE, (rect.x, last), (rect.right - 1, last))
        info = f"line {first + 1}-{min(len(f.lines), first + rows)} of {len(f.lines)}"
        if f.is_python and self.run:
            info += f"   run #{self.run}"
        surf.blit(small.render(info, True, (130, 150, 175)), (rect.x + 8, last + 3))
        if now < self.notice_until:
            img = small.render(self.notice, True, GOLD)
            surf.blit(img, (rect.right - img.get_width() - 10, last + 3))
        else:
            text = "blue = if/elif tested   gold = ran" if f.is_python else "flashes when its letter arrives"
            key = small.render(text, True, (110, 130, 155))
            surf.blit(key, (rect.right - key.get_width() - 10, last + 3))
