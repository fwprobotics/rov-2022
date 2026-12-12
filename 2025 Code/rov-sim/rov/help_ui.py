"""The "How to drive" overlay: a controller diagram with what each stick, trigger and button does.

Every line here comes from the team's script (controller/current_six_thruster_updated_test_4_15_2026.py):
  left stick   x (axis 0) = turn left/right (yaw: thrusters c, d)     y (axis 1) = tilt ("pitch": a/e against b/f)
  right stick  y (axis 3) = rise / sink                                x (axis 2) = forward / backward (c, d, plus a/b/e/f)
  triggers     axis 4 = claw open, axis 5 = claw close (which physical trigger is which is not known)
  button 0     = stop everything          button 10 = laser
  and only the stick pushed furthest from centre is acted on at any moment.
"""
import pygame

from .game import GOAL

BODY = (34, 44, 64)
EDGE = (110, 130, 160)
HEAD = (110, 200, 255)
GOLD = (255, 209, 102)
TEXT = (225, 232, 245)
DIM = (150, 165, 190)


def _arrow(surf, cx, cy, dx, dy, size=9, col=GOLD):
    """A small filled arrowhead at (cx, cy) pointing in direction (dx, dy), one of the four axis directions."""
    px, py = -dy, dx
    pts = [(cx + dx * size, cy + dy * size), (cx - dx * size * 0.3 + px * size * 0.8, cy - dy * size * 0.3 + py * size * 0.8),
           (cx - dx * size * 0.3 - px * size * 0.8, cy - dy * size * 0.3 - py * size * 0.8)]
    pygame.draw.polygon(surf, col, pts)


def _stick(surf, cx, cy, r, directions):
    pygame.draw.circle(surf, (20, 28, 44), (cx, cy), r + 6)
    pygame.draw.circle(surf, EDGE, (cx, cy), r + 6, 2)
    pygame.draw.circle(surf, (70, 85, 112), (cx, cy), r - 6)
    for dx, dy in directions:
        _arrow(surf, cx + dx * (r + 16), cy + dy * (r + 16), dx, dy)


