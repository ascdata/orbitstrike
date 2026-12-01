"""Basis-Entitäten. update() ist frei von Pyxel-Aufrufen, nur draw() zeichnet."""
from __future__ import annotations

import itertools
import math
from typing import TYPE_CHECKING

import pyxel

from . import config as C
from . import gfx

# Fortlaufende Gegner-IDs statt Speicheradressen: id() kann nach dem Tod eines Gegners
# wiederverwendet werden und macht Läufe vom Speicherverlauf abhängig (nicht deterministisch).
_ENEMY_IDS = itertools.count(1)


def next_enemy_id() -> int:
    return next(_ENEMY_IDS)

if TYPE_CHECKING:  # pragma: no cover
    from .world import World


class Entity:
    radius: float = 4.0

    def __init__(self, x: float, y: float) -> None:
        self.x = float(x)
        self.y = float(y)
        self.alive = True
        self.age = 0

    def update(self, world: "World") -> None:
        self.age += 1

    def draw(self) -> None:  # pragma: no cover - Grafik
        pass

    def collides(self, other: "Entity") -> bool:
        dx = self.x - other.x
        dy = self.y - other.y
        r = self.radius + other.radius
        return dx * dx + dy * dy <= r * r

    def offscreen(self, margin: float = 48) -> bool:
        return (
            self.x < -margin
            or self.x > C.WIDTH + margin
            or self.y < -margin
            or self.y > C.HEIGHT + margin
        )


# --------------------------------------------------------------------------- Projektile


class Bullet(Entity):
    """Projektil des Spielers oder eines Gegners. x/y ist der Mittelpunkt."""

    def __init__(
        self,
        x: float,
        y: float,
        vx: float,
        vy: float,
        damage: float = 1.0,
        radius: float = 2.5,
        color: int = C.LIME,
        pierce: int = 0,
        kind: str = "bullet",
        source: str = "weapon",
    ) -> None:
        super().__init__(x, y)
        self.vx = vx
        self.vy = vy
        self.damage = damage
        self.radius = radius
        self.color = color
        self.pierce = pierce  # wie viele Gegner zusätzlich durchschlagen werden
        self.kind = kind
        self.hit_ids: set[int] = set()
        self.source = source  # Herkunft im Run, z. B. "weapon", "split", "volt", "drone"
        self.grazed = False   # Gegnerkugel hat den Spieler schon knapp verfehlt (Graze)

    def update(self, world: "World") -> None:
        super().update(world)
        self.x += self.vx
        self.y += self.vy
        if self.offscreen(16):
            self.alive = False

    def draw(self) -> None:  # pragma: no cover
        if self.kind == "enemy":
            pyxel.circ(self.x, self.y, self.radius, self.color)
            pyxel.circ(self.x, self.y, max(1, self.radius - 2), C.WHITE)
        elif self.kind == "laser":
            pyxel.rect(self.x - 1, self.y - 6, 3, 12, self.color)
            pyxel.line(self.x, self.y - 6, self.x, self.y + 6, C.WHITE)
        else:
            pyxel.rect(self.x - 1.5, self.y - 4, 3, 8, self.color)
            pyxel.pset(self.x, self.y - 4, C.WHITE)


class Rocket(Entity):
    """Rakete: hoher Schaden, sucht das nächste Ziel, explodiert mit Flächenschaden."""

    radius = 3.0

    def __init__(self, x: float, y: float, damage: float = 4.0, homing: float = 0.25, splash: float = 18.0,
                 source: str = "player") -> None:
        super().__init__(x, y)
        self.source = source  # Herkunft im Run: "player", "micro", "cluster", ...
        self.vx = 0.0
        self.vy = -3.0
        self.damage = damage
        self.homing = homing
        self.splash = splash
        self.max_speed = 7.0

    def update(self, world: "World") -> None:
        super().update(world)
        target = world.nearest_enemy(self.x, self.y)
        if target is not None and self.homing > 0:
            dx, dy = target.x - self.x, target.y - self.y
            dist = math.hypot(dx, dy) or 1.0
            self.vx += dx / dist * self.homing * 2
            self.vy += dy / dist * self.homing * 2
        else:
            self.vy -= 0.4
        speed = math.hypot(self.vx, self.vy)
        if speed > self.max_speed:
            self.vx *= self.max_speed / speed
            self.vy *= self.max_speed / speed
        self.x += self.vx
        self.y += self.vy
        if self.age % 2 == 0:
            world.add_effect(Particle(self.x, self.y + 3, world.rng.uniform(-0.4, 0.4), 1.0, 8, C.ORANGE))
        if self.offscreen(24) or self.age > 150:
            self.alive = False

    def draw(self) -> None:  # pragma: no cover
        angle = math.atan2(self.vy, self.vx)
        tx = self.x - math.cos(angle) * 6
        ty = self.y - math.sin(angle) * 6
        pyxel.line(self.x, self.y, tx, ty, C.CYAN)
        pyxel.circ(self.x, self.y, 1.5, C.WHITE)


