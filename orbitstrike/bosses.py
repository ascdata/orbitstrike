"""Bosse. Schnittstelle für den Director: BOSS_COUNT und create_boss(index).

Jeder Boss hat 2 bis 3 Phasen, die vom HP-Anteil abhängen. update() ruft Pyxel nie auf,
nur draw(). Teile (Drohnen, Geschütztürme) sind normale Enemy-Objekte ohne is_boss und
sterben mit ihrem Boss.
"""
from __future__ import annotations

import math
from typing import TYPE_CHECKING, Optional

import pyxel

from . import config as C
from .entities import Boss, Bullet, Enemy, Explosion, Particle

if TYPE_CHECKING:  # pragma: no cover
    from .world import World

TAU = math.tau
BULLET_MIN_SPEED = 1.5
BULLET_MAX_SPEED = 3.5


# --------------------------------------------------------------------------- Schusshelfer


def fire(world: "World", x: float, y: float, angle: float, speed: float, color: int = C.PINK,
         radius: float = 3.0, damage: float = 1.0) -> None:
    """Eine Gegnerkugel. Die Geschwindigkeit wird auf den fairen Bereich begrenzt."""
    s = max(BULLET_MIN_SPEED, min(BULLET_MAX_SPEED, speed))
    world.add_enemy_bullet(Bullet(x, y, math.cos(angle) * s, math.sin(angle) * s, damage, radius, color, kind="enemy"))


def aim(world: "World", x: float, y: float) -> float:
    """Winkel von (x, y) zum Spieler."""
    return math.atan2(world.player.y - y, world.player.x - x)


def fan(world: "World", x: float, y: float, center: float, count: int, spread: float, speed: float,
        color: int, radius: float = 3.0) -> None:
    """Fächer aus count Kugeln um den Winkel center, spread ist der Abstand zweier Kugeln."""
    for i in range(count):
        fire(world, x, y, center + (i - (count - 1) / 2) * spread, speed, color, radius)


def angle_diff(a: float, b: float) -> float:
    return (a - b + math.pi) % TAU - math.pi


def ring(world: "World", x: float, y: float, count: int, speed: float, color: int, offset: float = 0.0,
         gap_at: Optional[float] = None, gap_slots: int = 0, radius: float = 3.0) -> None:
    """Kugelring. Mit gap_at bleibt eine Lücke von gap_slots Plätzen um diesen Winkel frei."""
    step = TAU / count
    for i in range(count):
        a = offset + i * step
        if gap_at is not None and abs(angle_diff(a, gap_at)) < step * gap_slots / 2:
            continue
        fire(world, x, y, a, speed, color, radius)


