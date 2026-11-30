"""Power-ups. Schnittstelle: maybe_drop(world, enemy) wird beim Tod jedes Gegners aufgerufen.

Pickups springen kurz hoch, sinken dann langsam, werden in Spielernähe angezogen
(Magnet) und blinken, bevor sie verschwinden. Das Ereignis "pickup" sendet
World._collide nach apply(), hier kommt nur das sichtbare Feedback dazu.
"""
from __future__ import annotations

import math
from typing import TYPE_CHECKING, Dict, List, Optional, Tuple, Type

import pyxel

from . import config as C
from .entities import Entity, FloatingText
from .weapons import WEAPON_CLASSES, WEAPON_KINDS, apply_weapon_pickup

if TYPE_CHECKING:  # pragma: no cover
    from .entities import Enemy, Player
    from .world import World


LIFETIME = 330          # Frames bis ein Pickup verschwindet (11 s)
BLINK_FRAMES = 75       # davor blinkt es
FALL_SPEED = 0.7
MAGNET_RADIUS = 56.0
WEAPON_CYCLE = 60       # Waffen-Pickups wechseln alle 2 s den Typ

MAX_ROCKETS = 30
MAX_BOMBS = 5
MAX_SHIELD = 3
OVERDRIVE_FRAMES = 300  # 10 s ohne Hitzeaufbau


def shield_cap(world: "World") -> int:
    """Schild-Obergrenze, im Run über den Wert shield_max veränderbar (Standard MAX_SHIELD)."""
    return int(world.stats.get("shield_max"))


