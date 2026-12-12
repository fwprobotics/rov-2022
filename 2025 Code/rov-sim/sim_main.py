"""ROV simulator launcher.

Runs the (unmodified, forked) joystick script inside this process. The script's serial output goes to an
emulated Arduino -> physics -> 3D view. We hook pygame.event.get(), which the script calls on every loop
iteration, to step the physics and draw frames, so everything shares one window and one thread.

  ./run.sh                 live, with your joystick
  ./run.sh --demo          scripted stick movements instead of a joystick
  ./run.sh --demo --shot out.png --seconds 9   headless: save a screenshot and exit
"""
import argparse
import os
import sys
import time

HERE = os.path.dirname(os.path.abspath(__file__))
ARGV = [os.path.abspath(sys.argv[0])] + sys.argv[1:]   # kept for Reload: sys.argv is handed to the team's script later
DEFAULT_SCRIPT = os.path.join(HERE, "controller", "current_six_thruster_updated_test_4_15_2026.py")

ap = argparse.ArgumentParser()
ap.add_argument("script", nargs="?", default=DEFAULT_SCRIPT)
ap.add_argument("--demo", action="store_true", help="inject scripted joystick events")
ap.add_argument("--shot", help="save a screenshot to this path then exit (headless)")
ap.add_argument("--seconds", type=float, default=0, help="exit after this many seconds")
ap.add_argument("--no-arm", action="store_true", help="skip the Arduino's 7 s start-up delay")
ap.add_argument("--no-remap", action="store_true", help="never remap axes (the pad already numbers them as the script expects)")
ap.add_argument("--remap-logitech", action="store_true", help="remap axes as for the Logitech whatever the pad is called")
ap.add_argument("--replay", help="replay joystick events from an input.log file (headless analysis)")
ap.add_argument("--from", dest="t_from", type=float, default=0.0, help="replay window start (log seconds)")
ap.add_argument("--to", dest="t_to", type=float, default=1e9, help="replay window end (log seconds)")
ap.add_argument("--grab-demo", action="store_true", help="scripted run: grab a goalpost leg and carry it to the surface")
ap.add_argument("--no-pip", action="store_true", help="start with the front-camera inset hidden")
ap.add_argument("--swap", action="store_true", help="start with the front camera as the main view")
ap.add_argument("--open-settings", action="store_true", help="start with the settings popup open")
ap.add_argument("--no-linetrace", action="store_true", help="do not record which script lines run (the Lab's highlighting)")
ap.add_argument("--lab-port", type=int, default=None, help="UDP port the Lab app listens on (default: the usual one)")
ap.add_argument("--commands-out", help="write every serial command the Arduino received to this file")
args = ap.parse_args()

if args.shot:
    os.environ["SDL_VIDEODRIVER"] = "dummy"
os.environ["SDL_JOYSTICK_ALLOW_BACKGROUND_EVENTS"] = "1"

sys.path.insert(0, HERE)
sys.path.insert(0, os.path.join(HERE, "bridge"))   # fake `serial` module

import pygame  # noqa: E402

from rov import controller_map, cwcheck, model, render  # noqa: E402
from rov.arduino import ArduinoEmu  # noqa: E402
from rov import config as _C  # noqa: E402
from rov.confetti import Confetti, FrameConfetti  # noqa: E402
from rov import telemetry as _telemetry  # noqa: E402
from rov.linetrace import LineTrace  # noqa: E402
from rov.scriptrun import ScriptRunner  # noqa: E402
from rov.telemetry import Publisher  # noqa: E402
from rov.bridge import bridge  # noqa: E402
from rov.game import Game, Leaderboard  # noqa: E402
from rov.help_ui import draw_help, draw_intro, is_driving_input  # noqa: E402
from rov.layout import DEFAULT_PATH, Layout  # noqa: E402
from rov.objects import World  # noqa: E402
from rov.physics import Rov  # noqa: E402
from rov.settings_ui import SettingsUI  # noqa: E402

pygame.init()
screen = pygame.display.set_mode((1200, 760), pygame.RESIZABLE)
pygame.display.set_caption("ROV simulator")
pygame.joystick.init()
deadline = time.time() + 3
while pygame.joystick.get_count() == 0 and time.time() < deadline and not args.demo:
    pygame.event.pump()
    time.sleep(0.1)
