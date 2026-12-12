"""The game layer: bring GOAL pipe structures to the surface as fast as you can, with a leaderboard.

Rules
  * The clock starts the moment you first push a thruster (once the Arduino is armed), not when the sim opens.
  * Each structure you bring up is gone for good (no respawn), so the count only goes one way.
  * The clock stops when the last of the GOAL structures reaches the surface. If the time makes the top MAX_ROWS
    you type a name for the leaderboard (saved to leaderboard.json). R starts a new run.
Game takes the time as an argument everywhere, so it can be tested without waiting.
"""
import json
import os

import pygame

from . import config as C

GOAL = 3
MAX_ROWS = 10
MAX_NAME = 12


def fmt(t):
    return f"{int(t // 60)}:{t % 60:04.1f}"


class Leaderboard:
    """Fastest times first. path=None keeps it in memory only (demos and tests never write the real file)."""

    def __init__(self, path=None):
        self.path, self.rows, self.last_name = path, [], ""
        if path and os.path.exists(path):
            try:
                with open(path) as fh:
                    data = json.load(fh)
                rows = [(str(r["name"])[:MAX_NAME], float(r["time"])) for r in data["rows"]]
                self.rows = sorted(rows, key=lambda r: r[1])[:MAX_ROWS]
                self.last_name = str(data.get("last_name", ""))[:MAX_NAME]
            except (OSError, ValueError, KeyError, TypeError):
                self.rows = []                                  # corrupt file: start a fresh board

    def qualifies(self, t):
        return len(self.rows) < MAX_ROWS or t < self.rows[-1][1]

    def add(self, name, t):
        """Insert a time; returns its 1-based rank (None if it did not make the board)."""
        name = (name.strip() or "ANON")[:MAX_NAME]
        self.last_name = name
        self.rows.append((name, t))
        self.rows.sort(key=lambda r: r[1])                      # stable: a tie ranks behind the earlier time
        rank = next((i + 1 for i, r in enumerate(self.rows) if r == (name, t)), None)
        del self.rows[MAX_ROWS:]
        self._save()
        return rank if rank is not None and rank <= MAX_ROWS else None

    def clear(self):
        self.rows, self.last_name = [], ""
        self._save()

    def _save(self):
        if self.path:
            with open(self.path, "w") as fh:
                json.dump({"rows": [{"name": n, "time": t} for n, t in self.rows], "last_name": self.last_name}, fh, indent=1)


