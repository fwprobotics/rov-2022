"""All tunables for the ROV simulator in one place.

SI units. Body frame: x = right, y = forward (nose), z = up.
World frame: z = up, surface at z = 0, depth = -z.

Almost every number here is a GUESS to be calibrated against the real robot.
Things marked [ASSUMED] are layout questions still to be confirmed with Hisham.
"""

# ---- robot geometry (metres) -------------------------------------------------
W, L, H = 0.40, 0.60, 0.25          # frame width / length / height
TUBE_R = 0.065                       # electronics tube radius
TUBE_LEN = 0.54
TUBE_X = 0.09                        # tubes at x = +/- TUBE_X, lying along y, on top of the frame
TUBE_Z = H / 2 + 0.07

# Under-hull horizontal thrusters: c on the LEFT, d on the RIGHT.   [ASSUMED]
HORIZ_X = 0.09
HORIZ_Z = -H / 2 + 0.03

# Pulse > 1500 pushes the robot UP on the vertical thrusters / FORWARD on c,d. [ASSUMED]
VERTICAL_POSITIVE_IS_UP = True
HORIZ_POSITIVE_IS_FORWARD = True

# ---- thrusters / ESC ---------------------------------------------------------
PULSE_STOP = 1500
PULSE_DEADBAND = 25                  # +/- microseconds around 1500 that do nothing
PULSE_MAX_DELTA = 400                # ESC saturates at 1100 / 1900
F_MAX = 36.0                         # N at full forward (about 3.7 kgf, T200-class)
REVERSE_RATIO = 0.75                 # reverse thrust is weaker than forward
THRUSTER_LAG = 0.12                  # s, first-order lag from command to thrust

# ---- rigid body --------------------------------------------------------------
MASS = 10.0                          # kg
ADDED_MASS_FACTOR = 1.5              # water carried along with the hull
# linear drag (N per m/s) and quadratic drag (N per (m/s)^2) along body x, y, z
DRAG_LIN = (10.0, 10.0, 10.0)
DRAG_QUAD = (80.0, 55.0, 130.0)
ANG_DRAG_LIN = (2.0, 1.0, 1.0)       # about x (pitch), y (roll), z (yaw)
ANG_DRAG_QUAD = (3.0, 3.0, 2.0)
RIGHTING = 5.0                       # N*m per radian: centre of buoyancy above centre of gravity
NET_BUOYANCY = 0.0                   # N, +up. 0 = neutrally buoyant

# ---- pool --------------------------------------------------------------------
POOL_X, POOL_Y, POOL_DEPTH = 4.0, 6.0, 2.0
START_DEPTH = 0.6

# ---- grabbable objects (PVC tubing structures) -------------------------------
OBJECT_SINK_SPEED = 0.08             # m/s: PVC with air/water inside sinks slowly
OBJECT_WEIGHT_N = 1.5                # net downward pull on the robot while an object is held
# Claw: two finger plates. A pipe is held only when it is squeezed between BOTH jaws (see rov/claw.py);
# the jaws cannot close past a pipe, and cannot pass through one.
JAW_R = 0.008                        # jaw finger half-thickness (m)
JAW_H = 0.03                         # jaw finger half-height (m): plates are 6 cm tall
JAW_TOUCH = 0.0015                   # contact tolerance (m): "touching" = this close to penetrating
JAW_RELEASE_MARGIN = 0.08            # openness (0..1) the claw must open beyond its grip width to let go
CAM_POS = (0.0, L / 2 + 0.03, 0.12)  # front camera, body frame: on top at the front, above the claw body
CAM_PITCH_DEG = -14.0                # tilted down so the jaws are in view
RETRIEVE_Z = -0.30                   # a held object whose HIGHEST point rises above this (z, m) counts as retrieved.
                                     # 30 cm, not less: the held weight tips the robot nose-down ~7 deg, which drops
                                     # the claw ~6 cm below the robot's own level even at its shallowest (-0.15 m)
RESPAWN_S = 2.0
CONFETTI_MODE = "frame"              # "frame": the whole window bursts with confetti; "cannon": 3D burst above the robot
PIPE_R = 0.016                       # ~1 inch PVC

# ---- Arduino emulation -------------------------------------------------------
ARM_DELAY = 7.0                      # the sketch does delay(7000) in setup()
SERIAL_BUF = 64                      # Arduino hardware serial buffer (bytes)
SERVO_SPEED_DEG_S = 400.0
EF_ENABLED = True                    # committed .ino only handles a-d; the "six thruster" robot needs e,f
LASER_DEBOUNCE = 0.5