n_joy = pygame.joystick.get_count()
# Open the pads here (the script opens them too: same device). The axis renumbering is chosen per pad from its name:
# the Logitech needs it on macOS, an Xbox-style pad must not get it.
joys = [pygame.joystick.Joystick(i) for i in range(n_joy)]
AXIS_MAPS = {j.get_instance_id(): controller_map.axis_map_for(j.get_name(), args.remap_logitech, args.no_remap) for j in joys}
PAD_NAME = joys[0].get_name() if joys else "none"

font = pygame.font.SysFont("menlo,monaco,courier", 15)
small = pygame.font.SysFont("menlo,monaco,courier", 13)
big = pygame.font.SysFont("menlo,monaco,courier", 26, bold=True)
huge = pygame.font.SysFont("menlo,monaco,courier", 32, bold=True)
label_font = pygame.font.SysFont("menlo,monaco,courier", 17, bold=True)

t_start = time.time()
ard = ArduinoEmu(t_start, arm_delay=0 if args.no_arm else None)
bridge.arduino = ard
layout = Layout(None if args.shot else DEFAULT_PATH)   # headless test runs never touch your saved layout
model.apply_layout(layout)
ui = SettingsUI(layout)
ui.open = args.open_settings
world = World(respawn=True)   # all six structures; game mode turns respawn off so a retrieved one is gone for good
# demos and headless runs never touch the real leaderboard
board = Leaderboard(None if (args.shot or args.demo or args.seconds) else os.path.join(HERE, "leaderboard.json"))
game = Game(board)
FRAME_FX = _C.CONFETTI_MODE == "frame"
confetti = FrameConfetti() if FRAME_FX else Confetti()
world_fx = None if FRAME_FX else confetti        # the 3D cannon is drawn inside each view; the frame burst over the whole window
rov = Rov()
cam = render.Camera()
fcam = render.FrontCamera()
state = {"last": t_start, "last_draw": 0.0, "dragging": False, "game_buttons": [], "help": False, "intro": False,
         "pip": not args.no_pip, "swap": args.swap, "view_buttons": [],
         "axes": {}, "buttons": {}}
# what the separate Lab app watches (joystick -> serial -> Arduino -> robot); headless runs and tests stay silent
telemetry = Publisher(port=args.lab_port or _telemetry.PORT, enabled=bool(args.lab_port) or not (args.shot or args.seconds))
linetrace = LineTrace()
# runs the team's script, and runs it again (fresh Arduino, robot and clock) whenever the file is saved
runner = ScriptRunner(args.script, None if args.no_linetrace else linetrace)
PIP_W, PIP_H = 380, 285
DRAW_EVERY = 1 / 20   # drawing blocks the script's loop (~35-55 ms a frame), so draw at 20 fps and let the loop spin between
HUD_W = 290
HDR = Game.HEADER_H     # the header bar across the top; everything else is drawn below it


def game_action(action):
    """Shared by the keys (M R B S) and the header buttons: switch mode, restart, leaderboard, settings."""
    if game.naming:
        return                                                  # busy typing a name for the leaderboard
    if action == "mode":
        action = "game" if game.mode == "practice" else "practice"     # the M key just flips it
    if action in ("practice", "game"):
        if game.mode != action:                                 # clicking the lit half does nothing
            game.toggle_mode()                                  # either way a fresh start
            state["intro"] = game.mode == "game"                # game mode greets you with brief instructions
            world.respawn = game.mode == "practice"
            rov.reset()
            world.reset()
    elif action == "settings":
        ui.toggle()
    elif action == "help":
        state["help"] = not state["help"]
    elif action == "restart":
        rov.reset()
        world.reset()
        game.reset()
    elif action == "reload":                                    # start the whole app again, with any code changes
        pygame.quit()
        os.execv(sys.executable, [sys.executable] + ARGV)
    elif action == "board" and game.state != "finished":
        game.show_board = not game.show_board


def view_action(action):
    if action == "zoom_in":
        cam.zoom(0.8)
    elif action == "zoom_out":
        cam.zoom(1.25)
    elif action == "rot_left":
        cam.rotate(0.25, 0.0)
    elif action == "rot_right":
        cam.rotate(-0.25, 0.0)
    elif action == "tilt_up":
        cam.rotate(0.0, 0.15)
    elif action == "tilt_down":
        cam.rotate(0.0, -0.15)
    elif action == "reset_view":
        cam.reset()


