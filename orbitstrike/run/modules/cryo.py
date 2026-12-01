"""CRYO: Verlangsamen und Einfrieren. Alle Verlangsamungen laufen über slow()."""
from __future__ import annotations

from typing import TYPE_CHECKING, Any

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
    def attach(self, world: "World") -> None:
        world.hooks.on("bullet_hit", self._hit, self.id)

    def _hit(self, dmg: float, world: "World", enemy: Any = None, **kw: Any) -> float:
        if enemy is not None and is_slowed(enemy):
            return dmg * 1.4
        return dmg


class FrostWake(Module):
    def attach(self, world: "World") -> None:
        world.hooks.on("bomb", self._bomb, self.id)

    def _bomb(self, world: "World", **kw: Any) -> None:
        for e in world.enemies:
            if e.alive:
                world.apply_status(e, "freeze", BOMB_FREEZE_FRAMES)
        trigger(world, self.id)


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
