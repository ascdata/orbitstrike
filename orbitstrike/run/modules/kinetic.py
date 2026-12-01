"""KINETIC: Durchschlag, Krits, Projektile."""
from __future__ import annotations

import math
from typing import TYPE_CHECKING, Any

from ... import config as C
from ...entities import Bullet, Rocket
from ..items import Module, StatModule
from . import chain_source, define, trigger

if TYPE_CHECKING:  # pragma: no cover
    from ...world import World


class TungstenTips(StatModule):
    mods = (("pierce", "add", 1),)


class TargetingLens(StatModule):
    mods = (("crit_chance", "add", 0.1),)


class HollowPoint(StatModule):
    mods = (("crit_mult", "add", 1.0),)


class RailAccelerator(StatModule):
    mods = (("projectile_speed", "mul", 1.4), ("damage", "mul", 1.15))


class TwinBarrel(StatModule):
    mods = (("extra_projectiles", "add", 2), ("damage", "mul", 0.85))


class SplitChamber(Module):
    """Jeder 4. Treffer erzeugt 3 Splitter. Splitter zählen nicht mit und teilen sich nie erneut."""

    EVERY = 4
    SPEED = 6.0

    def attach(self, world: "World") -> None:
        self.count = 0
        world.hooks.on("bullet_hit", self._hit, self.id)

    def _hit(self, dmg: float, world: "World", bullet: Any = None, enemy: Any = None, **kw: Any) -> float:
        if enemy is None or isinstance(bullet, Rocket) or not chain_source(bullet):
            return dmg
        self.count += 1
        if self.count % self.EVERY:
            return dmg
        for i in range(3):
            a = -math.pi / 2 + (i - 1) * 0.7
            s = Bullet(enemy.x, enemy.y, math.cos(a) * self.SPEED, math.sin(a) * self.SPEED,
                       damage=max(0.25, dmg * 0.5), radius=2.0, color=C.WHITE, kind="split", source="split")
            s.hit_ids.add(enemy.id)   # nicht sofort denselben Gegner erneut treffen
            world.add_player_bullet(s, scale=False)
        trigger(world, self.id)
        return dmg


define("tungsten_tips", "TUNGSTEN TIPS", "+1 PIERCE", "common", "kinetic", TungstenTips)
define("targeting_lens", "TARGETING LENS", "+10% CRIT CHANCE", "common", "kinetic", TargetingLens)
define("hollow_point", "HOLLOW POINT", "CRIT DAMAGE +100%", "rare", "kinetic", HollowPoint)
define("rail_accelerator", "RAIL ACCELERATOR", "SHOT SPEED +40%, DAMAGE +15%", "rare", "kinetic", RailAccelerator)
define("twin_barrel", "TWIN BARREL", "+2 PROJECTILES, DAMAGE -15%", "rare", "kinetic", TwinBarrel)
define("split_chamber", "SPLIT CHAMBER", "EVERY 4TH HIT SPLITS INTO 3", "epic", "kinetic", SplitChamber)