def draw_views(now):
    """Main view + optional inset. The inset shows whichever camera the main view does not."""
    sw, sh = screen.get_size()
    area = pygame.Rect(0, HDR, sw, sh - HDR)                    # below the header
    front_main = state["swap"]
    if front_main:                                              # robot camera fills the area beside the HUD panel
        main_rect = pygame.Rect(HUD_W, HDR, sw - HUD_W, sh - HDR)
        view = pygame.Surface(main_rect.size)
        render.draw_world(view, fcam, rov, ard, world, None, front=True, fx=world_fx)
        screen.blit(view, main_rect.topleft)
        render.draw_crosshair(screen, main_rect)
        render.draw_frame(screen, main_rect.inflate(-6, -6), "FRONT CAMERA", small)
    else:
        render.draw_world(screen.subsurface(area), cam, rov, ard, world, label_font, fx=world_fx)
    if state["pip"]:
        # The inset is redrawn only 10 times a second and reused in between. Drawing runs inside the script's own
        # event loop, so every extra millisecond of rendering slows how often the script sees the joystick, and
        # the script's one-command-per-50-ms throttle is sensitive to that (it changes which thruster commands
        # get sent). Keeping the loop as fast as it was before the inset existed matters more than inset smoothness.
        prect = pygame.Rect(sw - PIP_W - 16, HDR + 12, PIP_W, PIP_H)
        key = (front_main, prect.size)
        if state.get("pip_key") != key or now - state.get("pip_t", 0.0) > 0.1:
            view = pygame.Surface(prect.size)
            if front_main:
                cam.cx_frac = 0.5
                render.draw_world(view, cam, rov, ard, world, None, fx=world_fx)
                cam.cx_frac = 0.58
            else:
                render.draw_world(view, fcam, rov, ard, world, None, front=True, fx=world_fx)
            state.update(pip_surf=view, pip_key=key, pip_t=now)
        screen.blit(state["pip_surf"], prect.topleft)
        if not front_main:
            render.draw_crosshair(screen, prect)
        render.draw_frame(screen, prect, "OUTSIDE VIEW (V swap, C hide)" if front_main else "FRONT CAMERA (V swap, C hide)", small)
    total = 28 * 6 + 56 + 4 * 6
    state["view_buttons"] = render.draw_view_buttons(screen, small, (sw - total - 16, sh - 42))


# Scripted stick input in the SCRIPT's own axis layout (injected after remapping).
def _stick(t0, t1, axis, value):
    """Events like a real stick: ramp up over 0.5 s, then tiny jitter every 40 ms, then back to centre."""
    ev, t, k = [], t0, 0
    while t < t1:
        v = value * min(1.0, (t - t0) / 0.5) + (0.01 if k % 2 else -0.01)
        ev.append((t, "axis", axis, v))
        t, k = t + 0.04, k + 1
    ev.append((t1, "axis", axis, 0.0))
    return ev


DEMO = sorted(
    [(0.3, "button", 0, None)]                  # full stop button
    + _stick(1.0, 3.0, 3, -0.9)                 # heave: right stick y (y_position), up
    + _stick(3.5, 6.0, 2, 0.9)                  # forward: x_position
    + _stick(6.5, 9.0, 0, 0.8)                  # yaw: left stick x
    + _stick(9.5, 11.5, 1, -0.8)                # "pitch": left stick y
    + [(12.0, "axis", 5, 1.0), (13.0, "axis", 4, 1.0)],   # claw close, then open
    key=lambda e: e[0])
demo_i = [0]

REPLAY = []
if args.replay:
    import re
    pat = re.compile(r"([\d.]+)s\s+axis \d+: ([+-][\d.]+)\s+-> script axis (\d+)")
    for line in open(args.replay):
        m = pat.search(line)
        if m and args.t_from <= float(m.group(1)) <= args.t_to:
            REPLAY.append((float(m.group(1)) - args.t_from, "axis", int(m.group(3)), float(m.group(2))))
    DEMO, args.demo = REPLAY, True      # reuse the scripted-event injector
    print(f"replaying {len(REPLAY)} logged axis events")