def draw_help(surf, area, fonts):
    """Draw the overlay centred in `area` (a Rect). fonts = (huge, big, font, small). Returns its rect."""
    huge, big, font, small = fonts
    pw, ph = min(area.width - 24, 800), min(area.height - 24, 470)
    box = pygame.Rect(0, 0, pw, ph)
    box.center = area.center
    pygame.draw.rect(surf, (10, 18, 32), box, border_radius=10)
    pygame.draw.rect(surf, GOLD, box, 2, border_radius=10)

    def text(s, f, col, x, y, center=False):
        img = f.render(s, True, col)
        surf.blit(img, (x - img.get_width() // 2 if center else x, y))
        return y + f.get_height() + 2

    text("HOW TO DRIVE", big, GOLD, box.centerx, box.y + 12, center=True)

    body = pygame.Rect(0, 0, 330, 150)
    body.center = (box.centerx, box.y + 160)
    for tx in (body.x + 24, body.right - 24 - 64):                       # the two triggers
        pygame.draw.rect(surf, (70, 85, 112), (tx, body.y - 16, 64, 18), border_radius=5)
        pygame.draw.rect(surf, EDGE, (tx, body.y - 16, 64, 18), 1, border_radius=5)
    pygame.draw.rect(surf, BODY, body, border_radius=55)
    pygame.draw.rect(surf, EDGE, body, 2, border_radius=55)
    lcx, rcx, cy = body.x + 92, body.right - 92, body.y + 82
    _stick(surf, lcx, cy, 24, ((-1, 0), (1, 0), (0, -1), (0, 1)))
    _stick(surf, rcx, cy, 24, ((-1, 0), (1, 0), (0, -1), (0, 1)))
    for i, (dx, dy) in enumerate(((0, 1), (1, 0), (-1, 0), (0, -1))):    # four face buttons: 1 (bottom) is the stop button
        bx, by = body.centerx + dx * 20, body.y + 44 + dy * 20
        pygame.draw.circle(surf, (200, 70, 70) if i == 0 else (70, 85, 112), (bx, by), 11)
        pygame.draw.circle(surf, EDGE, (bx, by), 11, 1)
        n = small.render(str(i + 1), True, (255, 255, 255))
        surf.blit(n, (bx - n.get_width() // 2, by - n.get_height() // 2))
    pygame.draw.circle(surf, (90, 70, 20), (body.centerx, body.y + 112), 11)
    pygame.draw.circle(surf, GOLD, (body.centerx, body.y + 112), 11, 1)
    n = small.render("10", True, (255, 255, 255))
    surf.blit(n, (body.centerx - n.get_width() // 2, body.y + 112 - n.get_height() // 2))

    # callouts: triggers above, sticks below their own stick, buttons in the middle underneath
    text("TRIGGERS: one opens the claw, the other closes it", font, HEAD, box.centerx, box.y + 50, center=True)
    pygame.draw.line(surf, HEAD, (body.x + 56, box.y + 68), (body.x + 56, body.y - 18), 1)
    pygame.draw.line(surf, HEAD, (body.right - 56, box.y + 68), (body.right - 56, body.y - 18), 1)

    top = body.bottom + 26
    for cx_, stick_x, head, l1, l2 in ((box.x + 24 + 130, lcx, "LEFT STICK", "left / right   turn", "up / down      tilt"),
                                       (box.right - 24 - 130, rcx, "RIGHT STICK", "up / down      rise / sink", "right / left   forward / back")):
        pygame.draw.line(surf, HEAD, (cx_, top - 4), (stick_x, cy + 44), 1)
        y = text(head, font, HEAD, cx_, top, center=True)
        y = text(l1, font, TEXT, cx_, y, center=True)
        text(l2, font, TEXT, cx_, y, center=True)
    y = text("BUTTON 1", font, (255, 130, 130), box.centerx, top, center=True)
    y = text("stop everything", font, TEXT, box.centerx, y, center=True)
    y = text("BUTTON 10 / key L", font, GOLD, box.centerx, y + 4, center=True)
    text("laser", font, TEXT, box.centerx, y, center=True)

    y = top + 92
    pygame.draw.line(surf, (60, 90, 120), (box.x + 24, y - 6), (box.right - 24, y - 6))
    tips = ("Only the stick pushed furthest does anything: you steer one thing at a time.",
            "Wait ~7 s for the Arduino to arm. In game mode your first push starts the clock.",
            "Pinch a pipe between BOTH claw fingers, then rise to within 30 cm of the surface.",
            "Forward also fires side thrusters, so the robot rolls a bit (that's the real script).")
    for t in tips:
        y = text("-  " + t, small, TEXT, box.x + 24, y)
    text("button numbers are the script's  |  click anywhere, H or Esc to close", small, DIM, box.centerx, box.bottom - 24, center=True)
    return box


def is_driving_input(axis, value):
    """True if a (script-numbered) joystick axis reading is a real push, not rest or noise.
    Sticks (axes 0-3) rest near 0; the two triggers (4, 5) rest at -1."""
    if axis in (0, 1, 2, 3):
        return abs(value) > 0.25
    if axis in (4, 5):
        return value > -0.5
    return False


def draw_intro(surf, area, fonts):
    """Brief game-mode instructions, shown when GAME is picked and dismissed by the first joystick motion."""
    huge, big, font, small = fonts
    box = pygame.Rect(0, 0, min(area.width - 24, 600), 250)
    box.center = (area.centerx, area.y + area.height // 2 - 20)
    pygame.draw.rect(surf, (10, 18, 32), box, border_radius=10)
    pygame.draw.rect(surf, GOLD, box, 2, border_radius=10)

    def text(s, f, col, y):
        img = f.render(s, True, col)
        surf.blit(img, (box.centerx - img.get_width() // 2, y))
        return y + f.get_height() + 6

    y = text("GAME MODE", big, GOLD, box.y + 14)
    y = text(f"Bring any {GOAL} structures to the surface, as fast as you can.", font, TEXT, y + 4)
    y += 4
    for line in ("1.  Pick a structure (your choice!)", "2.  Pinch a pipe between BOTH claw fingers", "3.  Rise to within 30 cm of the surface"):
        y = text(line, font, HEAD, y)
    y = text("The clock starts when you first move a stick.", small, DIM, y + 6)
    text("Move a stick to begin  (or click / Esc)   |   H: full controls", font, GOLD, y + 4)
    return box
