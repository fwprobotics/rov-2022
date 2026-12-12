"""Confetti cannon: fires from the water surface above the robot when it brings an object up.

Each piece is a small round paper dot in the world. Above the surface it flies ballistically with air drag, and
spins (flutters) as it falls, which makes it flash brighter and darker as it turns face-on and edge-on to the camera.
Pieces that land on the water float there until they expire.
"""
import numpy as np
import pygame

PALETTE = [(255, 82, 82), (255, 190, 50), (255, 240, 90), (90, 220, 120), (70, 190, 255), (150, 110, 255), (255, 120, 210)]
GRAVITY = 3.0                  # m/s^2: paper falls slowly, so gentler than real gravity reads better on screen
LIFETIME = 3.0                 # s, per piece, counted from when it leaves the cannon
RADIUS = 0.014                 # radius of a round piece (m)
FADE = 0.9                     # s: pieces dissolve over the last stretch of their life


class Confetti:
    def __init__(self, count=260, seed=None):
        self.count = count
        self.rng = np.random.default_rng(seed)
        self.seen = 0                       # retrievals already celebrated
        self._clear()

    def _clear(self):
        self.pos = np.zeros((0, 3))
        self.vel = np.zeros((0, 3))
        self.age = np.zeros(0)              # negative = still waiting inside the cannon
        self.drag = np.zeros(0)
        self.flutter = np.zeros((0, 3))     # per piece: start angle, spin rate, heading of the tilt axis
        self.color = np.zeros((0, 3), dtype=int)

    def __len__(self):
        return len(self.age)

    def burst(self, origin):
        """Fire a cone of confetti straight up from `origin` (world metres)."""
        n, rng = self.count, self.rng
        tilt = np.abs(rng.normal(0.0, 0.32, n)).clip(0, 0.7)             # angle off vertical (rad)
        around = rng.uniform(0, 2 * np.pi, n)
        speed = rng.uniform(4.0, 7.5, n)
        vel = np.stack([np.sin(tilt) * np.cos(around), np.sin(tilt) * np.sin(around), np.cos(tilt)], axis=1) * speed[:, None]
        self.pos = np.vstack([self.pos, np.tile(np.asarray(origin, dtype=float), (n, 1))])
        self.vel = np.vstack([self.vel, vel])
        self.age = np.concatenate([self.age, -rng.uniform(0.0, 0.25, n)])           # staggered "pop"
        self.drag = np.concatenate([self.drag, rng.uniform(1.0, 3.0, n)])
        self.flutter = np.vstack([self.flutter, np.stack(
            [rng.uniform(0, 2 * np.pi, n), rng.uniform(4, 14, n) * rng.choice([-1, 1], n), rng.uniform(0, 2 * np.pi, n)], axis=1)])
        self.color = np.vstack([self.color, np.array(PALETTE)[rng.integers(0, len(PALETTE), n)]])

    def watch(self, world, origin):
        """Fire when the world's retrieved count has gone up since we last looked."""
        if world.retrieved > self.seen:
            self.burst(origin)
        self.seen = world.retrieved

    def step(self, dt):
        if not len(self):
            return
        self.age += dt
        live = self.age > 0
        v = self.vel
        speed = np.linalg.norm(v, axis=1, keepdims=True)
        in_air = ((self.pos[:, 2] > 0) | (v[:, 2] > 0)) & live      # on the water and not rising = floating
        acc = -self.drag[:, None] * speed * v                              # quadratic air drag
        acc[:, 2] -= GRAVITY
        acc[:, :2] += self.rng.normal(0.0, 0.8, (len(self), 2))            # tumbling jitter
        v[in_air] += acc[in_air] * dt
        self.pos[in_air] += v[in_air] * dt
        landed = live & (self.pos[:, 2] <= 0) & (v[:, 2] <= 0)                              # touched the water: float there
        self.pos[landed, 2] = 0.0
        v[landed] = 0.0
        keep = self.age < LIFETIME
        if not keep.all():
            for name in ("pos", "vel", "age", "drag", "flutter", "color"):
                setattr(self, name, getattr(self, name)[keep])

    def draw(self, surf, cam):
        """Draw every live piece as a round dot, far ones first. Fading is real transparency, so pieces dissolve
        into the water instead of darkening. `cam` has been set up for this frame."""
        live = np.flatnonzero(self.age > 0) if len(self) else []
        if len(live) == 0:
            return
        c = self.pos[live]
        d = c - cam.eye
        depth = d @ cam.f
        theta = self.flutter[live, 0] + self.flutter[live, 1] * self.age[live]
        shine = 0.75 + 0.25 * np.abs(np.cos(theta))                          # slight twinkle as the dots tumble
        alpha = np.clip((LIFETIME - self.age[live]) / FADE, 0.0, 1.0)
        layer = pygame.Surface(surf.get_size(), pygame.SRCALPHA)
        for i in np.argsort(-depth):
            if depth[i] < 0.1:
                continue
            x = cam.cx + cam.focal * float(d[i] @ cam.r) / depth[i]
            y = cam.cy - cam.focal * float(d[i] @ cam.u) / depth[i]
            rad = max(1, int(round(cam.focal * RADIUS / depth[i])))
            col = tuple(min(255, int(v * shine[i])) for v in self.color[live[i]]) + (int(255 * alpha[i]),)
            pygame.draw.circle(layer, col, (int(x), int(y)), rad)
        surf.blit(layer, (0, 0))