if args.grab_demo:
    import numpy as np
    from rov import config as C
    post = next(o for o in world.objects if o.name == "goalpost")          # grab one vertical leg, 0.2 m off the floor
    leg = post.p + post.R @ np.array([-0.15, 0.0, 0.2])
    rov.p = leg - np.array([0.0, C.L / 2 + 0.17, 0.0])                      # leg midway along the jaw pads
    DEMO = sorted([(0.3, "button", 0, None), (0.6, "axis", 4, 1.0),        # stop, then claw OPEN
                   (1.6, "axis", 5, 1.0)]                                   # claw CLOSE on the tee
                  + _stick(2.6, 10.0, 3, -0.9), key=lambda e: e[0])         # right stick up: rise
    args.demo = True


def dump_commands():
    if args.commands_out:
        with open(args.commands_out, "w") as fh:
            for t, s in ard.history:
                fh.write(f"{t:8.3f} {s}\n")


def synth(kind, idx, val):
    if kind == "axis":
        return pygame.event.Event(pygame.JOYAXISMOTION, joy=0, instance_id=0, axis=idx, value=val)
    return pygame.event.Event(pygame.JOYBUTTONDOWN, joy=0, instance_id=0, button=idx)


real_get = pygame.event.get
INPUT_LOG = os.path.join(HERE, "input.log")
open(INPUT_LOG, "w").close()


def log_input(e):
    """Raw (pre-remap) joystick events -> on-screen monitor + input.log, to debug controller mapping."""
    if e.type == pygame.JOYAXISMOTION:
        msg = f"axis {e.axis}: {e.value:+.2f}"
        mapped = AXIS_MAPS.get(getattr(e, "instance_id", 0), {}).get(e.axis, e.axis)
        msg_file = f"{msg}  -> script axis {mapped}"
    elif e.type == pygame.JOYBUTTONDOWN:
        msg = msg_file = f"button {e.button} down"
    elif e.type == pygame.JOYBUTTONUP:
        msg = msg_file = f"button {e.button} up"
    else:
        msg = msg_file = f"hat {e.value}"
    render.INPUT_EVENTS.append(msg)
    with open(INPUT_LOG, "a") as fh:
        fh.write(f"{time.time() - t_start:8.2f}s  {msg_file}\n")



def pad_added(device_index):
    """A pad was plugged in (pygame also announces the ones that were there at startup). Open it so it sends events,
    and pick its axis renumbering, the same as at startup. The script never sees this event."""
    global n_joy, PAD_NAME
    j = pygame.joystick.Joystick(device_index)
    if j.get_instance_id() in AXIS_MAPS:
        return                                       # already open
    joys.append(j)                                   # keep a reference: a Joystick that is garbage collected closes
    AXIS_MAPS[j.get_instance_id()] = controller_map.axis_map_for(j.get_name(), args.remap_logitech, args.no_remap)
    n_joy, PAD_NAME = pygame.joystick.get_count(), j.get_name()


def pad_removed(instance_id):
    """A pad was unplugged. The script keeps its last stick values (as it would on the real robot)."""
    global n_joy, PAD_NAME
    AXIS_MAPS.pop(instance_id, None)
    joys[:] = [j for j in joys if j.get_instance_id() != instance_id]
    n_joy, PAD_NAME = pygame.joystick.get_count(), (joys[0].get_name() if joys else "none")


def draw_cw_warnings(lines):
    """The script's cw_ flags disagree with the simulated props (rov/cwcheck.py): a red box at the top of the view."""
    if not lines:
        return
    lines = ["cw_ flags in the script don't match the props (Settings, S):"] + lines
    w = max(small.size(s)[0] for s in lines) + 20
    box = pygame.Rect(HUD_W + 10, HDR + 10, w, 10 + 17 * len(lines))
    pygame.draw.rect(screen, (70, 20, 24), box, border_radius=6)
    pygame.draw.rect(screen, (255, 120, 120), box, 1, border_radius=6)
    for i, s in enumerate(lines):
        screen.blit(small.render(s, True, (255, 200, 200) if i else (255, 140, 140)), (box.x + 10, box.y + 6 + 17 * i))