# --------------------------------------------------------------------------- Effekte


class Effect(Entity):
    def __init__(self, x: float, y: float, life: int) -> None:
        super().__init__(x, y)
        self.life = life
        self.max_life = life

    def update(self, world: "World") -> None:
        super().update(world)
        self.life -= 1
        if self.life <= 0:
            self.alive = False


class Explosion(Effect):
    def __init__(self, x: float, y: float, size: float = 12, color: int = C.YELLOW) -> None:
        super().__init__(x, y, 14)
        self.size = size
        self.color = color

    def draw(self) -> None:  # pragma: no cover
        t = 1 - self.life / self.max_life
        r = self.size * (0.4 + t)
        col = self.color if t < 0.5 else (C.ORANGE if t < 0.75 else C.RED)
        if t < 0.6:
            pyxel.circ(self.x, self.y, r * 0.7, col)
        pyxel.circb(self.x, self.y, r, col)


class Particle(Effect):
    def __init__(self, x: float, y: float, vx: float, vy: float, life: int, color: int) -> None:
        super().__init__(x, y, life)
        self.vx = vx
        self.vy = vy
        self.color = color

    def update(self, world: "World") -> None:
        super().update(world)
        self.x += self.vx
        self.y += self.vy
        self.vx *= 0.95
        self.vy *= 0.95

    def draw(self) -> None:  # pragma: no cover
        pyxel.pset(self.x, self.y, self.color if self.life > 3 else C.GRAY)


class FloatingText(Effect):
    def __init__(self, x: float, y: float, text: str, color: int = C.WHITE) -> None:
        super().__init__(x, y, 36)
        self.text = text
        self.color = color

    def update(self, world: "World") -> None:
        super().update(world)
        self.y -= 0.6

    def draw(self) -> None:  # pragma: no cover
        col = self.color if self.life > 8 or self.life % 2 else C.GRAY
        pyxel.text(self.x - len(self.text) * 2, self.y, self.text, col)


# --------------------------------------------------------------------------- Gegner


class Enemy(Entity):
    """Basisklasse aller Gegner inkl. Bosse. x/y ist der Mittelpunkt."""

    name = "enemy"
    is_boss = False
    radius = 8.0
    max_hp = 1.0
    score_value = 1
    contact_damage = 2.0
    drop_chance = 0.0          # Wahrscheinlichkeit für ein Power-up beim Tod
    # Roguelike, im Arcade-Modus immer neutral
    elite: bool = False        # Elite-Gegner (mehr HP, Affixe, mehr Schrott)
    affixes: tuple = ()        # Elite-Affixe, z. B. ("armored", "swift")
    damage_mult: float = 1.0   # Faktor auf erlittenen Schaden; Werte unter 1 gelten nicht für Krits
    ward: int = 0              # Schildladungen: jede schluckt einen Treffer komplett
    tempo: float = 1.0         # Updates pro Frame (1.6 = 60 % schneller), Bruchteile werden angespart

    def __init__(self, x: float, y: float) -> None:
        super().__init__(x, y)
        self.hp = float(self.max_hp)
        self.flash = 0              # Frames weißes Aufblitzen nach Treffer
        self.id = next_enemy_id()
        self.status: dict[str, int] = {}   # Statuseffekte: burn, slow, freeze mit Restdauer in Frames
        self.tempo_acc = 0.0               # angesparte Bruchteile von tempo
        self.burn_tick = 0                 # Frames unter Brand, alle 30 ein Schadenspunkt

    def hit(self, world: "World", damage: float) -> None:
        """Schaden nehmen. Tod wird von World.damage_enemy behandelt."""
        self.hp -= damage
        self.flash = 3

    def update(self, world: "World") -> None:
        super().update(world)
        if self.flash:
            self.flash -= 1

    def on_death(self, world: "World") -> None:
        world.explode(self.x, self.y, self.radius * 1.5)