class FrameConfetti:
    """Confetti that goes off across the WHOLE window (screen space), drawn over everything.

    Same interface as Confetti (watch / step / draw), but `draw` takes the final screen surface and no camera.
    Dots pop into existence all over the frame, fly outward from the middle, then drift down and dissolve.
    """

    def __init__(self, count=520, seed=None):
        self.count = count
        self.rng = np.random.default_rng(seed)
        self.seen = 0
        self.size = (1200, 760)             # set by the caller to the window size
        self.pos = np.zeros((0, 2))
        self.vel = np.zeros((0, 2))
        self.age = np.zeros(0)
        self.rad = np.zeros(0)
        self.phase = np.zeros(0)
        self.color = np.zeros((0, 3), dtype=int)

    def __len__(self):
        return len(self.age)

    def burst(self, origin=None):
        n, rng = self.count, self.rng
        w, h = self.size
        pos = np.stack([rng.uniform(0, w, n), rng.uniform(0, h, n)], axis=1)
        away = pos - np.array([w / 2, h / 2])
        away /= np.linalg.norm(away, axis=1, keepdims=True) + 1e-9
        vel = away * rng.uniform(80, 420, (n, 1)) + rng.normal(0, 120, (n, 2))
        self.pos = np.vstack([self.pos, pos])
        self.vel = np.vstack([self.vel, vel])
        self.age = np.concatenate([self.age, -rng.uniform(0.0, 0.35, n)])
        self.rad = np.concatenate([self.rad, rng.uniform(2.0, 5.0, n)])
        self.phase = np.concatenate([self.phase, rng.uniform(0, 2 * np.pi, n)])
        self.color = np.vstack([self.color, np.array(PALETTE)[rng.integers(0, len(PALETTE), n)]])

    def watch(self, world, origin=None):
        if world.retrieved > self.seen:
            self.burst()
        self.seen = world.retrieved

    def step(self, dt):
        if not len(self):
            return
        self.age += dt
        live = self.age > 0
        self.vel[live] *= np.exp(-1.6 * dt)                                 # air drag
        self.vel[live, 1] += 260.0 * dt                                     # gravity (screen y points down)
        self.vel[live, 0] += self.rng.normal(0, 60, live.sum()) * dt        # sway
        self.pos[live] += self.vel[live] * dt
        keep = self.age < LIFETIME
        if not keep.all():
            for name in ("pos", "vel", "age", "rad", "phase", "color"):
                setattr(self, name, getattr(self, name)[keep])

    def draw(self, surf, cam=None):
        live = np.flatnonzero(self.age > 0) if len(self) else []
        if len(live) == 0:
            return
        shine = 0.75 + 0.25 * np.abs(np.cos(self.phase[live] + 9.0 * self.age[live]))
        alpha = np.clip((LIFETIME - self.age[live]) / FADE, 0.0, 1.0)
        layer = pygame.Surface(surf.get_size(), pygame.SRCALPHA)
        for k, i in enumerate(live):
            col = tuple(min(255, int(v * shine[k])) for v in self.color[i]) + (int(255 * alpha[k]),)
            pygame.draw.circle(layer, col, (int(self.pos[i, 0]), int(self.pos[i, 1])), int(round(self.rad[i])))
        surf.blit(layer, (0, 0))