class Game:
    def __init__(self, board, mode="practice"):
        self.board = board
        self.mode = mode              # "practice": no clock, nothing saved, structures respawn; "game": the timed run
        self.show_board = False
        self._wipe_until = 0.0        # the secret wipe is armed (waiting for its second press) until this time
        self.notice, self.notice_until = "", 0.0
        self.reset()

    def reset(self):
        self.state = "ready"          # ready -> running -> finished
        self.t0 = 0.0
        self.final = 0.0
        self.naming = False
        self.name = ""
        self.rank = None              # rank of this run once saved
        self.show_board = False

    def elapsed(self, now):
        return {"ready": 0.0, "running": now - self.t0}.get(self.state, self.final)

    def toggle_mode(self):
        self.mode = "game" if self.mode == "practice" else "practice"
        self.reset()

    def update(self, now, world, pulses, armed):
        if self.mode == "practice":
            return                    # no clock, no finish: just play
        if self.state == "ready" and armed and any(abs(p - C.PULSE_STOP) > C.PULSE_DEADBAND for p in pulses.values()):
            self.state, self.t0 = "running", now
        if self.state == "running" and world.retrieved >= GOAL:
            self.state, self.final = "finished", now - self.t0
            if self.board.qualifies(self.final):
                self.naming, self.name = True, self.board.last_name

    def secret_reset(self, now):
        """The hidden way to wipe the leaderboard: with the board on screen, press Ctrl+Shift+Backspace twice within
        3 seconds. Nothing in the UI mentions it until the first press. Returns True when the board was cleared."""
        if self.naming or not (self.show_board or (self.mode == "game" and self.state == "finished")):
            return False
        if now < self._wipe_until:
            self.board.clear()
            self.rank, self._wipe_until = None, 0.0
            self.notice, self.notice_until = "Leaderboard cleared", now + 2.5
            return True
        self._wipe_until = now + 3.0
        self.notice, self.notice_until = "Press again to wipe the leaderboard", now + 3.0
        return False

    def key(self, event):
        """Name entry while self.naming. Enter saves, Esc skips saving."""
        if event.key == pygame.K_RETURN or event.key == pygame.K_KP_ENTER:
            self.rank = self.board.add(self.name, self.final)
            self.naming = False
        elif event.key == pygame.K_ESCAPE:
            self.naming = False
        elif event.key == pygame.K_BACKSPACE:
            self.name = self.name[:-1]
        elif event.unicode and event.unicode.isprintable() and len(self.name) < MAX_NAME:
            self.name += event.unicode

    # -- header bar ------------------------------------------------------------------------------
    HEADER_H = 48

    def draw_header(self, surf, now, fonts, retrieved, settings_open=False, help_open=False):
        """Full-width bar across the top. Left: title and the Practice/Game switch. Middle: the clock and score.
        Right: Reload (relaunches the app), Restart, Leaderboard, Settings. Key shortcuts are in the labels. Returns [(rect, action)] for clicks."""
        huge, big, font, small = fonts
        w = surf.get_width()
        pygame.draw.rect(surf, (8, 14, 24), (0, 0, w, self.HEADER_H))
        pygame.draw.line(surf, (60, 90, 120), (0, self.HEADER_H - 1), (w, self.HEADER_H - 1))
        out = []

        def button(rect, action, label, fill, border=(90, 130, 170)):
            pygame.draw.rect(surf, fill, rect, border_radius=6)
            pygame.draw.rect(surf, border, rect, 1, border_radius=6)
            img = small.render(label, True, (235, 240, 250))
            surf.blit(img, (rect.centerx - img.get_width() // 2, rect.centery - img.get_height() // 2))
            out.append((rect, action))

        mid = self.HEADER_H // 2
        practice = self.mode == "practice"
        x0 = 14                                                   # segmented switch: the lit half is the current mode
        button(pygame.Rect(x0, 9, 80, 30), "practice", "Practice", (30, 80, 125) if practice else (16, 26, 42),
               (110, 200, 255) if practice else (60, 80, 105))
        button(pygame.Rect(x0 + 84, 9, 80, 30), "game", "Game", (120, 85, 15) if not practice else (16, 26, 42),
               (255, 209, 102) if not practice else (60, 80, 105))
        surf.blit(small.render("[M]", True, (110, 130, 155)), (x0 + 170, mid - small.get_height() // 2))
        button(pygame.Rect(x0 + 200, 9, 140, 30), "help", "How to drive [H]", (60, 100, 150) if help_open else (30, 50, 78), (255, 209, 102))

        x = w - 12                                                 # right-hand buttons, laid out from the edge inward
        for action, label, bw, on in (("settings", "Settings [S]", 112, settings_open), ("board", "Leaderboard [B]", 136, self.show_board),
                                      ("restart", "Restart [R]", 104, False), ("reload", "Reload", 70, False)):
            x -= bw
            button(pygame.Rect(x, 9, bw, 30), action, label, (60, 100, 150) if on else (30, 50, 78))
            x -= 8

        parts = []                                                 # centre: [(surface, dy)] drawn side by side
        if practice:
            parts.append((big.render(f"{retrieved} retrieved", True, (255, 255, 255)), 0))
            parts.append((small.render("no clock, not saved", True, (130, 150, 175)), 0))
        else:
            col = (120, 235, 150) if self.state == "finished" else ((255, 255, 255) if self.state == "running" else (150, 160, 178))
            parts.append((huge.render(fmt(self.elapsed(now)), True, col), 0))
            info = [f"ITEMS {min(retrieved, GOAL)}/{GOAL}" + (f"   BEST {fmt(self.board.rows[0][1])}" if self.board.rows else "")]
            info.append("move a stick to start" if self.state == "ready" else "")
            stack = pygame.Surface((200, 34), pygame.SRCALPHA)
            stack.blit(small.render(info[0], True, (255, 209, 102)), (0, 2))
            if info[1]:
                stack.blit(small.render(info[1], True, (170, 180, 200)), (0, 18))
            parts.append((stack, 0))
        total = sum(p.get_width() for p, _ in parts) + 16 * (len(parts) - 1)
        left_end, right_start = x0 + 345, x - 4                    # centre the clock/score in the gap between the button groups
        cx = max(left_end, left_end + (right_start - left_end - total) // 2)
        for img, _ in parts:
            surf.blit(img, (cx, mid - img.get_height() // 2))
            cx += img.get_width() + 16
        return out

    # -- results / leaderboard panel ---------------------------------------------------------------
    def draw(self, surf, fonts, left, top=0, now=0.0):
        """The finish / leaderboard panel, centred in the view area (right of the HUD panel `left`, below the header `top`)."""
        if (self.mode == "game" and self.state == "finished") or self.show_board:
            self._panel(surf, fonts, left, top, now)

    def _panel(self, surf, fonts, left, top=0, now=0.0):
        huge, big, font, small = fonts
        w, h = surf.get_size()
        pw, ph = 460, 120 + 26 * MAX_ROWS + 50
        box = pygame.Rect(left + (w - left - pw) // 2, top + max(12, (h - top - ph) // 2), pw, ph)
        pygame.draw.rect(surf, (10, 18, 32), box, border_radius=10)
        pygame.draw.rect(surf, (255, 209, 102), box, 2, border_radius=10)
        y = box.y + 14

        def line(s, f, col, cx=None, x=None):
            nonlocal y
            img = f.render(s, True, col)
            surf.blit(img, (box.centerx - img.get_width() // 2, y) if x is None else (x, y))
            y += f.get_height() + 4

        if self.state == "finished":
            line(f"ALL {GOAL} RETRIEVED!  {fmt(self.final)}", big, (120, 235, 150))
            if self.naming:
                line(f"top {MAX_ROWS}! type your name, Enter to save", font, (255, 209, 102))
                line(self.name + "_", big, (255, 255, 255))
            elif self.rank:
                line(f"you are #{self.rank}", font, (255, 209, 102))
            else:
                line("not on the board this time", font, (170, 180, 200))
        else:
            line("LEADERBOARD", big, (255, 209, 102))
        y = max(y, box.y + 110)
        for i in range(MAX_ROWS):
            mine = self.state == "finished" and self.rank == i + 1
            col = (255, 255, 255) if mine else (190, 200, 220)
            if i < len(self.board.rows):
                name, t = self.board.rows[i]
                line(f"{i + 1:>2}  {name:<{MAX_NAME}}  {fmt(t):>7}", font, col, x=box.x + 70)
            else:
                line(f"{i + 1:>2}  ------------  -:--.-", font, (70, 85, 105), x=box.x + 70)
        y = box.bottom - small.get_height() - 12
        foot = self.notice if now < self.notice_until else ("R: play again   |   scores are saved automatically" if self.state == "finished" else "click, Esc or B to close   |   scores are saved automatically")
        img = small.render(foot, True, (255, 209, 102) if now < self.notice_until else (150, 165, 190))
        surf.blit(img, (box.centerx - img.get_width() // 2, y))

