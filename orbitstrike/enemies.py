"""Normale Gegnertypen. Jeder Typ hat ein eigenes Bewegungsmuster und eine eigene Pixel-Grafik.

Alle Gegner nehmen einen Schwierigkeitsgrad `level` (0 = Stage 1) entgegen. Er skaliert
Trefferpunkte, Feuerrate und Geschossgeschwindigkeit. update() ruft Pyxel nie auf.
"""
from __future__ import annotations

import math
import random
from typing import TYPE_CHECKING, List, Tuple

import pyxel

from . import config as C
from .entities import Bullet, Enemy, Explosion, Particle

if TYPE_CHECKING:  # pragma: no cover
    from .world import World


# Schwelle, ab der ein Treffer den Frontschild des Schildträgers durchschlägt (Raketen, Bombe)
SHIELD_PIERCE_DAMAGE = 3.0


def hp_scale(level: float) -> float:
    return 1.0 + 0.35 * level


def fire_scale(level: float) -> float:
    """Teiler für Feuerpausen: größer heißt häufiger schießen."""
    return min(2.2, 1.0 + 0.15 * level)


def speed_scale(level: float) -> float:
    return min(1.7, 1.0 + 0.08 * level)


def _rot(px: float, py: float, a: float) -> Tuple[float, float]:
    ca, sa = math.cos(a), math.sin(a)
    return px * ca - py * sa, px * sa + py * ca


class StageEnemy(Enemy):
    """Gemeinsame Basis: Skalierung, sauberes Verlassen des Bildschirms, Schießhilfen."""

    bullet_color = C.RED

    def __init__(self, x: float, y: float, level: float = 0.0) -> None:
        super().__init__(x, y)
        self.level = float(level)
        self.max_hp = self.max_hp * hp_scale(self.level)
        self.hp = float(self.max_hp)
        self.entered = False

    # Feuerpause in Frames, mit Schwierigkeit kürzer
    def interval(self, base: float) -> int:
        return max(12, int(base / fire_scale(self.level)))

    def bullet_speed(self, base: float) -> float:
        return base * speed_scale(self.level)

    def fire(self, world: "World", angle: float, speed: float, radius: float = 3.0, color: int = -1) -> None:
        col = self.bullet_color if color < 0 else color
        world.add_enemy_bullet(
            Bullet(self.x, self.y, math.cos(angle) * speed, math.sin(angle) * speed, 1.0, radius, col, kind="enemy")
        )

    def aim(self, world: "World") -> float:
        p = world.player
        return math.atan2(p.y - self.y, p.x - self.x)

    def check_bounds(self, margin: float = 40) -> None:
        """Einmal im Bild gewesen und wieder draußen: entfernen. Nie erschienene verfallen nach Zeit."""
        if not self.entered and not self.offscreen(-self.radius):
            self.entered = True
        if self.offscreen(margin) and (self.entered or self.age > 360):
            self.alive = False

    def col(self, c: int) -> int:
        return C.WHITE if self.flash else c


# --------------------------------------------------------------------------- Drifter


class Drifter(StageEnemy):
    """Kleine Qualle, die in einer Sinuskurve nach unten schwebt."""

    name = "drifter"
    radius = 7.0
    max_hp = 2.0
    score_value = 2
    contact_damage = 2.0
    drop_chance = 0.03

    def __init__(self, x: float, y: float, level: float = 0.0, amp: float = 40.0, phase: float = 0.0,
                 speed: float = 1.1) -> None:
        super().__init__(x, y, level)
        self.x0 = self.x
        self.amp = amp
        self.phase = phase
        self.vy = speed * speed_scale(level * 0.5)

    def update(self, world: "World") -> None:
        super().update(world)
        self.y += self.vy
        self.x = self.x0 + math.sin(self.age / 22 + self.phase) * self.amp
        self.check_bounds()

    def draw(self) -> None:  # pragma: no cover
        x, y = self.x, self.y
        wob = math.sin(self.age / 4) * 2
        pyxel.elli(x - 7, y - 6, 14, 9, self.col(C.PURPLE))
        pyxel.elli(x - 5, y - 5, 10, 5, self.col(C.PINK))
        for i in (-4, 0, 4):
            pyxel.line(x + i, y + 3, x + i + wob * (1 if i else -1), y + 8, self.col(C.PINK))
        pyxel.pset(x - 2, y - 3, C.WHITE)
        pyxel.pset(x + 2, y - 3, C.WHITE)