class Beam:
    """Laser: erst Warnlinie, dann ein Strahl aus vielen Kugeln an der gemerkten x-Position."""

    def __init__(self, color: int = C.RED) -> None:
        self.color = color
        self.warn = 0
        self.firing = 0
        self.x = 0.0
        self.y = 0.0

    @property
    def busy(self) -> bool:
        return self.warn > 0 or self.firing > 0

    def start(self, x: float, y: float, warn: int = 40, duration: int = 28) -> None:
        self.x = max(8.0, min(C.WIDTH - 8.0, x))
        self.y = y
        self.warn = warn
        self.firing = duration

    def update(self, world: "World") -> None:
        if self.warn:
            self.warn -= 1
            return
        if self.firing:
            self.firing -= 1
            if self.firing % 2 == 0:
                for dx in (-4, 0, 4):
                    fire(world, self.x + dx, self.y, math.pi / 2, BULLET_MAX_SPEED, self.color, 2.5)

    def draw(self, age: int) -> None:  # pragma: no cover
        if self.warn:
            col = C.RED if (age // 3) % 2 else C.ORANGE
            for yy in range(int(self.y), C.HEIGHT, 8):
                pyxel.line(self.x, yy, self.x, yy + 4, col)
            if self.warn < 15:
                pyxel.line(self.x - 6, self.y, self.x - 6, C.HEIGHT, C.RED)
                pyxel.line(self.x + 6, self.y, self.x + 6, C.HEIGHT, C.RED)
            pyxel.tri(self.x - 5, self.y - 6, self.x + 5, self.y - 6, self.x, self.y, col)
        elif self.firing:
            pyxel.circ(self.x, self.y, 6 + (age % 3), self.color)
            pyxel.circ(self.x, self.y, 3, C.WHITE)


# --------------------------------------------------------------------------- Grundklassen


class BossPart(Enemy):
    """Teil eines Bosses (Drohne, Geschützturm). Stirbt, sobald der Boss nicht mehr lebt."""

    name = "boss_part"
    drop_chance = 0.0
    boss_part = True   # World.apply_status: wie Bosse nie einfrieren

    def __init__(self, owner: "PhaseBoss", x: float, y: float) -> None:
        super().__init__(x, y)
        self.owner = owner

    def update(self, world: "World") -> None:
        super().update(world)
        if not self.owner.alive:
            self.alive = False


class PhaseBoss(Boss):
    """Boss mit Phasen nach HP-Anteil, Einflug, Feuerpause nach Phasenwechsel und Teilen."""

    phase_thresholds: tuple = (0.5,)   # unter diesen HP-Anteilen beginnt die nächste Phase
    enter_y = 72.0
    enter_speed = 1.5

    def __init__(self) -> None:
        super().__init__(C.WIDTH / 2, -60)
        self.phase = 1
        self.loop = 0                  # Durchlauf, wird von create_boss gesetzt
        self.t = 0                     # Frames seit Ende des Einflugs
        self.calm = 0                  # Feuerpause nach einem Phasenwechsel
        self.parts: list[Enemy] = []
        self.ready = False

    @property
    def phase_count(self) -> int:
        return len(self.phase_thresholds) + 1

    def target_phase(self) -> int:
        ratio = self.hp / self.max_hp if self.max_hp else 0.0
        return 1 + sum(1 for th in self.phase_thresholds if ratio <= th)

    def add_part(self, world: "World", part: Enemy) -> None:
        self.parts.append(part)
        world.add_enemy(part)

    def update(self, world: "World") -> None:
        super().update(world)
        if not self.ready:
            self.ready = True
            self.setup(world)
        self.parts = [p for p in self.parts if p.alive]
        if self.entering:
            self.y += self.enter_speed
            if self.y >= self.enter_y:
                self.y = self.enter_y
                self.entering = False
            return
        self.t += 1
        if self.target_phase() > self.phase:
            self.phase += 1
            self.on_phase(world)
        self.move(world)
        if self.calm:
            self.calm -= 1
        else:
            self.attack(world)

    def on_phase(self, world: "World") -> None:
        world.shake = max(world.shake, 14)
        for _ in range(5):
            world.explode(self.x + world.rng.uniform(-self.radius, self.radius),
                          self.y + world.rng.uniform(-self.radius, self.radius),
                          world.rng.uniform(8, 18), world.rng.choice([C.WHITE, C.ORANGE, C.YELLOW]))
        world.add_effect(Explosion(self.x, self.y, self.radius * 2.5, C.WHITE))
        world.emit("boss_phase", phase=self.phase)
        self.flash = 8
        self.calm = 36

    def on_death(self, world: "World") -> None:
        super().on_death(world)
        for p in self.parts:
            if p.alive:
                p.alive = False
                world.explode(p.x, p.y, 10, C.ORANGE)
        self.parts = []

    # Haken für Unterklassen
    def setup(self, world: "World") -> None:
        pass

    def move(self, world: "World") -> None:
        pass

    def attack(self, world: "World") -> None:
        pass


# --------------------------------------------------------------------------- 1: Galaxy Core


class GalaxyBoss(PhaseBoss):
    """Wirbelnde Galaxie. Phase 1: rotierende Ringe. Phase 2: Doppelspirale und schwere Kugeln."""

    name = "galaxy_core"
    title = "GALAXY CORE"
    radius = 22.0
    max_hp = 60.0
    score_value = 50
    phase_thresholds = (0.5,)

    def move(self, world: "World") -> None:
        self.x = C.WIDTH / 2 + math.sin(self.t / 70) * 110
        self.y = self.enter_y + math.sin(self.t / 50) * 8

    def attack(self, world: "World") -> None:
        if self.phase == 1:
            if self.t % 50 == 0:
                ring(world, self.x, self.y, 10, 1.8, C.PINK, offset=self.t / 30)
            if self.t % 60 == 30:
                fire(world, self.x, self.y, aim(world, self.x, self.y), 2.2, C.PURPLE)
        else:
            if self.t % 6 == 0:
                base = self.t / 14
                for arm in range(2):
                    fire(world, self.x, self.y, base + arm * math.pi, 2.0, C.ORANGE)
            if self.t % 90 == 45:
                fire(world, self.x, self.y, aim(world, self.x, self.y), 1.5, C.RED, radius=6)

    def draw(self) -> None:  # pragma: no cover
        x, y = self.x, self.y
        hot = self.phase >= 2
        arm_a, arm_b = (C.ORANGE, C.RED) if hot else (C.PINK, C.PURPLE)
        if self.flash:
            arm_a = arm_b = C.WHITE
        rot = self.age / (10 if hot else 18)
        pyxel.elli(x - 38, y - 22, 76, 44, C.NAVY)
        pyxel.ellib(x - 40 - (self.age // 5) % 3, y - 24, 80 + 2 * ((self.age // 5) % 3), 48, C.PURPLE)
        for arm in range(3):
            for k in range(14):
                r = 5 + k * 2.4
                a = rot + arm * TAU / 3 + k * 0.33
                px = x + math.cos(a) * r
                py = y + math.sin(a) * r * 0.6
                pyxel.circ(px, py, max(1, 3 - k * 0.17), arm_a if k % 2 else arm_b)
        if hot:
            for i in range(6):
                a = -rot * 0.7 + i * TAU / 6
                pyxel.line(x + math.cos(a) * 12, y + math.sin(a) * 8, x + math.cos(a) * 30, y + math.sin(a) * 20, C.YELLOW)
        core = C.WHITE if self.flash else (C.YELLOW if hot else C.PINK)
        pyxel.circ(x, y, 9 + (self.age // 4) % 2, core)
        pyxel.circ(x, y, 5, C.WHITE)
        pyxel.circ(x, y, 2, arm_b)


# --------------------------------------------------------------------------- 2: Pirate Captain


class PirateBoss(PhaseBoss):
    """Piraten-Flaggschiff. Phase 1: Bugfächer und Breitseiten. Phase 2: Rammangriff mit Warnung."""

    name = "pirate_captain"
    title = "PIRATE CAPTAIN"
    radius = 18.0
    max_hp = 80.0
    score_value = 60
    phase_thresholds = (0.5,)
    enter_y = 66.0

    def __init__(self) -> None:
        super().__init__()
        self.target_x = C.WIDTH / 2
        self.dash = 0              # 0 frei, 1 Warnung, 2 Sturz, 3 Rückflug
        self.dash_timer = 0
        self.muzzle = 0

    def move(self, world: "World") -> None:
        if self.dash == 1:
            self.dash_timer -= 1
            if self.dash_timer <= 0:
                self.dash = 2
            return
        if self.dash == 2:
            self.y += 4.5
            if self.y >= 230:
                self.dash = 3
                ring(world, self.x, self.y, 10, 1.6, C.ORANGE, offset=world.rng.uniform(0, TAU))
            return
        if self.dash == 3:
            self.y -= 2.0
            if self.y <= self.enter_y:
                self.y = self.enter_y
                self.dash = 0
            return
        speed = 1.6 if self.phase == 1 else 2.4
        dx = self.target_x - self.x
        if abs(dx) <= speed:
            self.target_x = world.rng.uniform(50, C.WIDTH - 50)
        else:
            self.x += speed if dx > 0 else -speed
        self.y = self.enter_y + math.sin(self.t / 25) * 4
        if self.phase >= 2 and self.t % 4 == 0:
            world.add_effect(Particle(self.x + world.rng.uniform(-10, 10), self.y - 18, 0, -0.6, 18, C.GRAY))
        if self.phase >= 2 and self.t % 220 == 110:
            self.dash = 1
            self.dash_timer = 32

    def attack(self, world: "World") -> None:
        if self.muzzle:
            self.muzzle -= 1
        if self.dash:
            return
        bow_every, side_every, n = (45, 90, 3) if self.phase == 1 else (40, 70, 5)
        if self.t % bow_every == 0:
            fan(world, self.x, self.y + 22, aim(world, self.x, self.y + 22), n, 0.2, 2.6, C.RED)
        if self.t % side_every == side_every // 2:
            self.muzzle = 6
            for k in range(3):
                fire(world, self.x - 26, self.y, math.radians(105 + k * 20), 2.0, C.ORANGE)
                fire(world, self.x + 26, self.y, math.radians(75 - k * 20), 2.0, C.ORANGE)

    def draw(self) -> None:  # pragma: no cover
        x, y = self.x, self.y
        angry = self.phase >= 2
        hull = C.WHITE if self.flash else C.BROWN
        trim = C.RED if angry else C.ORANGE
        sail = C.RED if angry else C.PEACH
        if self.dash == 1:
            col = C.RED if (self.age // 3) % 2 else C.WHITE
            for yy in range(int(y + 24), 250, 8):
                pyxel.line(x, yy, x, yy + 4, col)
            pyxel.tri(x - 6, 244, x + 6, 244, x, 252, col)
        flame = 4 + (self.age // 2) % 2 * 3
        pyxel.tri(x - 12, y - 20, x - 4, y - 20, x - 8, y - 20 - flame, C.ORANGE)
        pyxel.tri(x + 4, y - 20, x + 12, y - 20, x + 8, y - 20 - flame, C.ORANGE)
        pyxel.rect(x - 32, y - 7, 64, 8, C.GRAY)
        pyxel.rect(x - 34, y - 9, 8, 12, hull)
        pyxel.rect(x + 26, y - 9, 8, 12, hull)
        if self.muzzle:
            pyxel.circ(x - 30, y + 5, 3, C.YELLOW)
            pyxel.circ(x + 30, y + 5, 3, C.YELLOW)
        pyxel.rect(x - 18, y - 22, 36, 16, hull)
        pyxel.tri(x - 18, y - 6, x + 18, y - 6, x, y + 28, hull)
        pyxel.line(x - 18, y - 6, x, y + 28, trim)
        pyxel.line(x + 18, y - 6, x, y + 28, trim)
        pyxel.rectb(x - 18, y - 22, 36, 16, trim)
        pyxel.line(x, y - 24, x, y + 14, C.BLACK)
        pyxel.tri(x - 15, y - 18, x + 15, y - 18, x, y + 8, sail)
        pyxel.circ(x, y - 8, 4, C.BLACK)
        pyxel.pset(x - 2, y - 9, C.WHITE)
        pyxel.pset(x + 2, y - 9, C.WHITE)
        pyxel.line(x - 2, y - 5, x + 2, y - 5, C.WHITE)
        pyxel.line(x - 6, y - 2, x + 6, y + 2, C.BLACK)
        pyxel.line(x - 6, y + 2, x + 6, y - 2, C.BLACK)
        pyxel.circ(x, y + 18, 2 + (self.age // 6) % 2, C.LIME if not angry else C.YELLOW)


# --------------------------------------------------------------------------- 3: Schwarm-Mutterschiff


class Drone(BossPart):
    """Kleine Drohne des Mutterschiffs. Modus dive: Sturzflug mit einem Schuss. orbit: Schutzkreis."""

    name = "drone"
    radius = 5.0
    max_hp = 2.0
    score_value = 2
    contact_damage = 1.5
    drop_chance = 0.03

    def __init__(self, owner: "PhaseBoss", x: float, y: float, mode: str = "dive", angle: float = 0.0) -> None:
        super().__init__(owner, x, y)
        self.mode = mode
        self.angle = angle
        self.vx = 0.0
        self.vy = 1.5
        self.shot = False
        self.offset = int(angle * 20)

    def update(self, world: "World") -> None:
        super().update(world)
        if not self.alive:
            return
        if self.mode == "orbit":
            self.angle += 0.03
            self.x = self.owner.x + math.cos(self.angle) * 56
            self.y = self.owner.y + math.sin(self.angle) * 34
            if (self.age + self.offset) % 110 == 0:
                fire(world, self.x, self.y, aim(world, self.x, self.y), 2.0, C.CYAN)
            return
        if self.age < 60:
            tx, ty = world.player.x, world.player.y - 90
            dx, dy = tx - self.x, ty - self.y
            d = math.hypot(dx, dy) or 1.0
            self.vx += dx / d * 0.12
            self.vy += dy / d * 0.12
            sp = math.hypot(self.vx, self.vy)
            if sp > 2.6:
                self.vx *= 2.6 / sp
                self.vy *= 2.6 / sp
        else:
            self.vy = min(self.vy + 0.1, 3.0)
            self.vx *= 0.96
        if self.age == 48 and not self.shot:
            self.shot = True
            fire(world, self.x, self.y, aim(world, self.x, self.y), 2.2, C.PURPLE)
        self.x += self.vx
        self.y += self.vy
        if self.age > 30 and self.offscreen(20):
            self.alive = False

    def draw(self) -> None:  # pragma: no cover
        body = C.WHITE if self.flash else (C.CYAN if self.mode == "orbit" else C.PURPLE)
        x, y = self.x, self.y
        pyxel.tri(x - 6, y - 3, x - 2, y - 1, x - 3, y + 4, body)
        pyxel.tri(x + 6, y - 3, x + 2, y - 1, x + 3, y + 4, body)
        pyxel.circ(x, y, 3, body)
        pyxel.pset(x, y, C.RED if (self.age // 4) % 2 else C.YELLOW)


class SwarmMother(PhaseBoss):
    """Trägerschiff. Setzt Drohnen aus, schießt Fächer und Ringe mit Lücke, Phase 3 mit Drohnenschild."""

    name = "swarm_mother"
    title = "SWARM MOTHER"
    radius = 22.0
    max_hp = 110.0
    score_value = 80
    phase_thresholds = (0.66, 0.33)
    enter_y = 70.0
    max_drones = 6

    def move(self, world: "World") -> None:
        self.x = C.WIDTH / 2 + math.sin(self.t / 90) * 140
        self.y = self.enter_y + math.sin(self.t / 40) * 6

    def on_phase(self, world: "World") -> None:
        super().on_phase(world)
        if self.phase == 3:
            for i in range(4):
                self.add_part(world, Drone(self, self.x, self.y, "orbit", i * TAU / 4))

    def launch(self, world: "World", count: int) -> None:
        dives = sum(1 for p in self.parts if isinstance(p, Drone) and p.mode == "dive")
        for i in range(count):
            if dives + i >= self.max_drones:
                break
            bay = (-28, 0, 28)[world.rng.randrange(3)]
            d = Drone(self, self.x + bay, self.y + 12, "dive")
            d.vx = world.rng.uniform(-1.2, 1.2)
            self.add_part(world, d)

    def attack(self, world: "World") -> None:
        p = self.phase
        if self.t % (110, 90, 100)[p - 1] == 20:
            self.launch(world, 2 if p < 3 else 3)
        if p == 1 and self.t % 70 == 35:
            fan(world, self.x, self.y + 12, aim(world, self.x, self.y), 3, 0.25, 2.2, C.PINK)
        if p == 2:
            if self.t % 80 == 50:
                gap = aim(world, self.x, self.y) + world.rng.uniform(-0.7, 0.7)
                ring(world, self.x, self.y, 18, 1.9, C.PINK, offset=self.t * 0.1, gap_at=gap, gap_slots=3)
            if self.t % 60 == 10:
                fan(world, self.x, self.y + 12, aim(world, self.x, self.y), 3, 0.22, 2.4, C.PURPLE)
        if p == 3:
            if self.t % 60 == 30:
                fan(world, self.x, self.y + 12, aim(world, self.x, self.y), 5, 0.2, 2.4, C.RED)
            if self.t % 100 == 70:
                gap = aim(world, self.x, self.y) + world.rng.uniform(-0.7, 0.7)
                ring(world, self.x, self.y, 20, 1.8, C.ORANGE, offset=self.t * 0.1, gap_at=gap, gap_slots=3)

    def draw(self) -> None:  # pragma: no cover
        x, y = self.x, self.y
        hull = (C.DARK_BLUE, C.PURPLE, C.PURPLE)[self.phase - 1]
        edge = (C.LIGHT_BLUE, C.PINK, C.RED)[self.phase - 1]
        if self.flash:
            hull = edge = C.WHITE
        flame = 3 + (self.age // 2) % 2 * 3
        for ex in (-34, 34):
            pyxel.rect(x + ex - 5, y - 18, 10, 6, C.GRAY)
            pyxel.tri(x + ex - 4, y - 18, x + ex + 4, y - 18, x + ex, y - 18 - flame, C.ORANGE)
        if self.phase == 3:
            pyxel.ellib(x - 56, y - 20, 112, 40, C.RED if (self.age // 3) % 2 else C.ORANGE)
        pyxel.elli(x - 50, y - 14, 100, 28, hull)
        pyxel.ellib(x - 50, y - 14, 100, 28, edge)
        pyxel.line(x - 40, y, x + 40, y, C.NAVY)
        pyxel.elli(x - 18, y - 22, 36, 18, C.LIGHT_BLUE if self.phase < 3 else C.PINK)
        pyxel.pset(x - 8, y - 18, C.WHITE)
        pyxel.pset(x - 6, y - 19, C.WHITE)
        for i, bx in enumerate((-28, 0, 28)):
            pyxel.rect(x + bx - 5, y + 6, 10, 6, C.BLACK)
            lit = (self.age // 6 + i) % 3 == 0
            pyxel.pset(x + bx, y + 9, C.YELLOW if lit else C.GRAY)
        for side in (-1, 1):
            pyxel.circ(x + side * 50, y, 6, hull)
            pyxel.circb(x + side * 50, y, 6, edge)
            a = self.age / 6 * side
            pyxel.pset(x + side * 50 + math.cos(a) * 4, y + math.sin(a) * 4, C.YELLOW)


# --------------------------------------------------------------------------- 4: Festung


class Turret(BossPart):
    """Geschützturm der Festung. Nimmt einzeln Schaden, pro Treffer höchstens 5."""

    name = "turret"
    radius = 9.0
    max_hp = 14.0
    score_value = 10
    contact_damage = 2.0
    drop_chance = 0.15
    max_hit = 5.0

    def __init__(self, owner: "PhaseBoss", ox: float, oy: float, index: int) -> None:
        super().__init__(owner, owner.x + ox, owner.y + oy)
        self.ox = ox
        self.oy = oy
        self.index = index
        self.turn = math.pi / 2
        if owner.loop:
            self.max_hp *= 1 + 0.6 * owner.loop
            self.hp = self.max_hp

    def hit(self, world: "World", damage: float) -> None:
        if self.owner.entering:
            return
        self.hp -= min(damage, self.max_hit)
        self.flash = 3

    def update(self, world: "World") -> None:
        super().update(world)
        if not self.alive:
            return
        self.x = self.owner.x + self.ox
        self.y = self.owner.y + self.oy
        self.turn = aim(world, self.x, self.y)
        if self.owner.entering or self.owner.calm:
            return
        t = self.owner.t + self.index * 19
        if t % 75 == 0:
            if self.index < 2:
                fire(world, self.x, self.y, self.turn, 2.4, C.ORANGE)
            else:
                fan(world, self.x, self.y, self.turn, 3, 0.3, 1.9, C.YELLOW)

    def on_death(self, world: "World") -> None:
        world.explode(self.x, self.y, 16, C.ORANGE)
        world.shake = max(world.shake, 6)

    def draw(self) -> None:  # pragma: no cover
        x, y = self.x, self.y
        base = C.WHITE if self.flash else (C.BROWN if self.hp < self.max_hp / 2 else C.GRAY)
        pyxel.circ(x, y, 9, base)
        pyxel.circ(x, y, 6, C.DARK_BLUE)
        ex = x + math.cos(self.turn) * 12
        ey = y + math.sin(self.turn) * 12
        pyxel.line(x, y, ex, ey, C.WHITE)
        pyxel.line(x + 1, y, ex + 1, ey, C.GRAY)
        pyxel.circ(x, y, 2, C.RED if (self.age // 8) % 2 else C.ORANGE)


class Fortress(PhaseBoss):
    """Kampfstation mit vier Geschütztürmen. Der Kern ist geschützt, bis alle Türme zerstört sind."""

    name = "fortress"
    title = "IRON BASTION"
    radius = 16.0
    max_hp = 100.0
    score_value = 100
    phase_thresholds = (0.6, 0.3)
    enter_y = 76.0
    enter_speed = 1.2
    turret_offsets = ((-70.0, 4.0), (70.0, 4.0), (-36.0, 18.0), (36.0, 18.0))

    def __init__(self) -> None:
        super().__init__()
        self.beam = Beam(C.RED)
        self.shield_hit = 0

    @property
    def shielded(self) -> bool:
        return any(p.alive for p in self.parts if isinstance(p, Turret))

    def setup(self, world: "World") -> None:
        for i, (ox, oy) in enumerate(self.turret_offsets):
            self.add_part(world, Turret(self, ox, oy, i))

    def hit(self, world: "World", damage: float) -> None:
        if not self.entering and self.shielded:
            self.shield_hit = 4
            return
        super().hit(world, damage)

    def update(self, world: "World") -> None:
        if self.shield_hit:
            self.shield_hit -= 1
        super().update(world)

    def move(self, world: "World") -> None:
        speed = 120 if self.phase < 3 else 80
        self.x = C.WIDTH / 2 + math.sin(self.t / speed) * 70
        if self.phase == 3 and self.t % 3 == 0:
            world.add_effect(Particle(self.x + world.rng.uniform(-80, 80), self.y + world.rng.uniform(-8, 8),
                                      0, -0.5, 16, world.rng.choice([C.GRAY, C.ORANGE])))

    def attack(self, world: "World") -> None:
        self.beam.y = self.y + 16
        self.beam.update(world)
        if self.shielded:
            # Solange Türme stehen, feuert der Kern nur langsame Ringe
            if self.t % 120 == 60:
                ring(world, self.x, self.y, 12, 1.6, C.LIGHT_BLUE, offset=self.t / 50)
            return
        arms = (2, 3, 4)[self.phase - 1]
        if self.t % 8 == 0:
            for k in range(arms):
                fire(world, self.x, self.y, self.t / 25 + k * TAU / arms, 1.8, C.PINK)
        every = (190, 150, 110)[self.phase - 1]
        if self.t % every == 0 and not self.beam.busy:
            self.beam.start(world.player.x, self.y + 16)
        if self.phase == 3 and self.t % 90 == 45:
            fire(world, self.x, self.y, aim(world, self.x, self.y), 1.5, C.RED, radius=6)

    def draw(self) -> None:  # pragma: no cover
        x, y = self.x, self.y
        plate = C.WHITE if self.flash else C.GRAY
        self.beam.draw(self.age)
        pyxel.tri(x - 86, y - 12, x - 86, y + 12, x - 100, y, plate)
        pyxel.tri(x + 86, y - 12, x + 86, y + 12, x + 100, y, plate)
        pyxel.rect(x - 86, y - 12, 172, 24, plate)
        pyxel.rect(x - 86, y - 4, 172, 2, C.NAVY)
        for k in range(-80, 81, 20):
            pyxel.line(x + k, y - 12, x + k, y + 11, C.DARK_BLUE)
        pyxel.tri(x - 30, y + 12, x + 30, y + 12, x, y + 30, plate)
        pyxel.rect(x - 52, y - 22, 10, 10, plate)
        pyxel.rect(x + 42, y - 22, 10, 10, plate)
        for k in (-47, 47):
            pyxel.pset(x + k, y - 24, C.RED if (self.age // 10) % 2 else C.GRAY)
        if self.phase == 3:
            pyxel.line(x - 60, y - 10, x - 48, y + 8, C.RED)
            pyxel.line(x + 22, y - 12, x + 30, y + 4, C.RED)
        if self.shielded:
            pyxel.circ(x, y, 14, C.DARK_BLUE)
            pyxel.circ(x, y, 6, C.LIGHT_BLUE)
            col = C.WHITE if self.shield_hit else C.CYAN
            r = 18 + (self.age // 5) % 2
            for i in range(6):
                a1 = i * TAU / 6 + self.age / 40
                a2 = a1 + TAU / 6
                pyxel.line(x + math.cos(a1) * r, y + math.sin(a1) * r, x + math.cos(a2) * r, y + math.sin(a2) * r, col)
        else:
            core = C.WHITE if self.flash else (C.ORANGE if self.phase < 3 else C.RED)
            pyxel.circ(x, y, 14, C.BLACK)
            pyxel.circ(x, y, 11 + (self.age // 3) % 2, core)
            pyxel.circ(x, y, 5, C.YELLOW)
            pyxel.circ(x, y, 2, C.WHITE)


# --------------------------------------------------------------------------- 5: Phantom


class Phantom(PhaseBoss):
    """Kristallwesen, das sich mit Vorwarnung teleportiert. Spiralen, Ringe mit Lücke, Laser."""

    name = "phantom"
    title = "VOID PHANTOM"
    radius = 15.0
    max_hp = 160.0
    score_value = 150
    phase_thresholds = (0.66, 0.33)
    enter_y = 80.0

    def __init__(self) -> None:
        super().__init__()
        self.tp_timer = 120
        self.tp_warn = 0
        self.tp_x = self.x
        self.tp_y = self.y
        self.home_y = self.enter_y
        self.look = 0.0
        self.beam = Beam(C.PURPLE)

    def move(self, world: "World") -> None:
        self.look = aim(world, self.x, self.y)
        if self.tp_warn:
            self.tp_warn -= 1
            if self.tp_warn == 0:
                for _ in range(10):
                    a = world.rng.uniform(0, TAU)
                    world.add_effect(Particle(self.x, self.y, math.cos(a) * 2, math.sin(a) * 2, 14, C.PURPLE))
                self.x, self.y, self.home_y = self.tp_x, self.tp_y, self.tp_y
                world.add_effect(Explosion(self.x, self.y, 20, C.PURPLE))
                self.arrive(world)
            return
        self.y = self.home_y + math.sin(self.t / 18) * 5
        self.tp_timer -= 1
        if self.tp_timer <= 0 and not self.beam.busy:
            self.tp_timer = (150, 130, 110)[self.phase - 1]
            self.tp_warn = 36 if self.phase < 3 else 28
            for _ in range(10):
                nx = world.rng.uniform(60, C.WIDTH - 60)
                ny = world.rng.uniform(60, 150)
                if math.hypot(nx - self.x, ny - self.y) > 120:
                    break
            self.tp_x, self.tp_y = nx, ny

    def arrive(self, world: "World") -> None:
        a = aim(world, self.x, self.y)
        if self.phase == 1:
            fan(world, self.x, self.y, a, 5, 0.22, 2.4, C.CYAN)
        else:
            gap = a + world.rng.uniform(-0.8, 0.8)
            ring(world, self.x, self.y, 20, 2.0, C.PURPLE, offset=world.rng.uniform(0, TAU), gap_at=gap, gap_slots=4)
            if self.phase == 3:
                fan(world, self.x, self.y, a, 3, 0.3, 2.6, C.RED)

    def attack(self, world: "World") -> None:
        self.beam.y = self.y + 18
        self.beam.update(world)
        if self.tp_warn:
            return
        p = self.phase
        if p == 1 and self.t % 7 == 0:
            fire(world, self.x, self.y, self.t / 12, 1.8, C.LIGHT_BLUE)
        elif p == 2:
            if self.t % 7 == 0:
                for k in range(2):
                    fire(world, self.x, self.y, self.t / 12 + k * math.pi, 1.9, C.PINK)
            if self.t % 75 == 40:
                fire(world, self.x, self.y, aim(world, self.x, self.y), 1.5, C.PURPLE, radius=6)
        elif p == 3:
            if self.t % 9 == 0:
                fire(world, self.x, self.y, self.t / 12, 1.9, C.RED)
                fire(world, self.x, self.y, -self.t / 12 + math.pi, 1.9, C.ORANGE)
            if self.t % 140 == 70 and self.tp_timer > 75 and not self.beam.busy:
                self.beam.start(world.player.x, self.y + 18, warn=36, duration=26)

    def draw(self) -> None:  # pragma: no cover
        self.beam.draw(self.age)
        if self.tp_warn:
            tx, ty = self.tp_x, self.tp_y
            col = C.RED if (self.age // 3) % 2 else C.WHITE
            r = 12 + self.tp_warn * 0.6
            pyxel.circb(tx, ty, r, col)
            pyxel.line(tx - r - 4, ty, tx - r + 4, ty, col)
            pyxel.line(tx + r - 4, ty, tx + r + 4, ty, col)
            pyxel.line(tx, ty - r - 4, tx, ty - r + 4, col)
            pyxel.line(tx, ty + r - 4, tx, ty + r + 4, col)
            if self.tp_warn < 16 and (self.age // 2) % 2:
                return
        x, y = self.x, self.y
        top, bottom, aura = ((C.CYAN, C.DARK_BLUE, C.LIGHT_BLUE), (C.PINK, C.PURPLE, C.PURPLE),
                             (C.ORANGE, C.RED, C.RED))[self.phase - 1]
        if self.flash:
            top = bottom = C.WHITE
        pyxel.circb(x, y, 24 + math.sin(self.age / 6) * 2, aura)
        for i in range(4):
            a = self.age / 15 + i * TAU / 4
            sx, sy = x + math.cos(a) * 30, y + math.sin(a) * 30
            pyxel.tri(sx, sy - 4, sx - 3, sy + 3, sx + 3, sy + 3, top)
        pyxel.tri(x, y - 24, x - 15, y, x + 15, y, top)
        pyxel.tri(x, y + 24, x - 15, y, x + 15, y, bottom)
        pyxel.line(x, y - 24, x, y + 24, aura)
        pyxel.elli(x - 7, y - 3, 14, 7, C.WHITE)
        pyxel.circ(x + math.cos(self.look) * 3, y + math.sin(self.look) * 1.5, 2, C.BLACK if self.phase < 3 else C.RED)


# --------------------------------------------------------------------------- Schnittstelle


BOSSES = [GalaxyBoss, PirateBoss, SwarmMother, Fortress, Phantom]
BOSS_COUNT = len(BOSSES)


def create_boss(index: int) -> Boss:
    """Boss Nummer index (0-basiert). Nach dem letzten geht es mit mehr HP von vorn los."""
    cls = BOSSES[index % BOSS_COUNT]
    boss = cls()
    loop = index // BOSS_COUNT
    boss.loop = loop
    if loop:
        boss.max_hp *= 1 + 0.6 * loop
        boss.hp = boss.max_hp
    return boss


# --------------------------------------------------------------------------- Roguelike: Bosse nach ID

BOSS_IDS = {"galaxy": GalaxyBoss, "pirate": PirateBoss, "swarm": SwarmMother, "bastion": Fortress, "phantom": Phantom}

EXTRA_PHASE_SHIFT = 0.15     # alle Phasenschwellen rücken um so viel nach oben
EXTRA_PHASE_AT = 0.15        # zusätzliche letzte Schwelle
EXTRA_PHASE_HP = 1.3         # HP-Faktor bei zusätzlicher Phase
OVERDRIVE_TEMPO = 1.3        # Tempo des Bosses in der zusätzlichen Phase


class ExtraPhaseMixin:
    """Zusätzliche Schlussphase (Bedrohung 8, Void Phantom in Sektor 3).

    Die Angriffs- und Zeichenlogik der Bosse kennt nur ihre eigenen Phasen. In der
    zusätzlichen Phase sehen move, attack und draw deshalb die letzte reguläre Phase,
    der Boss läuft aber mit OVERDRIVE_TEMPO schneller.
    """

    base_phase_count = 2
    overdrive = False

    def _as_base_phase(self, fn, *args):
        real = self.phase
        if real > self.base_phase_count:
            self.phase = self.base_phase_count
        try:
            return fn(*args)
        finally:
            self.phase = real

    def move(self, world: "World") -> None:
        self._as_base_phase(super().move, world)  # type: ignore[misc]

    def attack(self, world: "World") -> None:
        self._as_base_phase(super().attack, world)  # type: ignore[misc]

    def draw(self) -> None:  # pragma: no cover
        self._as_base_phase(super().draw)  # type: ignore[misc]

    def on_phase(self, world: "World") -> None:
        if self.phase > self.base_phase_count:
            # Nur der allgemeine Phasenwechsel, keine Sonderaktion der letzten Phase ein zweites Mal
            PhaseBoss.on_phase(self, world)  # type: ignore[arg-type]
            self.overdrive = True
            self.tempo = max(self.tempo, OVERDRIVE_TEMPO)
        else:
            super().on_phase(world)  # type: ignore[misc]


_EXTRA_CLASSES: dict = {}


def _extra_phase_class(cls: type) -> type:
    """Unterklasse mit ExtraPhaseMixin, je Bossklasse einmal erzeugt."""
    if cls not in _EXTRA_CLASSES:
        _EXTRA_CLASSES[cls] = type(cls.__name__ + "Extra", (ExtraPhaseMixin, cls), {})
    return _EXTRA_CLASSES[cls]


def create_boss_by_id(boss_id: str, hp_mult: float = 1.0, extra_phase: bool = False) -> Boss:
    """Boss für ein Run-Gefecht. extra_phase: Schwellen +0.15, zusätzliche Schwelle 0.15, HP x1.3."""
    if boss_id not in BOSS_IDS:
        raise ValueError(f"unbekannter Boss {boss_id!r}")
    cls = BOSS_IDS[boss_id]
    if extra_phase:
        base = tuple(cls.phase_thresholds)
        boss = _extra_phase_class(cls)()
        boss.base_phase_count = len(base) + 1
        boss.phase_thresholds = tuple(min(0.95, t + EXTRA_PHASE_SHIFT) for t in base) + (EXTRA_PHASE_AT,)
        hp_mult *= EXTRA_PHASE_HP
    else:
        boss = cls()
    if hp_mult != 1.0:
        boss.max_hp *= hp_mult
        boss.hp = boss.max_hp
    return boss
