"""Settings popup: top-down picture of the robot (claw = front) to relabel thrusters a-f, set each propeller to
CW or CCW, and mark motors whose wires are swapped (they spin the other way).

Open with S (or the button in the left panel). Click a thruster, then click a letter button or press a-f.
Every change is applied to the physics immediately and saved to layout.json.
"""
import pygame

from . import config as C
from . import model as M
from .layout import LETTERS, SLOTS

BG, PANEL, EDGE = (14, 22, 36), (22, 34, 52), (90, 130, 170)


class SettingsUI:
    def __init__(self, layout):
        self.layout = layout
        self.open = False
        self.selected = "LF"
        self.regions = []          # (pygame.Rect, action, arg) built on each draw; used for hit-testing

    # -- input -------------------------------------------------------------------
    def toggle(self):
        self.open = not self.open

    def click(self, pos):
        """Returns True if the click was consumed."""
        if not self.open:
            return False
        for rect, action, arg in self.regions:
            if rect.collidepoint(pos):
                if action == "select":
                    self.selected = arg
                elif action == "letter":
                    self.layout.assign(self.selected, arg)
                    M.apply_layout(self.layout)
                elif action == "reverse":
                    self.layout.toggle_reverse(self.selected)
                    M.apply_layout(self.layout)
                elif action == "spin":
                    self.layout.toggle_cw(self.selected)
                    M.apply_layout(self.layout)
                elif action == "reset":
                    self.layout.reset()
                    M.apply_layout(self.layout)
                elif action == "close":
                    self.open = False
                return True
        return True                # clicks inside the open popup's backdrop do nothing but are swallowed

    def key(self, key):
        """Returns True if the key was consumed."""
        if not self.open:
            return False
        if key in (pygame.K_s, pygame.K_ESCAPE, pygame.K_RETURN):
            self.open = False
        elif pygame.K_a <= key <= pygame.K_f:
            self.layout.assign(self.selected, chr(key))
            M.apply_layout(self.layout)
        elif key == pygame.K_r:
            self.layout.toggle_reverse(self.selected)
            M.apply_layout(self.layout)
        return True

    # -- drawing ---------------------------------------------------------------
    def draw(self, surf, font, small, big):
        self.regions = []
        if not self.open:
            return
        sw, sh = surf.get_size()
        veil = pygame.Surface((sw, sh), pygame.SRCALPHA)
        veil.fill((0, 0, 0, 150))
        surf.blit(veil, (0, 0))
        pw, ph = 860, 600
        px, py = (sw - pw) // 2, (sh - ph) // 2
        pygame.draw.rect(surf, BG, (px, py, pw, ph), border_radius=10)
        pygame.draw.rect(surf, EDGE, (px, py, pw, ph), 2, border_radius=10)

        def text(s, x, y, col=(215, 225, 240), f=font):
            surf.blit(f.render(s, True, col), (x, y))
            return y + f.get_height() + 3

        text("Thruster settings", px + 20, py + 14, (255, 209, 102), big)
        text("Top view - the claw is the FRONT of the robot", px + 22, py + 50, (150, 180, 210), small)

        # --- diagram --------------------------------------------------------------
        scale = 430.0
        cx, cy = px + 230, py + 330
        def to_screen(x, y):
            return int(cx + x * scale), int(cy - y * scale)

        hw, hl = C.W / 2 * scale, C.L / 2 * scale
        pygame.draw.rect(surf, PANEL, (cx - hw, cy - hl, 2 * hw, 2 * hl), border_radius=6)
        pygame.draw.rect(surf, (200, 215, 90), (cx - hw, cy - hl, 2 * hw, 2 * hl), 3, border_radius=6)
        for sx in (-1, 1):                                          # electronics tubes
            pygame.draw.rect(surf, (60, 80, 110), (cx + sx * C.TUBE_X * scale - C.TUBE_R * scale,
                                                   cy - C.TUBE_LEN / 2 * scale, 2 * C.TUBE_R * scale, C.TUBE_LEN * scale),
                             border_radius=14)
        text("tube", cx - C.TUBE_X * scale - 14, cy - 8, (120, 145, 175), small)
        text("tube", cx + C.TUBE_X * scale - 14, cy - 8, (120, 145, 175), small)
        # claw at the front (top of the picture)
        top = cy - hl
        pygame.draw.rect(surf, (255, 209, 102), (cx - 26, top - 28, 52, 28))
        for sx in (-1, 1):
            pygame.draw.lines(surf, (235, 235, 235), False,
                              [(cx + sx * 22, top - 28), (cx + sx * 36, top - 70), (cx + sx * 12, top - 96)], 6)
        text("FRONT (claw)", cx - 52, top - 124, (255, 209, 102))
        text("rear", cx - 16, cy + hl + 8, (150, 180, 210), small)

        for slot, info in SLOTS.items():
            letter = self.layout.letters[slot]
            rev = self.layout.reversed[slot]
            x, y = to_screen(info["pos"][0], info["pos"][1])
            col = M.CW_COLOR if self.layout.cw[slot] else M.CCW_COLOR      # colour = propeller
            if info["kind"] == "vertical":
                rect = pygame.Rect(0, 0, 52, 52)
                rect.center = (x, y)
                pygame.draw.circle(surf, col, rect.center, 26)
            else:
                rect = pygame.Rect(0, 0, 46, 92)
                rect.center = (x, y)
                pygame.draw.rect(surf, col, rect, border_radius=12)
            pygame.draw.rect(surf, (255, 255, 255) if slot == self.selected else (20, 30, 45),
                             rect.inflate(10, 10), 3, border_radius=14)
            lab = big.render(letter, True, (15, 20, 30))
            surf.blit(lab, lab.get_rect(center=rect.center))
            spin = small.render("CW" if self.layout.cw[slot] else "CCW", True, col)
            surf.blit(spin, spin.get_rect(midbottom=(rect.centerx, rect.top - 7)))
            if rev:
                tag = small.render("REV", True, (255, 255, 255))
                pygame.draw.rect(surf, (210, 60, 60), tag.get_rect(midtop=(rect.centerx, rect.bottom + 4)).inflate(8, 2))
                surf.blit(tag, tag.get_rect(midtop=(rect.centerx, rect.bottom + 4)))
            self.regions.append((rect.inflate(14, 14), "select", slot))

        # --- controls -------------------------------------------------------------
        rx = px + 520
        y = py + 90
        info = SLOTS[self.selected]
        y = text(f"Selected: {info['label']}", rx, y, (255, 255, 255))
        y = text(f"({info['kind']} thruster)", rx, y, (150, 180, 210), small)
        y += 8
        y = text("Letter the Arduino uses:", rx, y)
        cur = self.layout.letters[self.selected]
        for i, letter in enumerate(LETTERS):
            r = pygame.Rect(rx + (i % 3) * 78, y + (i // 3) * 58, 66, 48)
            pygame.draw.rect(surf, (255, 209, 102) if letter == cur else PANEL, r, border_radius=8)
            pygame.draw.rect(surf, EDGE, r, 2, border_radius=8)
            lab = big.render(letter, True, (15, 20, 30) if letter == cur else (215, 225, 240))
            surf.blit(lab, lab.get_rect(center=r.center))
            self.regions.append((r, "letter", letter))
        y += 2 * 58 + 12
        text("(or press a-f on the keyboard)", rx, y, (120, 145, 175), small)
        y += 34
        rev = self.layout.reversed[self.selected]
        cw = self.layout.cw[self.selected]
        r = pygame.Rect(rx, y, 128, 44)                             # propeller: click to switch CW / CCW
        pygame.draw.rect(surf, PANEL, r, border_radius=8)
        pygame.draw.rect(surf, M.CW_COLOR if cw else M.CCW_COLOR, r, 2, border_radius=8)
        surf.blit(font.render("Prop: " + ("CW" if cw else "CCW"), True, (235, 235, 240)), (r.x + 12, r.y + 12))
        self.regions.append((r, "spin", None))
        r = pygame.Rect(rx + 138, y, 168, 44)                       # motor wires swapped: the motor spins backwards
        pygame.draw.rect(surf, (150, 50, 50) if rev else PANEL, r, border_radius=8)
        pygame.draw.rect(surf, EDGE, r, 2, border_radius=8)
        surf.blit(font.render(("[x] " if rev else "[ ] ") + "Wires swap", True, (235, 235, 240)), (r.x + 12, r.y + 12))
        self.regions.append((r, "reverse", None))
        y += 54
        rev = rev != (not cw)                                       # CCW prop or swapped wires: the push is flipped
        up = "UP" if C.VERTICAL_POSITIVE_IS_UP else "DOWN"
        fwd = "FORWARD" if C.HORIZ_POSITIVE_IS_FORWARD else "BACKWARD"
        if info["kind"] == "vertical":
            normal, flipped = up, ("DOWN" if up == "UP" else "UP")
        else:
            normal, flipped = fwd, ("BACKWARD" if fwd == "FORWARD" else "FORWARD")
        y = text(f"A pulse above 1500 pushes the robot", rx, y, (170, 190, 215), small)
        y = text(f"{flipped if rev else normal}", rx, y, (255, 140, 140) if rev else (120, 220, 150))
        y += 12
        r = pygame.Rect(rx, py + ph - 104, 146, 40)
        pygame.draw.rect(surf, PANEL, r, border_radius=8)
        pygame.draw.rect(surf, EDGE, r, 2, border_radius=8)
        surf.blit(small.render("Reset defaults", True, (215, 225, 240)), (r.x + 18, r.y + 12))
        self.regions.append((r, "reset", None))
        r = pygame.Rect(rx + 160, py + ph - 104, 146, 40)
        pygame.draw.rect(surf, (40, 110, 70), r, border_radius=8)
        pygame.draw.rect(surf, EDGE, r, 2, border_radius=8)
        surf.blit(font.render("Done (S)", True, (235, 245, 235)), (r.x + 28, r.y + 10))
        self.regions.append((r, "close", None))
        text("Saved to layout.json automatically.", rx, py + ph - 50, (120, 145, 175), small)