# --------------------------------------------------------------------------- Kamikaze


class Diver(StageEnemy):
    """Fliegt ein, blinkt kurz als Warnung, zielt EINMAL auf den Spieler und stürzt sich hinab."""

    name = "diver"
    radius = 7.0
    max_hp = 2.0
    score_value = 3
    contact_damage = 3.0
    drop_chance = 0.04

    def __init__(self, x: float, y: float, level: float = 0.0, hover_y: float = 70.0) -> None:
        super().__init__(x, y, level)
        self.hover_y = hover_y
        self.state = "enter"
        self.timer = 0
        self.vx = 0.0
        self.vy = 2.0
        self.heading = math.pi / 2

    def update(self, world: "World") -> None:
        super().update(world)
        if self.state == "enter":
            self.y += 2.0
            if self.y >= self.hover_y:
                self.state = "aim"
                self.timer = 30
        elif self.state == "aim":
            self.timer -= 1
            self.heading = self.aim(world)
            if self.timer <= 0:
                self.state = "dive"
                self.vx = math.cos(self.heading) * 1.5
                self.vy = math.sin(self.heading) * 1.5
        else:
            sp = math.hypot(self.vx, self.vy)
            top = 4.5 * speed_scale(self.level)
            if sp < top:
                f = min(top, sp + 0.25) / (sp or 1.0)
                self.vx *= f
                self.vy *= f
            self.x += self.vx
            self.y += self.vy
            if self.age % 2 == 0:
                world.add_effect(Particle(self.x - self.vx, self.y - self.vy, 0, 0, 8, C.ORANGE))
        self.check_bounds()

    def draw(self) -> None:  # pragma: no cover
        a = self.heading
        nose = _rot(9, 0, a)
        lw = _rot(-6, -6, a)
        rw = _rot(-6, 6, a)
        back = _rot(-3, 0, a)
        warn = self.state == "aim" and (self.timer // 3) % 2 == 0
        body = C.WHITE if (self.flash or warn) else C.RED
        pyxel.tri(self.x + nose[0], self.y + nose[1], self.x + lw[0], self.y + lw[1],
                  self.x + back[0], self.y + back[1], body)
        pyxel.tri(self.x + nose[0], self.y + nose[1], self.x + rw[0], self.y + rw[1],
                  self.x + back[0], self.y + back[1], self.col(C.ORANGE))
        eye = _rot(3, 0, a)
        pyxel.pset(self.x + eye[0], self.y + eye[1], C.YELLOW)


# --------------------------------------------------------------------------- Kanonenboot


class Gunship(StageEnemy):
    """Schwebt oben in Position, feuert gezielte Dreiersalven und zieht danach wieder ab."""

    name = "gunship"
    radius = 12.0
    max_hp = 12.0
    score_value = 10
    contact_damage = 3.0
    drop_chance = 0.25
    bullet_color = C.ORANGE

    def __init__(self, x: float, y: float, level: float = 0.0, hold_y: float = 60.0, stay: int = 360) -> None:
        super().__init__(x, y, level)
        self.hold_y = hold_y
        self.stay = stay
        self.state = "enter"
        self.timer = 0
        self.home_x = self.x
        self.next_shot = 45

    def update(self, world: "World") -> None:
        super().update(world)
        if self.state == "enter":
            self.y += max(0.6, (self.hold_y - self.y) * 0.05)
            if self.y >= self.hold_y - 1:
                self.state = "hold"
        elif self.state == "hold":
            self.timer += 1
            self.x = self.home_x + math.sin(self.timer / 45) * 24
            self.next_shot -= 1
            if self.next_shot <= 0:
                self.next_shot = self.interval(95)
                base = self.aim(world)
                sp = self.bullet_speed(2.0)
                shots = 3 if self.level < 3 else 5
                for i in range(shots):
                    self.fire(world, base + (i - (shots - 1) / 2) * 0.22, sp)
                world.emit("enemy_shoot", name=self.name)
            if self.timer >= self.stay:
                self.state = "leave"
        else:
            self.y -= 1.2
        self.check_bounds()

    def draw(self) -> None:  # pragma: no cover
        x, y = self.x, self.y
        hull = self.col(C.GRAY)
        pyxel.rect(x - 12, y - 4, 24, 8, hull)
        pyxel.tri(x - 12, y - 4, x - 16, y + 4, x - 12, y + 4, hull)
        pyxel.tri(x + 12, y - 4, x + 16, y + 4, x + 12, y + 4, hull)
        pyxel.rect(x - 6, y - 8, 12, 4, self.col(C.DARK_BLUE))
        pyxel.circ(x, y + 2, 4, self.col(C.BROWN))
        pyxel.rect(x - 1, y + 4, 3, 6, self.col(C.ORANGE))
        blink = C.RED if (self.age // 8) % 2 else C.ORANGE
        pyxel.pset(x - 10, y, blink)
        pyxel.pset(x + 10, y, blink)
        if self.state == "hold" and self.next_shot < 12 and (self.next_shot // 2) % 2:
            pyxel.circb(x, y + 9, 3, C.YELLOW)  # Mündungswarnung


# --------------------------------------------------------------------------- Asteroid


class Asteroid(StageEnemy):
    """Taumelnder Brocken. Größe 3 und 2 zerfallen beim Tod in zwei kleinere Teile."""

    name = "asteroid"
    score_value = 2
    contact_damage = 2.5
    drop_chance = 0.03
    SIZES = {3: (14.0, 6.0), 2: (9.0, 3.0), 1: (5.0, 1.0)}

    def __init__(self, x: float, y: float, level: float = 0.0, size: int = 3, vx: float = 0.0,
                 vy: float = 1.0, shape_seed: int = 0) -> None:
        self.size = max(1, min(3, size))
        self.radius, self.max_hp = self.SIZES[self.size]
        super().__init__(x, y, level)
        self.vx = vx
        self.vy = vy
        self.spin = (0.03 if shape_seed % 2 else -0.03) * (4 - self.size)
        self.angle = 0.0
        shape_rng = random.Random(shape_seed)
        self.shape = [self.radius * shape_rng.uniform(0.75, 1.1) for _ in range(9)]
        self.shape_seed = shape_seed

    def update(self, world: "World") -> None:
        super().update(world)
        self.x += self.vx
        self.y += self.vy
        self.angle += self.spin
        self.check_bounds()

    def on_death(self, world: "World") -> None:
        super().on_death(world)
        if self.size <= 1:
            return
        for side in (-1, 1):
            child = Asteroid(
                self.x + side * self.radius * 0.4, self.y, self.level, self.size - 1,
                vx=self.vx + side * world.rng.uniform(0.6, 1.2),
                vy=max(0.6, self.vy + world.rng.uniform(-0.2, 0.4)),
                shape_seed=world.rng.randint(0, 9999),
            )
            child.entered = True
            world.add_enemy(child)

    def draw(self) -> None:  # pragma: no cover
        n = len(self.shape)
        pts = []
        for i, r in enumerate(self.shape):
            a = self.angle + i * math.tau / n
            pts.append((self.x + math.cos(a) * r, self.y + math.sin(a) * r))
        body = self.col(C.BROWN)
        for i in range(n):
            ax, ay = pts[i]
            bx, by = pts[(i + 1) % n]
            pyxel.tri(self.x, self.y, ax, ay, bx, by, body)
        for i in range(n):
            ax, ay = pts[i]
            bx, by = pts[(i + 1) % n]
            pyxel.line(ax, ay, bx, by, self.col(C.GRAY))
        if self.size > 1:
            cx, cy = _rot(self.radius * 0.3, -self.radius * 0.2, self.angle)
            pyxel.circ(self.x + cx, self.y + cy, self.radius * 0.22, self.col(C.BLACK if not self.flash else C.WHITE))
            dx, dy = _rot(-self.radius * 0.35, self.radius * 0.3, self.angle)
            pyxel.circb(self.x + dx, self.y + dy, max(1, self.radius * 0.15), self.col(C.GRAY))


# --------------------------------------------------------------------------- Formation


class FormationFighter(StageEnemy):
    """Jäger einer V-Formation. Alle Mitglieder folgen demselben Pfad, versetzt um ihren Platz."""

    name = "fighter"
    radius = 6.0
    max_hp = 1.0
    score_value = 2
    contact_damage = 2.0
    drop_chance = 0.03
    bullet_color = C.PINK

    def __init__(self, x: float, y: float, level: float = 0.0, slot: int = 0, path_x: float = C.WIDTH / 2,
                 direction: int = 1, sweep: float = 110.0) -> None:
        super().__init__(x, y, level)
        k = (slot + 1) // 2
        side = -1 if slot % 2 else 1
        self.off_x = side * k * 18.0
        self.off_y = -k * 14.0
        self.path_x = path_x
        self.direction = 1 if direction >= 0 else -1
        self.sweep = sweep
        self.slot = slot
        self.leader = slot == 0
        self.place(0)

    def path(self, t: int) -> Tuple[float, float]:
        """Gemeinsamer Pfad: S-Kurve von oben nach unten."""
        px = self.path_x + self.direction * math.sin(t / 38) * self.sweep
        py = -30 + t * 1.5
        return px, py

    def place(self, t: int) -> None:
        px, py = self.path(t)
        self.x = px + self.off_x
        self.y = py + self.off_y

    def update(self, world: "World") -> None:
        super().update(world)
        self.place(self.age)
        if self.leader and self.level >= 1 and self.entered and self.age % self.interval(80) == 0:
            self.fire(world, math.pi / 2, self.bullet_speed(2.2), 2.5)
        self.check_bounds()

    def draw(self) -> None:  # pragma: no cover
        x, y = self.x, self.y
        body = self.col(C.LIGHT_BLUE if not self.leader else C.CYAN)
        pyxel.tri(x, y + 7, x - 7, y - 4, x + 7, y - 4, body)
        pyxel.tri(x, y + 2, x - 3, y - 6, x + 3, y - 6, self.col(C.DARK_BLUE))
        pyxel.pset(x, y + 1, C.WHITE)
        if (self.age // 3) % 2:
            pyxel.pset(x - 5, y - 5, C.ORANGE)
            pyxel.pset(x + 5, y - 5, C.ORANGE)


# --------------------------------------------------------------------------- Minen


class Mine(StageEnemy):
    """Stationäre Mine. Abschießbar; läuft die Zündschnur ab, platzt sie in einen Geschossring."""

    name = "mine"
    radius = 5.0
    max_hp = 1.0
    score_value = 1
    contact_damage = 2.0
    drop_chance = 0.0
    bullet_color = C.YELLOW

    def __init__(self, x: float, y: float, level: float = 0.0, fuse: int = 150) -> None:
        super().__init__(x, y, level)
        self.fuse = fuse
        self.max_fuse = fuse
        self.entered = True

    def update(self, world: "World") -> None:
        super().update(world)
        self.y += 0.25  # treibt mit dem Hintergrund
        self.fuse -= 1
        if self.fuse <= 0:
            n = min(12, 6 + int(self.level))
            sp = self.bullet_speed(1.5)
            off = world.rng.uniform(0, math.pi)
            for i in range(n):
                self.fire(world, off + i * math.tau / n, sp, 2.5)
            world.add_effect(Explosion(self.x, self.y, 10, C.YELLOW))
            world.emit("mine_burst")
            self.alive = False
            return
        self.check_bounds()

    def on_death(self, world: "World") -> None:
        world.explode(self.x, self.y, 6, C.YELLOW)

    def draw(self) -> None:  # pragma: no cover
        rate = 8 if self.fuse > self.max_fuse * 0.4 else 3
        lit = (self.fuse // rate) % 2 == 0
        pyxel.circ(self.x, self.y, 4, self.col(C.NAVY))
        pyxel.circb(self.x, self.y, 4, self.col(C.GRAY))
        for a in range(4):
            dx, dy = _rot(6, 0, a * math.pi / 2 + self.age / 20)
            pyxel.pset(self.x + dx, self.y + dy, C.GRAY)
        pyxel.circ(self.x, self.y, 1, C.RED if lit else C.BROWN)


class MineLayer(StageEnemy):
    """Quert den Bildschirm seitlich und legt in Abständen Minen ab."""

    name = "minelayer"
    radius = 10.0
    max_hp = 8.0
    score_value = 8
    contact_damage = 3.0
    drop_chance = 0.2

    def __init__(self, x: float, y: float, level: float = 0.0, direction: int = 1, speed: float = 1.3) -> None:
        super().__init__(x, y, level)
        self.direction = 1 if direction >= 0 else -1
        self.speed = speed
        self.base_y = self.y
        self.next_drop = 50

    def update(self, world: "World") -> None:
        super().update(world)
        self.x += self.direction * self.speed
        self.y = self.base_y + math.sin(self.age / 15) * 4
        if 30 < self.x < C.WIDTH - 30:
            self.next_drop -= 1
            if self.next_drop <= 0:
                self.next_drop = self.interval(60)
                world.add_enemy(Mine(self.x, self.y + 8, self.level))
        self.check_bounds()

    def draw(self) -> None:  # pragma: no cover
        x, y, d = self.x, self.y, self.direction
        body = self.col(C.GREEN)
        pyxel.elli(x - 12, y - 6, 24, 12, body)
        pyxel.tri(x + d * 12, y, x + d * 6, y - 6, x + d * 6, y + 6, self.col(C.LIME))
        pyxel.rect(x - 4, y + 4, 8, 4, self.col(C.BROWN))
        pyxel.circ(x - d * 4, y - 1, 2, C.CYAN)
        if (self.age // 4) % 2:
            pyxel.pset(x - d * 13, y, C.ORANGE)


# --------------------------------------------------------------------------- Schildträger


class ShieldBearer(StageEnemy):
    """Gepanzerter Kreuzer mit regenerierendem Frontschild.

    Normale Schüsse treffen erst den Schild. Raketen und Bomben (Schaden ab SHIELD_PIERCE_DAMAGE)
    schlagen durch. Ohne Treffer lädt sich der Schild nach einer Weile wieder auf.
    """

    name = "shieldbearer"
    radius = 11.0
    max_hp = 6.0
    score_value = 9
    contact_damage = 3.0
    drop_chance = 0.3
    bullet_color = C.CYAN
    SHIELD_HP = 8.0
    REGEN_DELAY = 90

    def __init__(self, x: float, y: float, level: float = 0.0, speed: float = 0.45) -> None:
        super().__init__(x, y, level)
        self.max_shield = self.SHIELD_HP * hp_scale(level)
        self.shield = self.max_shield
        self.since_hit = 0
        self.shield_flash = 0
        self.speed = speed
        self.x0 = self.x
        self.next_shot = 70

    @property
    def shield_up(self) -> bool:
        return self.shield > 0

    def hit(self, world: "World", damage: float) -> None:
        self.since_hit = 0
        if self.shield_up and damage < SHIELD_PIERCE_DAMAGE:
            self.shield = max(0.0, self.shield - damage)
            self.shield_flash = 3
            if self.shield <= 0:
                world.emit("shield_break", name=self.name)
            return
        super().hit(world, damage)

    def update(self, world: "World") -> None:
        super().update(world)
        self.y += self.speed
        self.x = self.x0 + math.sin(self.age / 50) * 30
        self.since_hit += 1
        if self.shield_flash:
            self.shield_flash -= 1
        if self.since_hit > self.REGEN_DELAY:
            self.shield = min(self.max_shield, self.shield + 0.1)
        if self.entered and self.y < C.HEIGHT * 0.6:
            self.next_shot -= 1
            if self.next_shot <= 0:
                self.next_shot = self.interval(100)
                self.fire(world, self.aim(world), self.bullet_speed(1.9))
        self.check_bounds()

    def draw(self) -> None:  # pragma: no cover
        x, y = self.x, self.y
        body = self.col(C.DARK_BLUE)
        pyxel.rect(x - 9, y - 7, 18, 12, body)
        pyxel.tri(x - 9, y - 7, x - 9, y + 5, x - 13, y - 1, body)
        pyxel.tri(x + 9, y - 7, x + 9, y + 5, x + 13, y - 1, body)
        pyxel.rect(x - 3, y - 4, 6, 6, self.col(C.LIGHT_BLUE))
        pyxel.pset(x, y - 2, C.WHITE)
        if self.shield_up:
            ratio = self.shield / self.max_shield
            col = C.WHITE if self.shield_flash else (C.CYAN if ratio > 0.4 else C.LIGHT_BLUE)
            # Frontschild als Bogen unterhalb des Rumpfs
            for i in range(-6, 7):
                a = math.pi / 2 + i * 0.16
                pyxel.pset(x + math.cos(a) * 15, y + math.sin(a) * 15, col)
                if ratio > 0.5:
                    pyxel.pset(x + math.cos(a) * 14, y + math.sin(a) * 14, col)


# --------------------------------------------------------------------------- Register

# Schlüssel für Wellen-Skripte im Director
ENEMY_TYPES = {
    "drifter": Drifter,
    "diver": Diver,
    "gunship": Gunship,
    "asteroid": Asteroid,
    "fighter": FormationFighter,
    "minelayer": MineLayer,
    "shieldbearer": ShieldBearer,
    "mine": Mine,
}

ALL_TYPES: List[type] = list(ENEMY_TYPES.values())
