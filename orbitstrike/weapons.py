"""Spielerwaffen. Schnittstelle: Weapon.update(world, player, firing) und Weapon.upgrade().

Jede Waffe balanciert sich über Hitze pro Schuss (heat_per_shot) und Abklingzeit
zwischen zwei Salven (fire_delay). Wer überhitzt, muss warten, bis die Hitze
vollständig abgebaut ist. Gewechselt wird nur über Waffen-Power-ups, siehe
apply_weapon_pickup().
"""
from __future__ import annotations

import copy
import math
from typing import TYPE_CHECKING, Dict, Optional, Type

import pyxel

from . import config as C
from .entities import Bullet

if TYPE_CHECKING:  # pragma: no cover
    from .entities import Player
    from .world import World


# --------------------------------------------------------------------------- Projektile


class RangedBullet(Bullet):
    """Projektil mit begrenzter Lebensdauer (kurze Reichweite), verblasst am Ende."""

    def __init__(self, x: float, y: float, vx: float, vy: float, life: int, **kw) -> None:
        super().__init__(x, y, vx, vy, **kw)
        self.life = life
        self.max_life = life

    def update(self, world: "World") -> None:
        super().update(world)
        self.life -= 1
        self.vx *= 0.97
        self.vy *= 0.97
        if self.life <= 0:
            self.alive = False

    def draw(self) -> None:  # pragma: no cover
        r = self.radius if self.life > self.max_life // 3 else self.radius - 1
        pyxel.circ(self.x, self.y, max(1, r), self.color)
        pyxel.pset(self.x, self.y, C.WHITE)


class LaserBolt(Bullet):
    """Schneller, schmaler Strahlabschnitt, der mehrere Gegner durchschlägt."""

    def __init__(self, x: float, y: float, damage: float, pierce: int, length: int, color: int) -> None:
        super().__init__(x, y, 0.0, -12.0, damage=damage, radius=3.0, color=color, pierce=pierce, kind="laser")
        self.length = length

    def draw(self) -> None:  # pragma: no cover
        half = self.length / 2
        pyxel.rect(self.x - 1, self.y - half, 3, self.length, self.color)
        pyxel.line(self.x, self.y - half, self.x, self.y + half, C.WHITE)


class WaveBullet(Bullet):
    """Pendelt sinusförmig um eine Mittellinie und schlägt einen Gegner durch."""

    def __init__(self, x: float, y: float, phase: float, amp: float, damage: float, color: int) -> None:
        super().__init__(x, y, 0.0, -5.5, damage=damage, radius=3.0, color=color, pierce=1, kind="wave")
        self.cx = x
        self.phase = phase
        self.amp = amp

    def update(self, world: "World") -> None:
        self.cx += self.vx
        super().update(world)
        self.x = self.cx + math.sin(self.phase + self.age * 0.35) * self.amp

    def draw(self) -> None:  # pragma: no cover
        pyxel.circb(self.x, self.y, 3, self.color)
        pyxel.pset(self.x, self.y, C.WHITE)


class SwarmDart(Bullet):
    """Kleine Lenkpfeile: schwach, aber sie finden ihr Ziel von selbst."""

    def __init__(self, x: float, y: float, vx: float, vy: float, damage: float, turn: float) -> None:
        super().__init__(x, y, vx, vy, damage=damage, radius=2.0, color=C.PINK, kind="swarm")
        self.turn = turn
        self.speed = 6.0

    def update(self, world: "World") -> None:
        if self.age > 4:
            target = world.nearest_enemy(self.x, self.y)
            if target is not None:
                dx, dy = target.x - self.x, target.y - self.y
                dist = math.hypot(dx, dy) or 1.0
                self.vx += dx / dist * self.turn
                self.vy += dy / dist * self.turn
                sp = math.hypot(self.vx, self.vy) or 1.0
                self.vx = self.vx / sp * self.speed
                self.vy = self.vy / sp * self.speed
        super().update(world)
        if self.age > 90:
            self.alive = False

    def draw(self) -> None:  # pragma: no cover
        sp = math.hypot(self.vx, self.vy) or 1.0
        tx, ty = self.x - self.vx / sp * 4, self.y - self.vy / sp * 4
        pyxel.line(self.x, self.y, tx, ty, self.color)
        pyxel.pset(self.x, self.y, C.WHITE)


# --------------------------------------------------------------------------- Waffen