class Planet(Enemy):
    """Der Klassiker aus Version 1: fällt nach unten, verursacht Kontaktschaden."""

    name = "planet"
    max_hp = 1.0
    score_value = 1
    contact_damage = 2.5
    drop_chance = 0.04

    def __init__(self, x: float, y: float, color: int, radius: float = 8.0, speed: float = 1.0) -> None:
        self.radius = radius
        self.max_hp = 1.0 if radius <= 8 else 3.0
        super().__init__(x, y)
        self.color = color
        self.speed = speed
        self.has_ring = radius > 9

    def update(self, world: "World") -> None:
        super().update(world)
        self.y += self.speed
        if self.y - self.radius > C.HEIGHT:
            self.alive = False

    def draw(self) -> None:  # pragma: no cover
        col = C.WHITE if self.flash else self.color
        pyxel.circ(self.x, self.y, self.radius, col)
        pyxel.circ(self.x - self.radius * 0.3, self.y - self.radius * 0.3, max(1, self.radius * 0.25), C.WHITE)
        if self.has_ring:
            pyxel.elli(self.x - self.radius * 1.6, self.y - 2, self.radius * 3.2, 4, C.PEACH)
            pyxel.circ(self.x, self.y, self.radius - 1, col)


class Boss(Enemy):
    """Basisklasse für Bosse. Unterklassen leben in bosses.py."""

    is_boss = True
    title = "BOSS"
    radius = 32.0
    max_hp = 50.0
    score_value = 50
    contact_damage = 2.5
    drop_chance = 1.0

    def __init__(self, x: float = C.WIDTH / 2, y: float = -40) -> None:
        super().__init__(x, y)
        self.entering = True        # fliegt ins Bild, solange True ist er unverwundbar

    def hit(self, world: "World", damage: float) -> None:
        if self.entering:
            return
        super().hit(world, damage)

    def on_death(self, world: "World") -> None:
        for i in range(6):
            world.explode(
                self.x + world.rng.uniform(-self.radius, self.radius),
                self.y + world.rng.uniform(-self.radius, self.radius),
                world.rng.uniform(10, 24),
            )
        world.shake = max(world.shake, 20)


# --------------------------------------------------------------------------- Spieler


class Player(Entity):
    radius = 5.0  # bewusst kleiner als die Grafik: faire Hitbox

    def __init__(self, x: float, y: float) -> None:
        super().__init__(x, y)
        self.hp = float(C.PLAYER_MAX_HP)
        self.max_hp = float(C.PLAYER_MAX_HP)
        self.invuln = 0
        self.rockets = C.PLAYER_START_ROCKETS
        self.bombs = C.PLAYER_START_BOMBS
        self.shield = 0             # absorbiert Treffer, siehe powerups.py
        self.overdrive = 0          # Frames ohne Hitzeaufbau, siehe powerups.py
        from .weapons import Blaster

        self.weapon = Blaster()
        self.tilt = 0.0

    def move(self, inp, speed: float = 1.0) -> None:
        """Bewegung; speed ist der Wert move_speed (Tastentempo und Maus-Folgefaktor, dieser max 0.35)."""
        old_x = self.x
        if inp.mouse_x is not None and inp.mouse_y is not None:
            follow = min(0.35, C.PLAYER_FOLLOW * speed)
            self.x += (inp.mouse_x - self.x) * follow
            self.y += (inp.mouse_y - self.y) * follow
        else:
            self.x += inp.move_x * C.PLAYER_KEY_SPEED * speed
            self.y += inp.move_y * C.PLAYER_KEY_SPEED * speed
        half = C.PLAYER_SIZE / 2
        self.x = max(half, min(C.WIDTH - half, self.x))
        self.y = max(half, min(C.HEIGHT - half, self.y))
        self.tilt = max(-1.0, min(1.0, (self.x - old_x) / 3))

    def update(self, world: "World") -> None:
        super().update(world)
        if self.invuln:
            self.invuln -= 1
        if self.overdrive:
            self.overdrive -= 1

    def draw(self) -> None:  # pragma: no cover
        if self.invuln and (self.invuln // 2) % 2:
            return
        gfx.draw_ship(self.x - 8, self.y - 8, C.YELLOW, tilt=self.tilt, flame=(self.age // 2) % 2)
        if self.shield:
            pyxel.circb(self.x, self.y, 12 + (self.age // 4) % 2, C.CYAN)
        if self.overdrive and (self.overdrive > 60 or self.age % 4 < 2):
            pyxel.circb(self.x, self.y + 1, 9, C.ORANGE if self.age % 6 < 3 else C.YELLOW)