def tick():
    now = time.time()
    state["passes"] = state.get("passes", 0) + 1                 # one pass = one trip round the script's own loop
    if now - state.get("rate_t", now) >= 1.0:
        state["loop_hz"] = state["passes"] / (now - state["rate_t"])
        state["passes"], state["rate_t"] = 0, now
    state.setdefault("rate_t", now)
    dt = min(now - state["last"], 0.05)
    state["last"] = now
    ard.update(now, dt)
    held_keys = pygame.key.get_pressed()
    if not ui.open:                                              # held keys give smooth rotate / zoom
        down = lambda *ks: sum(1 for k_ in ks if held_keys[k_])
        cam.rotate((down(pygame.K_LEFT) - down(pygame.K_RIGHT)) * 1.6 * dt, (down(pygame.K_UP) - down(pygame.K_DOWN)) * 1.0 * dt)
        cam.zoom(0.1 ** (dt * (down(pygame.K_EQUALS, pygame.K_PLUS, pygame.K_KP_PLUS) - down(pygame.K_MINUS, pygame.K_KP_MINUS))))
    world.step(dt, rov, ard)
    rov.step(dt, ard.pulses, world.external_load(rov))
    game.update(now, world, ard.pulses, ard.armed(now))
    confetti.size = screen.get_size()
    confetti.watch(world, (rov.p[0], rov.p[1], 0.0))                # a retrieval sets it off
    confetti.step(dt)
    if now - state["last_draw"] >= DRAW_EVERY:
        state["last_draw"] = now
        fonts = (huge, big, font, small)
        draw_views(now)
        extra = [f"joysticks: {n_joy}" + (" (demo)" if args.demo else ""),
                 f"pad: {PAD_NAME[:24]}", f"axis remap: {'on' if any(AXIS_MAPS.values()) else 'off'}",
                 f"script loop: {state.get('loop_hz', 0):4.0f} Hz"]
        render.draw_hud(screen, font, small, rov, ard, now, extra, world, top=HDR)
        game.draw(screen, fonts, HUD_W, HDR, now)
        if state["help"]:
            draw_help(screen, pygame.Rect(HUD_W, HDR, screen.get_width() - HUD_W, screen.get_height() - HDR), fonts)
        if state["intro"] and not state["help"]:
            draw_intro(screen, pygame.Rect(HUD_W, HDR, screen.get_width() - HUD_W, screen.get_height() - HDR), fonts)
        state["game_buttons"] = game.draw_header(screen, now, fonts, world.retrieved, ui.open, state["help"])
        draw_cw_warnings(cwcheck.mismatches(runner.namespace, model.THRUSTERS))
        if FRAME_FX:
            confetti.draw(screen)
        ui.draw(screen, font, small, big)
        pygame.display.flip()
    if telemetry.due(now):
        telemetry.send(now, ard, rov, model.THRUSTERS, state["axes"], state["buttons"],
                       script=dict(path=os.path.abspath(args.script), error=runner.error, run=runner.runs, traced=linetrace.enabled,
                                   warnings=cwcheck.mismatches(runner.namespace, model.THRUSTERS)),
                       lines=linetrace.recent(now) if linetrace.enabled else None)
    if args.shot and now - t_start >= args.seconds:
        pygame.image.save(screen, args.shot)
        dump_commands()
        pygame.quit()
        os._exit(0)
    if args.seconds and not args.shot and now - t_start >= args.seconds:
        print(f"script loop: {state.get('loop_hz', 0):.0f} Hz (last second)", flush=True)
        dump_commands()
        pygame.quit()
        os._exit(0)