class Weapon:
    kind = "weapon"
    name = "WEAPON"
    letter = "?"
    color = C.WHITE
    max_level = 1
    heat_per_shot = C.HEAT_PER_SHOT
    fire_delay = 1          # Frames Pause nach einer Salve

    def __init__(self, level: int = 1) -> None:
        self.level = max(1, min(self.max_level, int(level)))
        self.heat = 0.0
        self.max_heat = C.MAX_HEAT
        self.overheated = False
        self.overheat_timer = 0     # Frames seit Beginn der Überhitzung
        self.cooldown = 0

    def upgrade(self) -> bool:
        """Stufe erhöhen. Gibt False zurück, wenn schon maximal."""
        if self.level >= self.max_level:
            return False
        self.level += 1
        return True

    def shot_heat(self) -> float:
        """Hitze pro Salve, darf je Stufe variieren."""
        return self.heat_per_shot

    def update(self, world: "World", player: "Player", firing: bool) -> None:
        stats = world.stats
        overdrive = getattr(player, "overdrive", 0) > 0
        # Abklingzeit als Float, damit gebrochene Feuerraten (z. B. 1.3) im Mittel wirken;
        # bei fire_rate 1.0 bleibt alles ganzzahlig und damit exakt wie bisher
        if self.cooldown > 0:
            self.cooldown -= 1
        if firing and not self.overheated and self.cooldown <= 0:
            first = len(world.volley)
            self.fire(world, player)
            rate = max(0.05, stats.get("fire_rate"))
            if rate > 1.0 and self.fire_delay <= 1:
                # Schon eine Salve je Frame: mehr Feuerrate geht nicht, also wird der Überschuss
                # zu mehr Schaden je Schuss (vor den Kopien, damit diese ihn erben)
                for b in world.volley[first:]:
                    if hasattr(b, "damage"):
                        b.damage *= rate  # type: ignore[attr-defined]
                rate = 1.0
            self._extra_projectiles(world, first, int(stats.get("extra_projectiles")))
            self.cooldown += self.fire_delay / rate
            if not overdrive:
                self.heat += self.shot_heat() * stats.get("heat_gen")
            if self.heat >= self.max_heat:
                self.heat = self.max_heat
                self.overheated = True
                self.overheat_timer = 0
                world.emit("overheat")
        if self.heat > 0:
            rate = C.HEAT_COOLDOWN * (4 if overdrive else 1) * stats.get("heat_cool")
            self.heat = max(0.0, self.heat - rate)
        if self.overheated:
            # Run: world.flags["overheat_lock"] begrenzt die Sperre auf so viele Frames (HEAT-Synergie)
            self.overheat_timer += 1
            lock = world.flags.get("overheat_lock")
            if self.heat <= 0 or (lock and self.overheat_timer >= lock):
                self.overheated = False
                world.emit("cooled")

    def fire(self, world: "World", player: "Player") -> None:
        raise NotImplementedError

    EXTRA_OFFSETS = (8, -8, 16, -16)

    @classmethod
    def _extra_projectiles(cls, world: "World", first: int, count: int) -> None:
        """Je zusätzlichem Projektil eine Kopie des ersten Salvenprojektils, seitlich versetzt.

        Die Kopie trägt bereits die skalierten Werte des Originals und wird deshalb ohne
        erneute Skalierung hinzugefügt. Ab der fünften Kopie wiederholen sich die Versätze weiter außen.
        """
        if count <= 0 or len(world.volley) <= first:
            return
        src = world.volley[first]
        for i in range(count):
            off = cls.EXTRA_OFFSETS[i % 4] * (1 + i // 4 * 2)
            dup = copy.copy(src)
            dup.x += off
            if hasattr(dup, "cx"):
                dup.cx += off  # type: ignore[attr-defined]
            if hasattr(dup, "hit_ids"):
                dup.hit_ids = set()  # type: ignore[attr-defined]
            world.add_player_bullet(dup, scale=False)


class Blaster(Weapon):
    """Standardwaffe aus Version 1: zuverlässig, mittlere Hitze, mehr Läufe je Stufe."""

    kind = "blaster"
    name = "BLASTER"
    letter = "B"
    color = C.LIME
    max_level = 5
    heat_per_shot = 1.0
    fire_delay = 1

    PATTERN = {1: [0], 2: [-4, 4], 3: [-6, 0, 6], 4: [-8, -3, 3, 8], 5: [-10, -5, 0, 5, 10]}

    def fire(self, world: "World", player: "Player") -> None:
        x, y = player.x, player.y - 8
        for off in self.PATTERN[self.level]:
            vx = off * 0.06 if self.level >= 3 else 0.0
            world.add_player_bullet(Bullet(x + off, y, vx, -7.5, damage=1.0, color=self.color))
        world.emit("shoot", weapon=self.kind)


class Spread(Weapon):
    """Breiter Fächer mit kurzer Reichweite: stark aus der Nähe, verpufft auf Distanz."""

    kind = "spread"
    name = "SPREAD"
    letter = "S"
    color = C.ORANGE
    max_level = 5
    heat_per_shot = 3.0
    fire_delay = 5

    def fire(self, world: "World", player: "Player") -> None:
        count = 3 + self.level * 2          # 5 bis 13 Kugeln
        arc = math.radians(34 + self.level * 10)
        life = 16 + self.level * 2          # kurze Reichweite
        for i in range(count):
            a = -math.pi / 2 - arc / 2 + arc * i / (count - 1)
            sp = 7.0 + world.rng.uniform(-0.4, 0.4)
            world.add_player_bullet(RangedBullet(
                player.x, player.y - 8, math.cos(a) * sp, math.sin(a) * sp, life,
                damage=0.9, radius=2.5, color=self.color, kind="spread",
            ))
        world.emit("shoot", weapon=self.kind)


class Laser(Weapon):
    """Schmaler Strahl, durchschlägt mehrere Gegner, wird aber schnell heiß."""

    kind = "laser"
    name = "LASER"
    letter = "L"
    color = C.CYAN
    max_level = 5
    heat_per_shot = 2.2
    fire_delay = 2

    def fire(self, world: "World", player: "Player") -> None:
        pierce = 1 + self.level                    # 2 bis 6 zusätzliche Gegner
        damage = 1.0 + 0.25 * (self.level - 1)
        offsets = [0] if self.level < 4 else [-5, 5]
        for off in offsets:
            world.add_player_bullet(LaserBolt(player.x + off, player.y - 14, damage, pierce, 14, self.color))
        world.emit("shoot", weapon=self.kind)


class Wave(Weapon):
    """Pendelnde Wellenkugeln, die einen breiten Korridor abdecken."""

    kind = "wave"
    name = "WAVE"
    letter = "W"
    color = C.PURPLE
    max_level = 4
    heat_per_shot = 1.8
    fire_delay = 3

    def fire(self, world: "World", player: "Player") -> None:
        amp = 10 + self.level * 4
        phases = [0.0, math.pi][: 1 + (self.level >= 2)]
        if self.level >= 3:
            phases += [math.pi / 2, -math.pi / 2]
        damage = 1.0 if self.level < 4 else 1.4
        for ph in phases:
            world.add_player_bullet(WaveBullet(player.x, player.y - 8, ph, amp, damage, self.color))
        world.emit("shoot", weapon=self.kind)


class Swarm(Weapon):
    """Schwarm aus Lenkpfeilen, ideal gegen flinke Gegner, wenig Schaden pro Treffer."""

    kind = "swarm"
    name = "SWARM"
    letter = "M"
    color = C.PINK
    max_level = 4
    heat_per_shot = 3.0
    fire_delay = 6

    def fire(self, world: "World", player: "Player") -> None:
        count = 1 + self.level              # 2 bis 5 Pfeile
        for i in range(count):
            side = -1 if i % 2 == 0 else 1
            spread = 1.5 + (i // 2) * 1.2
            world.add_player_bullet(SwarmDart(
                player.x + side * 6, player.y - 4, side * spread, -4.0,
                damage=0.7, turn=0.5 + 0.1 * self.level,
            ))
        world.emit("shoot", weapon=self.kind)


WEAPON_CLASSES: Dict[str, Type[Weapon]] = {
    cls.kind: cls for cls in (Blaster, Spread, Laser, Wave, Swarm)
}
WEAPON_KINDS = tuple(WEAPON_CLASSES)


def make_weapon(kind: str, level: int = 1) -> Weapon:
    """Neue Waffe des angegebenen Typs, Stufe wird auf den gültigen Bereich begrenzt."""
    return WEAPON_CLASSES[kind](level)


def apply_weapon_pickup(player: "Player", kind: str) -> str:
    """Waffen-Power-up einsammeln.

    Gleicher Typ: Stufe hoch ("upgrade", oder "max" wenn schon maximal).
    Anderer Typ: Wechsel, die Stufe bleibt um 1 reduziert erhalten ("switch").
    """
    old: Optional[Weapon] = player.weapon
    if old is not None and old.kind == kind:
        return "upgrade" if old.upgrade() else "max"
    level = max(1, (old.level if old is not None else 1) - 1)
    new = make_weapon(kind, level)
    if old is not None:
        # Hitzeanteil übernehmen, damit ein Wechsel nicht als Notkühlung taugt
        new.heat = old.heat / old.max_heat * new.max_heat
        new.overheated = old.overheated
    player.weapon = new
    return "switch"
