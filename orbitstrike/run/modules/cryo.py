"""CRYO: Verlangsamen und Einfrieren. Alle Verlangsamungen laufen über slow()."""
from __future__ import annotations

from typing import TYPE_CHECKING, Any

import pyxel

from ... import config as C
from ..items import Module
from . import define, is_slowed, synergy_active, trigger

if TYPE_CHECKING:  # pragma: no cover
    from ...entities import Enemy
    from ...world import World

SLOW_FRAMES = 60          # 2 s
FREEZE_FRAMES = 45        # 1,5 s (CRYO-Synergie)
BOMB_FREEZE_FRAMES = 90   # 3 s (FROST WAKE)
SPREAD_RADIUS = 60.0      # ABSOLUTE ZERO


def slow(world: "World", enemy: "Enemy", frames: int = SLOW_FRAMES) -> None:
    """Gegner verlangsamen. CRYO-Synergie: jede 3. Verlangsamung desselben Gegners friert ihn ein."""
    if not enemy.alive:
        return
    world.apply_status(enemy, "slow", frames)
    if synergy_active(world, "cryo"):
        n = getattr(enemy, "cryo_slows", 0) + 1
        if n >= 3:
            world.apply_status(enemy, "freeze", FREEZE_FRAMES)
            n = 0
        enemy.cryo_slows = n  # type: ignore[attr-defined]


class CryoRounds(Module):
    CHANCE = 0.2

    def attach(self, world: "World") -> None:
        world.hooks.on("bullet_hit", self._hit, self.id)

    def _hit(self, dmg: float, world: "World", enemy: Any = None, **kw: Any) -> float:
        if enemy is not None and world.rng.random() < self.CHANCE:
            slow(world, enemy)
        return dmg


class Shatter(Module):
    """Wirkt nur auf Projektiltreffer (bullet_hit), nicht auf Blitz, Klinge, Splash oder Brand."""

    def attach(self, world: "World") -> None:
        world.hooks.on("bullet_hit", self._hit, self.id)

    def _hit(self, dmg: float, world: "World", enemy: Any = None, **kw: Any) -> float:
        if enemy is not None and is_slowed(enemy):
            return dmg * 1.4
        return dmg


class FrostWake(Module):
    """Die Bombe hinterlässt 3 s ein Frostfeld: Überlebende und alle Gegner, die in dieser Zeit
    nachrücken, frieren bis zum Ende des Felds ein (Bosse nur verlangsamt, siehe apply_status).
    Nötig, weil die Bombe Nicht-Bosse vor dem Hook bomb schon tötet."""

    def attach(self, world: "World") -> None:
        self.field = 0
        world.hooks.on("bomb", self._bomb, self.id)
        world.hooks.on("tick", self._tick, self.id)

    def _freeze_all(self, world: "World") -> None:
        for e in world.enemies:
            if e.alive and "freeze" not in e.status:
                world.apply_status(e, "freeze", self.field)

    def _bomb(self, world: "World", **kw: Any) -> None:
        self.field = BOMB_FREEZE_FRAMES
        self._freeze_all(world)
        trigger(world, self.id)

    def _tick(self, world: "World", **kw: Any) -> None:
        if self.field > 0:
            self.field -= 1
            if self.field > 0:
                self._freeze_all(world)

    def draw(self, world: "World") -> None:  # pragma: no cover
        if self.field <= 0 or (self.field < 30 and self.field % 4 < 2):
            return
        # Frostrand am Bildschirmrand, solange das Feld aktiv ist
        for i in range(0, C.WIDTH, 12):
            pyxel.pset(i + (self.field % 12), 1, C.CYAN)
            pyxel.pset(i + 6 - (self.field % 6), C.HEIGHT - 2, C.CYAN)
        for j in range(0, C.HEIGHT, 12):
            pyxel.pset(1, j + (self.field % 12), C.CYAN)
            pyxel.pset(C.WIDTH - 2, j + 6 - (self.field % 6), C.CYAN)
        pyxel.rectb(0, 0, C.WIDTH, C.HEIGHT, C.LIGHT_BLUE)


class AbsoluteZero(Module):
    def attach(self, world: "World") -> None:
        world.hooks.on("enemy_killed", self._killed, self.id)

    def _killed(self, world: "World", enemy: Any = None, **kw: Any) -> None:
        if enemy is None or not is_slowed(enemy):
            return
        spread = False
        for e in world.enemies:
            if e is enemy or not e.alive:
                continue
            if (e.x - enemy.x) ** 2 + (e.y - enemy.y) ** 2 <= (SPREAD_RADIUS + e.radius) ** 2:
                slow(world, e)
                spread = True
        if spread:
            trigger(world, self.id)


define("cryo_rounds", "CRYO ROUNDS", "20% CHANCE TO SLOW FOR 2 S", "common", "cryo", CryoRounds)
define("shatter", "SHATTER", "SLOWED ENEMIES TAKE +40% DAMAGE", "rare", "cryo", Shatter)
define("frost_wake", "FROST WAKE", "BOMB FREEZES ENEMIES FOR 3 S", "rare", "cryo", FrostWake)
define("absolute_zero", "ABSOLUTE ZERO", "SLOWED KILLS SLOW NEIGHBOURS", "epic", "cryo", AbsoluteZero)
