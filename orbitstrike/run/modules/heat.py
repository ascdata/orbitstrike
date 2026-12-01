"""HEAT: Module rund um die Waffenhitze."""
from __future__ import annotations

from typing import TYPE_CHECKING, Any

import pyxel

from ... import config as C
from ...entities import Effect
from ..items import Module, StatModule
from . import define, trigger

if TYPE_CHECKING:  # pragma: no cover
    from ...world import World


class Shockwave(Effect):
    """Wachsender Ring, z. B. für VENT NOVA und EMERGENCY FIELD."""

    def __init__(self, x: float, y: float, radius: float, color: int, life: int = 12) -> None:
        super().__init__(x, y, life)
        self.radius_max = radius
        self.color = color

    def draw(self) -> None:  # pragma: no cover
        t = 1 - self.life / self.max_life
        pyxel.circb(self.x, self.y, self.radius_max * (0.3 + 0.7 * t), self.color)
        if t < 0.5:
            pyxel.circb(self.x, self.y, self.radius_max * (0.2 + 0.7 * t), C.WHITE)


def heat_ratio(world: "World") -> float:
    w = world.player.weapon
    return w.heat / w.max_heat if w.max_heat else 0.0


class ThermalCore(Module):
    """Wirkt nur auf Projektiltreffer (bullet_hit), nicht auf Blitz, Klinge, Splash oder Brand."""

    def attach(self, world: "World") -> None:
        world.hooks.on("bullet_hit", self._hit, self.id)

    def _hit(self, dmg: float, world: "World", **kw: Any) -> float:
        return dmg * 1.25 if heat_ratio(world) > 0.5 else dmg


class HeatSink(StatModule):
    mods = (("heat_gen", "mul", 0.8),)


class CoolantLoop(StatModule):
    mods = (("heat_cool", "mul", 1.4),)


class Overclock(StatModule):
    mods = (("fire_rate", "mul", 1.3), ("heat_gen", "mul", 1.3))


class VentNova(Module):
    RADIUS = 80.0
    DAMAGE = 6.0

    def attach(self, world: "World") -> None:
        world.hooks.on("overheat", self._vent, self.id)

    def _vent(self, world: "World", **kw: Any) -> None:
        p = world.player
        r = self.RADIUS
        for b in world.enemy_bullets:
            if b.alive and (b.x - p.x) ** 2 + (b.y - p.y) ** 2 <= r * r:
                b.alive = False
        for e in list(world.enemies):
            if e.alive and (e.x - p.x) ** 2 + (e.y - p.y) ** 2 <= (r + e.radius) ** 2:
                world.damage_enemy(e, self.DAMAGE, source="vent", can_crit=False)
        world.add_effect(Shockwave(p.x, p.y, r, C.ORANGE))
        world.shake = max(world.shake, 6)
        trigger(world, self.id)


class EmberRounds(Module):
    BURN_FRAMES = 90

    def attach(self, world: "World") -> None:
        world.hooks.on("bullet_hit", self._hit, self.id)

    def _hit(self, dmg: float, world: "World", enemy: Any = None, **kw: Any) -> float:
        if enemy is not None and heat_ratio(world) > 0.7:
            world.apply_status(enemy, "burn", self.BURN_FRAMES)
        return dmg


define("thermal_core", "THERMAL CORE", "+25% DAMAGE ABOVE 50% HEAT", "common", "heat", ThermalCore)
define("heat_sink", "HEAT SINK", "HEAT BUILDUP -20%", "common", "heat", HeatSink)
define("coolant_loop", "COOLANT LOOP", "COOLING +40%", "common", "heat", CoolantLoop)
define("overclock", "OVERCLOCK", "FIRE RATE +30%, HEAT +30%", "rare", "heat", Overclock)
define("vent_nova", "VENT NOVA", "OVERHEAT RELEASES A SHOCKWAVE", "rare", "heat", VentNova)
define("ember_rounds", "EMBER ROUNDS", "HITS ABOVE 70% HEAT IGNITE", "epic", "heat", EmberRounds)