class PowerUp(Entity):
    radius = 7.0
    kind = "powerup"
    color = C.WHITE
    label = "?"

    def __init__(self, x: float, y: float, vx: float = 0.0) -> None:
        super().__init__(x, y)
        self.vx = vx
        self.vy = -1.6          # kleiner Hüpfer beim Erscheinen
        self.magnet = False

    # ------------------------------------------------------------------ Logik

    @property
    def blinking(self) -> bool:
        return self.age >= LIFETIME - BLINK_FRAMES

    def update(self, world: "World") -> None:
        super().update(world)
        p = world.player
        dx, dy = p.x - self.x, p.y - self.y
        dist = math.hypot(dx, dy)
        radius = MAGNET_RADIUS * world.stats.get("pickup_radius")
        if p.alive and not world.game_over and dist < radius and world.flags.get("pickup_repel"):
            # Mutator MAGNETIC: Pickups fliehen vor dem Spieler
            self.magnet = False
            push = 1.5 + 1.5 * (1 - dist / radius)
            if dist > 0:
                self.x -= dx / dist * push
                self.y -= dy / dist * push
            else:
                self.y -= push
        elif p.alive and not world.game_over and dist < radius:
            # Magnet: je näher, desto stärker der Zug
            self.magnet = True
            pull = 1.5 + 3.0 * (1 - dist / radius)
            step = min(dist, pull)
            if dist > 0:
                self.x += dx / dist * step
                self.y += dy / dist * step
        else:
            self.magnet = False
            self.vy = min(FALL_SPEED, self.vy + 0.08)
            self.vx *= 0.94
            self.x += self.vx
            self.y += self.vy
        self.x = max(8.0, min(C.WIDTH - 8.0, self.x))
        if self.age >= LIFETIME or self.y > C.HEIGHT + 10:
            self.alive = False

    def apply(self, world: "World", player: "Player") -> None:
        raise NotImplementedError

    def feedback(self, world: "World", text: str, color: Optional[int] = None) -> None:
        world.add_effect(FloatingText(self.x, self.y - 10, text, self.color if color is None else color))

    # ------------------------------------------------------------------ Grafik

    def draw(self) -> None:  # pragma: no cover
        if self.blinking and (self.age // 3) % 2:
            return
        pulse = math.sin(self.age * 0.25)
        r = 6 + pulse
        self.draw_frame(r)
        self.draw_icon()
        if self.magnet and self.age % 4 < 2:
            pyxel.circb(self.x, self.y, r + 3, C.WHITE)

    def draw_frame(self, r: float) -> None:  # pragma: no cover
        pyxel.circ(self.x, self.y, r, C.NAVY)
        pyxel.circb(self.x, self.y, r, self.color)
        if self.age % 20 < 10:
            pyxel.circb(self.x, self.y, r + 1.5, self.color)

    def draw_icon(self) -> None:  # pragma: no cover
        pyxel.text(self.x - len(self.label) * 2 + 1, self.y - 2, self.label, C.WHITE)


class Heal(PowerUp):
    kind = "heal"
    color = C.RED
    label = "+"
    amount = 3.0

    def apply(self, world: "World", player: "Player") -> None:
        if player.hp >= player.max_hp:
            world.score += 25
            self.feedback(world, "+25", C.YELLOW)
            return
        player.hp = min(player.max_hp, player.hp + self.amount)
        self.feedback(world, f"+{int(self.amount)} HP")

    def draw_icon(self) -> None:  # pragma: no cover
        pyxel.rect(self.x - 1, self.y - 3, 3, 7, C.WHITE)
        pyxel.rect(self.x - 3, self.y - 1, 7, 3, C.WHITE)


class WeaponPickup(PowerUp):
    """Wechselt beim Fallen den Waffentyp: wer den Moment abpasst, wählt seine Waffe."""

    kind = "weapon"
    radius = 8.0

    def __init__(self, x: float, y: float, vx: float = 0.0, start: Optional[str] = None,
                 cycle: bool = True) -> None:
        super().__init__(x, y, vx)
        self.start_index = WEAPON_KINDS.index(start) if start in WEAPON_KINDS else 0
        self.cycle = cycle

    @property
    def weapon_kind(self) -> str:
        if not self.cycle:
            return WEAPON_KINDS[self.start_index]
        i = (self.start_index + self.age // WEAPON_CYCLE) % len(WEAPON_KINDS)
        return WEAPON_KINDS[i]

    @property
    def color(self) -> int:  # type: ignore[override]
        return WEAPON_CLASSES[self.weapon_kind].color

    @property
    def label(self) -> str:  # type: ignore[override]
        return WEAPON_CLASSES[self.weapon_kind].letter

    def apply(self, world: "World", player: "Player") -> None:
        kind = self.weapon_kind
        result = apply_weapon_pickup(player, kind)
        w = player.weapon
        if result == "max":
            world.score += 100
            self.feedback(world, f"{w.name} MAX +100", C.YELLOW)
        else:
            self.feedback(world, f"{w.name} LV{w.level}")
        world.emit("weapon_" + result, weapon=kind, level=w.level)

    def draw_frame(self, r: float) -> None:  # pragma: no cover
        r += 1
        x, y = self.x, self.y
        pyxel.tri(x, y - r, x - r, y, x + r, y, C.NAVY)
        pyxel.tri(x, y + r, x - r, y, x + r, y, C.NAVY)
        pyxel.line(x, y - r, x - r, y, self.color)
        pyxel.line(x - r, y, x, y + r, self.color)
        pyxel.line(x, y + r, x + r, y, self.color)
        pyxel.line(x + r, y, x, y - r, self.color)
        # Fortschrittspunkt bis zum nächsten Typwechsel
        if self.cycle:
            t = (self.age % WEAPON_CYCLE) / WEAPON_CYCLE
            pyxel.pset(x - r + 2 * r * t, y + r + 2, C.WHITE)


class RocketAmmo(PowerUp):
    kind = "rockets"
    color = C.CYAN
    label = "R"
    amount = 5

    def apply(self, world: "World", player: "Player") -> None:
        player.rockets = min(MAX_ROCKETS, player.rockets + self.amount)
        self.feedback(world, f"+{self.amount} ROCKETS")


class BombPickup(PowerUp):
    kind = "bomb"
    color = C.PINK

    def apply(self, world: "World", player: "Player") -> None:
        if player.bombs >= MAX_BOMBS:
            world.score += 50
            self.feedback(world, "+50", C.YELLOW)
            return
        player.bombs += 1
        self.feedback(world, "+1 BOMB")

    def draw_icon(self) -> None:  # pragma: no cover
        pyxel.circ(self.x, self.y + 1, 2.5, C.WHITE)
        pyxel.line(self.x + 1, self.y - 2, self.x + 3, self.y - 4, C.ORANGE)
        if self.age % 6 < 3:
            pyxel.pset(self.x + 3, self.y - 5, C.YELLOW)


class Shield(PowerUp):
    kind = "shield"
    color = C.LIGHT_BLUE

    def apply(self, world: "World", player: "Player") -> None:
        if player.shield >= shield_cap(world):
            world.score += 50
            self.feedback(world, "+50", C.YELLOW)
            return
        player.shield += 1
        self.feedback(world, f"SHIELD {player.shield}")

    def draw_icon(self) -> None:  # pragma: no cover
        x, y = self.x, self.y
        pyxel.tri(x - 3, y - 3, x + 3, y - 3, x, y + 4, C.WHITE)
        pyxel.line(x, y - 2, x, y + 1, self.color)


class Overdrive(PowerUp):
    """Kühlung: Waffe sofort kalt und für eine Weile ohne Hitzeaufbau."""

    kind = "overdrive"
    color = C.ORANGE
    label = "OD"

    def apply(self, world: "World", player: "Player") -> None:
        player.overdrive = OVERDRIVE_FRAMES
        player.weapon.heat = 0.0
        player.weapon.overheated = False
        self.feedback(world, "OVERDRIVE")


class Crystal(PowerUp):
    kind = "crystal"
    color = C.LIGHT_BLUE
    value = 100

    def __init__(self, x: float, y: float, vx: float = 0.0, value: int = 100) -> None:
        super().__init__(x, y, vx)
        self.value = value
        if value >= 500:
            self.radius = 9.0

    def apply(self, world: "World", player: "Player") -> None:
        gained = self.value * world.multiplier
        world.score += gained
        self.feedback(world, f"+{gained}", C.YELLOW)

    def draw_frame(self, r: float) -> None:  # pragma: no cover
        big = self.value >= 500
        h = 7 if big else 5
        w = max(1.0, abs(math.cos(self.age * 0.15)) * (6 if big else 4))
        x, y = self.x, self.y
        col = C.YELLOW if big else self.color
        pyxel.tri(x, y - h, x - w, y, x + w, y, col)
        pyxel.tri(x, y + h, x - w, y, x + w, y, C.DARK_BLUE if not big else C.ORANGE)
        if self.age % 16 < 3:
            pyxel.pset(x - 1, y - h + 2, C.WHITE)

    def draw_icon(self) -> None:  # pragma: no cover
        pass


class Scrap(PowerUp):
    """Run-Währung. Fällt nur, wenn world.scrap_drops gesetzt ist, nie im Arcade-Modus."""

    kind = "scrap"
    color = C.GRAY
    radius = 6.0

    def __init__(self, x: float, y: float, vx: float = 0.0, value: int = 1) -> None:
        super().__init__(x, y, vx)
        self.value = int(value)

    def apply(self, world: "World", player: "Player") -> None:
        gained = int(round(self.value * world.stats.get("scrap_gain")))
        world.scrap += gained
        self.feedback(world, f"+{gained}", C.PEACH)

    def draw_frame(self, r: float) -> None:  # pragma: no cover
        # Zahnrad aus Primitiven: Kreis mit vier Zähnen, größer bei hohem Wert
        x, y = self.x, self.y
        s = 4 if self.value < 5 else 5
        col = C.PEACH if self.value >= 5 else C.GRAY
        for dx, dy in ((0, -1), (0, 1), (-1, 0), (1, 0)):
            pyxel.rect(x + dx * s - 1, y + dy * s - 1, 3, 3, col)
        pyxel.circ(x, y, s - 1, col)
        pyxel.circ(x, y, 1, C.NAVY)

    def draw_icon(self) -> None:  # pragma: no cover
        pass


def drop_scrap(world: "World", enemy: "Enemy") -> None:
    """Schrott beim Gegnertod: Wert max(1, score_value), Elites das Fünffache. Ohne Zufall."""
    value = max(1, int(getattr(enemy, "score_value", 1)))
    if getattr(enemy, "elite", False):
        value *= 5
    world.add_pickup(Scrap(enemy.x, enemy.y, 0.0, value=value))


POWERUP_CLASSES: Dict[str, Type[PowerUp]] = {
    cls.kind: cls for cls in (Heal, WeaponPickup, RocketAmmo, BombPickup, Shield, Overdrive, Crystal)
}
POWERUP_KINDS = tuple(POWERUP_CLASSES)

BASE_WEIGHTS: Dict[str, float] = {
    "heal": 2.0,
    "weapon": 3.0,
    "rockets": 2.5,
    "bomb": 0.8,
    "shield": 1.2,
    "overdrive": 1.0,
    "crystal": 2.5,
}


def make_powerup(kind: str, x: float, y: float, vx: float = 0.0) -> PowerUp:
    return POWERUP_CLASSES[kind](x, y, vx)


def drop_weights(world: "World") -> List[Tuple[str, float]]:
    """Gewichte für die Zufallsauswahl, Heilung wird bei wenig HP deutlich häufiger."""
    p = world.player
    missing = 1.0 - p.hp / p.max_hp if p.max_hp else 0.0
    weights = dict(BASE_WEIGHTS)
    weights["heal"] = 0.3 + 10.0 * missing * missing + 4.0 * missing
    if p.shield >= shield_cap(world):
        weights["shield"] = 0.2
    return list(weights.items())


def choose_kind(world: "World") -> str:
    items = drop_weights(world)
    total = sum(w for _, w in items)
    roll = world.rng.random() * total
    for kind, w in items:
        roll -= w
        if roll < 0:
            return kind
    return items[-1][0]


def boss_drop(world: "World", enemy: "Enemy") -> None:
    """Bosse lassen eine Waffe (startet beim aktuellen Typ), einen großen Kristall und ein Extra fallen."""
    p = world.player
    x, y = enemy.x, enemy.y
    world.add_pickup(WeaponPickup(x, y, 0.0, start=p.weapon.kind))
    world.add_pickup(Crystal(x, y, -2.0, value=500))
    extra = "heal" if p.hp < p.max_hp * 0.5 else world.rng.choice(["shield", "overdrive", "bomb"])
    world.add_pickup(make_powerup(extra, x, y, 2.0))


def maybe_drop(world: "World", enemy: "Enemy") -> None:
    chance = getattr(enemy, "drop_chance", 0.0)
    if chance <= 0:
        return
    if world.rng.random() >= chance:
        return
    if getattr(enemy, "is_boss", False):
        boss_drop(world, enemy)
        return
    kind = choose_kind(world)
    if kind == "weapon":
        world.add_pickup(WeaponPickup(enemy.x, enemy.y, 0.0, start=world.rng.choice(WEAPON_KINDS)))
    else:
        world.add_pickup(make_powerup(kind, enemy.x, enemy.y))
