"""ROV Lab: a separate app that shows what the simulator is doing, step by step.

Run the simulator (./run.sh) in one window and this (./lab.sh) in another. The simulator sends it a small
snapshot about 20 times a second over UDP on localhost (rov/telemetry.py); the Lab only reads, so it cannot change
or slow the simulator. Close the window (or Cmd+Q) to quit; Esc does nothing.

  ./lab.sh                  live, listening for the simulator
  ./lab.sh --shot out.png --seconds 6      headless screenshot (used with a demo simulator running)
"""
import argparse
import os
import socket
import sys
import time

HERE = os.path.dirname(os.path.abspath(__file__))
ARGV = [os.path.abspath(sys.argv[0])] + sys.argv[1:]   # kept for the Reload button
sys.path.insert(0, HERE)

ap = argparse.ArgumentParser()
ap.add_argument("--port", type=int, default=None, help="UDP port to listen on (default: the simulator's)")
ap.add_argument("--shot", help="save a screenshot to this path then exit (headless)")
ap.add_argument("--seconds", type=float, default=0, help="exit after this many seconds")
args = ap.parse_args()
if args.shot:
    os.environ["SDL_VIDEODRIVER"] = "dummy"

import pygame  # noqa: E402

from lab.code_panel import CodePanel  # noqa: E402
from lab.panels import SerialTrace, draw_chain  # noqa: E402
from rov import telemetry  # noqa: E402

pygame.init()
CHAIN_W = 660                                   # the four panels keep this width; the code panel takes the rest
screen = pygame.display.set_mode((1320, 780), pygame.RESIZABLE)
pygame.display.set_caption("ROV Lab")
mono = lambda n, bold=False: pygame.font.SysFont("menlo,monaco,courier", n, bold=bold)
fonts = (mono(32, True), mono(26, True), mono(15), mono(13))
_, _, font, small = fonts

sock = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
sock.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
try:
    sock.bind(("127.0.0.1", args.port or telemetry.PORT))
except OSError as err:
    sys.exit(f"ROV Lab: cannot listen on port {args.port or telemetry.PORT} ({err}). Is another Lab already open?")
sock.setblocking(False)

trace = SerialTrace()
code = CodePanel()
snap, recv_at = None, 0.0
BAR = 36
state_check = 0.0
t_start = time.time()
clock = pygame.time.Clock()
reload_rect = pygame.Rect(0, 0, 0, 0)                           # set each frame where the button is drawn


def poll():
    """Take every waiting snapshot: each one's new serial commands go to the trace, the newest one is kept."""
    global snap, recv_at
    while True:
        try:
            data, _ = sock.recvfrom(65535)
        except (BlockingIOError, InterruptedError):
            return
        except OSError:
            return
        try:
            s = telemetry.decode(data)
        except (ValueError, KeyError):
            continue                                            # junk on the port: ignore it
        restarted = snap is not None and (s["t"] < snap["t"] - 1.0 or s["script"]["run"] != snap["script"]["run"])
        if restarted:                                           # the simulator or the script was restarted: forget the old run
            trace.last.clear()
            trace.recent.clear()
        trace.update(s["cmds"])
        snap, recv_at = s, time.time()
        code.feed(s, recv_at)


while True:
    for e in pygame.event.get():
        if e.type == pygame.QUIT:
            pygame.quit()
            os._exit(0)
        elif e.type == pygame.MOUSEWHEEL and pygame.mouse.get_pos()[0] < screen.get_width() - CHAIN_W:
            code.wheel(getattr(e, "precise_y", e.y), pygame.mouse.get_pos())
        elif e.type == pygame.MOUSEBUTTONDOWN and e.button == 1 and reload_rect.collidepoint(e.pos):
            pygame.quit()                                       # start the Lab again, with any code changes
            os.execv(sys.executable, [sys.executable] + ARGV)
        elif e.type == pygame.MOUSEBUTTONDOWN and e.button == 1:
            code.click(e.pos)
    poll()
    now = time.time()
    if now - state_check > 0.5:                                  # edits saved in any editor show up here
        state_check = now
        code.refresh(now)
    screen.fill((10, 18, 32))
    age = now - recv_at
    live = snap is not None and age < 1.5
    pygame.draw.rect(screen, (8, 14, 24), (0, 0, screen.get_width(), BAR))
    pygame.draw.line(screen, (60, 90, 120), (0, BAR - 1), (screen.get_width(), BAR - 1))
    screen.blit(font.render("ROV LAB", True, (255, 209, 102)), (14, 9))
    status = "connected to the simulator" if live else ("simulator stopped" if snap else "waiting for the simulator")
    screen.blit(small.render(status, True, (120, 235, 150) if live else (255, 209, 102)), (130, 11))
    warnings = ((snap or {}).get("script") or {}).get("warnings") or []   # cw_ flags vs the sim's props (rov/cwcheck.py)
    if warnings:
        msg = "  |  ".join(warnings)
        room = screen.get_width() - 40 - 70 - 16 - 360                    # between the status and the Reload button
        while len(msg) > 8 and small.size(msg)[0] > room:
            msg = msg[:-2]
        msg = msg if msg == "  |  ".join(warnings) else msg.rstrip() + "…"
        screen.blit(small.render(msg, True, (255, 120, 120)), (360, 11))
    pygame.draw.circle(screen, (120, 235, 150) if live else (150, 160, 178), (screen.get_width() - 20, BAR // 2), 6)
    reload_rect = pygame.Rect(screen.get_width() - 40 - 70, 6, 70, BAR - 12)
    pygame.draw.rect(screen, (30, 50, 78), reload_rect, border_radius=6)
    pygame.draw.rect(screen, (90, 130, 170), reload_rect, 1, border_radius=6)
    img = small.render("Reload", True, (235, 240, 250))
    screen.blit(img, (reload_rect.centerx - img.get_width() // 2, reload_rect.centery - img.get_height() // 2))
    chain_w = min(CHAIN_W, screen.get_width() - 400)
    area = pygame.Rect(screen.get_width() - chain_w, BAR, chain_w, screen.get_height() - BAR)
    code.draw(screen, pygame.Rect(0, BAR, screen.get_width() - chain_w, screen.get_height() - BAR), fonts, now)
    if snap is None:
        img = mono(20, True).render("Waiting for the simulator...", True, (225, 232, 245))
        screen.blit(img, (area.centerx - img.get_width() // 2, area.centery - 30))
        img = font.render("Start it in another window with ./run.sh", True, (150, 165, 190))
        screen.blit(img, (area.centerx - img.get_width() // 2, area.centery + 4))
    else:
        view = dict(snap)                                       # ages and the clock keep moving between snapshots
        view["t"] = snap["t"] + age
        view["buttons"] = {b: a + age for b, a in snap["buttons"].items()}
        script_lines = code.files[0].lines if code.files else []
        uses_max_joy = any(line.lstrip().startswith("def max_joy") for line in script_lines)   # the rewrite's rule
        draw_chain(screen, area, fonts, view, trace, uses_max_joy)
        if not live:
            veil = pygame.Surface(area.size, pygame.SRCALPHA)
            veil.fill((10, 18, 32, 170))
            screen.blit(veil, area.topleft)
            img = font.render("The simulator stopped sending", True, (255, 209, 102))
            screen.blit(img, (area.centerx - img.get_width() // 2, area.centery))
    pygame.display.flip()
    if args.shot and now - t_start >= args.seconds:
        pygame.image.save(screen, args.shot)
        pygame.quit()
        os._exit(0)
    if args.seconds and not args.shot and now - t_start >= args.seconds:
        pygame.quit()
        os._exit(0)
    clock.tick(30)
