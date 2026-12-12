# rov-sim

A simulator for the underwater robot. It runs the team's **unmodified** joystick script
(by default `controller/current_six_thruster_updated_test_4_15_2026.py`, a copy of the original), or any script you
name, such as `../updated_six_thrusters.py` in the folder above, against an emulated
Arduino and a physics model, shown in 3D.

```
./run.sh                     # live, with your joystick
./run.sh --demo              # scripted stick movements, no joystick
./run.sh --grab-demo         # scripted: grab a goalpost leg and carry it to the surface
./run.sh --demo --shot out.png --seconds 9      # headless screenshot
venv/bin/python -m unittest discover -s tests     # all the tests
```

## Quick start on a Mac
Double-click **`Start ROV Simulator.command`** in Finder. It starts the simulator on `../updated_six_thrusters.py` with
the Lab beside it, and the first time it sets up Python for you (about a minute, needs the internet). If macOS offers
to install the Command Line Tools, install them and double-click again. Closing the simulator window closes both.

## Setup on a Mac (by hand)
The Python that comes with macOS (`/usr/bin/python3`, 3.9) works. Once, in this folder:
```
python3 -m venv venv
venv/bin/pip install -r requirements.txt
```
Then run the simulator on the script you are working on, and the Lab in a second Terminal window (both from this
`rov-sim` folder):
```
./run.sh ../updated_six_thrusters.py
./lab.sh
```
(With no file named, `./run.sh` runs the team's original script in `controller/`.) Everything works on 3.9 except
the Lab's line highlighting, which needs Python 3.12 or newer (from python.org or Homebrew); without it the code
still shows, just without the lit lines. Plug the joystick in before or after starting: it is picked up either way.
Both windows have a **Reload** button that restarts that app with any code changes.

How it fits together: the script writes `"1550c"`-style commands to a fake `serial` module (`bridge/`), which feeds
`rov/arduino.py` (a re-implementation of the `.ino`, quirks included: 7 s start-up delay, 64-byte buffer, servo that only
goes to 0/180, debounced laser). `rov/physics.py` turns the six thruster pulses into motion. `sim_main.py` hooks
`pygame.event.get()` so the script's own loop drives the physics and the drawing.

## Views
The main view orbits the robot from outside. A **front camera** (bolted to the nose, tilted down so the claw is in view)
shows as an inset top-right.

| | |
|---|---|
| rotate | drag with the mouse, arrow keys, or the `<` `>` `^` `v` buttons (bottom right) |
| zoom | wheel / trackpad scroll, `+` `-` keys, or the `+` `-` buttons |
| `0` / reset button | back to the default view |
| `C` | show / hide the front-camera inset |
| `V` | swap: front camera as the main view, outside view in the inset |
| `F` | outside camera follows the robot's heading |

Other keys: `S` settings popup · `R` restart (robot, structures, clock) · `M` practice / game mode · `B` leaderboard · `H` how to drive ·  `L` laser. `Esc` only closes popups and panels; quit with the window's close button or Cmd+Q

## The Lab app (`./lab.sh`, a separate window)
Run `./run.sh` in one window and `./lab.sh` in another. The simulator sends the Lab a small snapshot about 20 times a second over UDP on localhost; the Lab only reads it, so it cannot change or slow the simulator, and it can be opened or closed at any time. Top to bottom it follows one stick push all the way to a thruster:
1. **Joystick**: what the pad reports (after the macOS remap), with the stick the script is actually acting on highlighted. The script only obeys the stick pushed furthest from centre, and this panel shows which one that is.
2. **Serial**: the latest command per letter the script wrote (`1400a`), how long ago, and how many went out in the last second.
3. **Arduino**: the pin and ESC pulse for each letter. Pins 5, 3, 7, 4 for a-d come from the repo's `current_six_thruster_test.ino`; e and f are commented out in that sketch, so pins 8 and 9 are a guess and shown with a `?`.
4. **Robot**: the thrusters from above with direction and force, each ringed in its propeller colour (CW blue, CCW orange). A red line in the Lab's top bar means the script's `cw_` flags disagree with the props (see below).

### The code panel and reloading
The left half of the Lab is split: the joystick script on top and the Arduino sketch (the `.ino` in the same folder) below, both with line numbers. While the script runs, the lines that execute light up: **blue** for an `if`/`elif` test that was evaluated, **gold** for a statement that ran, fading over a couple of seconds. Each pane scrolls to follow the branch that is acting on a stick (the mouse wheel over a pane turns that off; click its `follow` button to turn it back on). In the sketch a line flashes when a command for its letter arrives, and handlers that are commented out never flash. Line highlighting needs Python 3.12; on older Pythons the code still shows, just without the highlights.

**Edit the script in any editor and save it**: the simulator notices, starts the new version, and gives it a fresh Arduino (as a real board resets when the serial port is opened), robot and clock; the Lab shows "script restarted". A script that does not compile, or crashes, shows a red error line with its line number in the Lab and waits for the next save; it does not take the simulator down. `./run.sh --no-linetrace` turns the highlighting off (measured: it makes no difference to the script's loop speed).

## Thruster settings (`S`)
Top view, claw at the top = front. Click a thruster, then click a letter (or press a-f) to say which letter the Arduino
uses for it. **Prop: CW/CCW** sets its propeller (CW blue, CCW orange): spinning the same way, a CCW prop pushes water the
other way, and each prop is strongest in its own direction. **Wires swap** means the motor's wires are swapped, so it spins
the other way for the same pulse. Saved to `layout.json` (headless `--shot` runs never write it). A "slot" is one of the
six mounting places: four vertical (left/right x front/rear) and two horizontal underneath.

Confirmed on the robot: a left front CW, b right front CCW, e left rear CCW, f right rear CW, c under right CCW,
d under left CW (see `thrusterlayout.pdf` in the folder above).

If the running script has `cw_a` .. `cw_f` flags (the rewrite does), the simulator compares them with the props and shows
a red box for any that disagree. It never copies them: the props are the hardware, the flags are what the code believes.

## Grabbing
PVC tubing structures sit on the pool floor, sink slowly, and are pushed by the robot. The claw's two fingers are solid:
they cannot pass through a pipe, and a pipe they touch is shoved aside. A pipe is **held only when it is pinched between
both fingers** (the jaws stop at the pipe's width, about 17% open); closing on nothing, or on a pipe beside the claw,
holds nothing. Opening the claw clearly wider than the pipe lets go. A pipe lying along the jaws' closing direction
(for example a crossbar when you face the structure head on) cannot be pinched; approach so a vertical leg or a bar
running away from you sits between the fingers.

A held object's weight pulls the robot nose-down. Lifting a held object to within 30 cm of the surface scores a point
and it respawns, with confetti. `CONFETTI_MODE` in `rov/config.py` picks the style: `"frame"` bursts across the whole window, `"cannon"` fires a 3D burst up from the surface above the robot. A grip is rigid: there is no slipping, and no limit on how hard you can yank.

## Practice and game modes
The header bar across the top has a **Practice | Game** switch (`M`), **Restart** (`R`), **Leaderboard** (`B`), **Settings** (`S`) and **How to drive** (`H`: a controller diagram of what each stick, trigger and button does); switching mode or restarting gives a fresh start. The clock and score sit in the middle of the header. The sim opens in **practice**: no clock, nothing saved,
structures respawn after you bring them up, confetti every time. **Game** mode is the timed run below.

## The game
Bring any **3 of the 6 structures** (your choice) to the surface as fast as you can. The clock starts the moment you first push a thruster
(after the Arduino arms), and stops when the fifth reaches the surface; a structure you bring up is gone for good.
A time in the top 10 lets you type a name (Enter saves, Esc skips); scores are saved automatically in `leaderboard.json` (git-ignored, so it stays on this machine).
`R` starts a new run, `B` shows the leaderboard. Demo and headless runs never write the leaderboard.

## Everything is a guess until calibrated
`rov/config.py` holds all the numbers (thrust, drag, mass, righting moment, geometry). The thruster positions and
props are confirmed; how each motor is wired is not, so a pulse above 1500 = up / forward on a CW prop is the default.
Use **Wires swap** in the settings popup for any motor found to be wired the other way.

## Controllers: Logitech and Xbox
`rov/controller_map.py` renumbers the **Logitech Dual Action**'s macOS axes to what the script expects (left stick 0, 1; right stick 2, 3; triggers 4, 5). The remap is chosen per pad from its name: a pad with "Logitech" in its name gets it, **anything else (an Xbox One/Series pad, for instance) gets none**, because those already number their axes the way the script expects. The HUD shows `pad: <name>` and `axis remap: on/off` so you can see which applied. `./run.sh --remap-logitech` forces the Logitech table for a pad with another name, and `--no-remap` turns remapping off.

Untested on a real Xbox pad. One likely difference: the script's laser is **button 10**, which an Xbox pad may not have on macOS (the `L` key sends the same command). The two trigger axes were swapped on 2026-12-04 because the claw came out reversed; which physical trigger the real robot treats as "open" is still not confirmed.

If the Logitech's left stick seems dead, press its MODE button: with the light on, the stick reports as a D-pad (hat) instead. `input.log` and the on-screen "CONTROLLER INPUT" panel show the raw events.
