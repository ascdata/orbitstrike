"""VOLT: Kettenblitze. Blitzschaden trägt source="volt" und löst selbst keine Ketten aus."""
from __future__ import annotations

from typing import TYPE_CHECKING, Any, List, Optional, Set, Tuple

import pyxel

from ... import config as C
from ...entities import Effect
from ..items import Module, StatModule
from . import chain_source, define, has_module, synergy_active, trigger

if TYPE_CHECKING:  # pragma: no cover
    from ...world import World

BASE_TARGETS = 3
HOP_RANGE = 70.0       # größte Sprungweite von Ziel zu Ziel
DAMAGE = 2.0


class Lightning(Effect):
    """Gezackte Linie durch alle Kettenpunkte. Das Zacken hängt nur vom Alter ab (kein Zufall)."""

    def __init__(self, points: List[Tuple[float, float]]) -> None:
        super().__init__(points[0][0], points[0][1], 8)
        self.points = points

    def draw(self) -> None:  # pragma: no cover
        col = C.YELLOW if self.life > 4 else C.LIGHT_BLUE
        for i in range(len(self.points) - 1):
            (x1, y1), (x2, y2) = self.points[i], self.points[i + 1]
            jx = ((self.age * 7 + i * 13) % 9) - 4
            jy = ((self.age * 5 + i * 11) % 9) - 4
            mx, my = (x1 + x2) / 2 + jx, (y1 + y2) / 2 + jy
            pyxel.line(x1, y1, mx, my, col)
            pyxel.line(mx, my, x2, y2, col)
            pyxel.pset(x2, y2, C.WHITE)


def target_count(world: "World") -> int:
    n = BASE_TARGETS
    if has_module(world, "storm_cell"):
        n += 2
    if synergy_active(world, "volt"):
        n += 2
    return n


def discharge(world: "World", x: float, y: float, exclude: Optional[Set[int]] = None) -> int:
    """Kettenblitz ab (x, y): springt von Ziel zu Ziel (nächster Gegner in HOP_RANGE).

    Gibt die Zahl der getroffenen Ziele zurück. Ziele werden erst gesammelt, dann beschädigt.
    """
    hit: Set[int] = set(exclude or ())
    points: List[Tuple[float, float]] = [(x, y)]
    targets = []
    cx, cy = x, y
    for _ in range(target_count(world)):
        best, best_d = None, HOP_RANGE ** 2
        for e in world.enemies:
            if not e.alive or e.id in hit or e.y < -10:
                continue
            d = (e.x - cx) ** 2 + (e.y - cy) ** 2
            if d <= best_d:
                best, best_d = e, d
        if best is None:
            break
        hit.add(best.id)
        targets.append(best)
        points.append((best.x, best.y))
        cx, cy = best.x, best.y
    if not targets:
        return 0
    can_crit = has_module(world, "storm_cell")
    for e in targets:
        world.damage_enemy(e, DAMAGE, source="volt", can_crit=can_crit)
    world.emit("chain", points=points)
    world.add_effect(Lightning(points))
    return len(targets)


class ArcEmitter(Module):
    CHANCE = 0.15

    def attach(self, world: "World") -> None:
        world.hooks.on("bullet_hit", self._hit, self.id)

    def _hit(self, dmg: float, world: "World", bullet: Any = None, enemy: Any = None, **kw: Any) -> float:
        if enemy is not None and chain_source(bullet) and world.rng.random() < self.CHANCE:
            if discharge(world, enemy.x, enemy.y, {enemy.id}):
                trigger(world, self.id)
        return dmg


class StaticBuild(Module):
    EVERY = 10

    def attach(self, world: "World") -> None:
        self.count = 0
        world.hooks.on("bullet_hit", self._hit, self.id)

    def _hit(self, dmg: float, world: "World", bullet: Any = None, enemy: Any = None, **kw: Any) -> float:
        if enemy is None or not chain_source(bullet):
            return dmg
        self.count += 1
        if self.count % self.EVERY == 0:
            if discharge(world, enemy.x, enemy.y, {enemy.id}):
                trigger(world, self.id)
        return dmg


class TeslaHull(StatModule):
    mods = (("contact_damage_taken", "mul", 0.5),)

    def attach(self, world: "World") -> None:
        super().attach(world)
        world.hooks.on("player_hit", self._hit, self.id)

    def _hit(self, dmg: float, world: "World", contact: bool = False, **kw: Any) -> float:
        if contact:
            p = world.player
            if discharge(world, p.x, p.y):
                trigger(world, self.id)
        return dmg


class StormCell(Module):
    """Wirkt über discharge(): +2 Ziele, Blitze können kritisch treffen."""


define("arc_emitter", "ARC EMITTER", "15% CHANCE OF CHAIN LIGHTNING", "common", "volt", ArcEmitter)
define("static_build", "STATIC BUILD", "EVERY 10TH HIT DISCHARGES LIGHTNING", "rare", "volt", StaticBuild)
define("tesla_hull", "TESLA HULL", "CONTACT ZAPS, CONTACT DAMAGE -50%", "rare", "volt", TeslaHull)
define("storm_cell", "STORM CELL", "LIGHTNING +2 TARGETS AND CAN CRIT", "epic", "volt", StormCell)