def patched_get(*a, **k):
    tick()
    runner.poll()                                    # the script file was saved: unwinds the script so it restarts
    out = []
    for e in real_get(*a, **k):
        if e.type == pygame.KEYDOWN and game.naming:
            game.key(e)                    # typing a name for the leaderboard (Esc skips saving)
        elif e.type == pygame.KEYDOWN and ui.open:
            ui.key(e.key)                  # settings popup swallows keys (Esc closes it)
        elif e.type == pygame.KEYDOWN and e.key == pygame.K_ESCAPE and (state["help"] or state["intro"] or game.show_board):
            state["help"] = state["intro"] = game.show_board = False     # Esc only ever closes things; it never quits the app
        elif e.type == pygame.QUIT:                      # the window close button / Cmd+Q are the only ways out
            pygame.quit()
            os._exit(0)
        elif e.type == pygame.KEYDOWN:
            if e.key in (pygame.K_BACKSPACE, pygame.K_DELETE) and e.mod & pygame.KMOD_CTRL and e.mod & pygame.KMOD_SHIFT:
                game.secret_reset(time.time())             # the hidden leaderboard wipe (see Game.secret_reset)
            elif e.key == pygame.K_h:
                game_action("help")
            elif e.key == pygame.K_s:
                game_action("settings")
            elif e.key == pygame.K_r:
                game_action("restart")
            elif e.key == pygame.K_m:
                game_action("mode")
            elif e.key == pygame.K_b:
                game_action("board")
            elif e.key == pygame.K_f:
                cam.follow = not cam.follow
            elif e.key == pygame.K_c:
                state["pip"] = not state["pip"]
            elif e.key == pygame.K_v:
                state["swap"] = not state["swap"]
            elif e.key == pygame.K_0:
                cam.reset()
            elif e.key == pygame.K_l:
                out.append(synth("button", 10, None))
        elif e.type == pygame.MOUSEBUTTONDOWN and e.button == 1 and ui.open:
            ui.click(e.pos)
        elif e.type == pygame.MOUSEBUTTONDOWN and e.button == 1 and any(r.collidepoint(e.pos) for r, _ in state["game_buttons"]):
            game_action(next(a for r, a in state["game_buttons"] if r.collidepoint(e.pos)))
        elif e.type == pygame.MOUSEBUTTONDOWN and e.button == 1 and (state["help"] or state["intro"] or game.show_board):
            state["help"] = state["intro"] = game.show_board = False     # a click anywhere else closes whatever is open
        elif e.type == pygame.MOUSEBUTTONDOWN and e.button == 1 and any(r.collidepoint(e.pos) for r, _ in state["view_buttons"]):
            view_action(next(a for r, a in state["view_buttons"] if r.collidepoint(e.pos)))
        elif e.type == pygame.MOUSEBUTTONDOWN and e.button == 1:
            state["dragging"] = True
        elif e.type == pygame.MOUSEBUTTONUP and e.button == 1:
            state["dragging"] = False
        elif e.type == pygame.MOUSEMOTION and state["dragging"]:
            cam.rotate(-e.rel[0] * 0.01, e.rel[1] * 0.01)
        elif e.type == pygame.MOUSEWHEEL:
            cam.zoom(0.9 ** getattr(e, "precise_y", e.y))          # trackpads report fractional scroll
        elif e.type == pygame.JOYDEVICEADDED:
            pad_added(e.device_index)
        elif e.type == pygame.JOYDEVICEREMOVED:
            pad_removed(e.instance_id)
        elif e.type in (pygame.JOYAXISMOTION, pygame.JOYBUTTONDOWN, pygame.JOYBUTTONUP, pygame.JOYHATMOTION):
            log_input(e)
            if e.type == pygame.JOYAXISMOTION and AXIS_MAPS.get(getattr(e, "instance_id", 0)):
                d = dict(e.dict)
                d["axis"] = AXIS_MAPS[getattr(e, "instance_id", 0)].get(d["axis"], d["axis"])
                e = pygame.event.Event(e.type, d)
            if state["intro"] and (e.type == pygame.JOYBUTTONDOWN or (e.type == pygame.JOYHATMOTION and e.value != (0, 0))
                                   or (e.type == pygame.JOYAXISMOTION and is_driving_input(e.axis, e.value))):
                state["intro"] = False                      # the first real joystick motion sends the instructions away
            out.append(e)
    if args.demo:
        t = time.time() - t_start
        while demo_i[0] < len(DEMO) and DEMO[demo_i[0]][0] <= t:
            out.append(synth(*DEMO[demo_i[0]][1:]))
            demo_i[0] += 1
    for e in out:                                        # what the script is about to see: the Lab app shows exactly this
        if e.type == pygame.JOYAXISMOTION:
            state["axes"][e.axis] = e.value
        elif e.type == pygame.JOYBUTTONDOWN:
            state["buttons"][e.button] = time.time()
    time.sleep(0.002)  # the script's loop is a busy-wait; don't burn a whole core
    return out


def on_script_start(n):
    """A new run of the script. Opening the serial port resets a real Arduino, so a reload starts everything fresh."""
    global ard
    if n > 1:
        ard = ArduinoEmu(time.time(), arm_delay=0 if args.no_arm else None)
        bridge.arduino = ard
        telemetry.cmd_index = 0                      # the new Arduino has a new command history
        rov.reset()
        world.reset()
        game.reset()


pygame.event.get = patched_get
sys.argv = [args.script]
runner.run(idle=lambda: pygame.event.get(), on_start=on_script_start)
