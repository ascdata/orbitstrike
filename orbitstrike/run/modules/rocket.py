"""ROCKET: Raketennachschub und mehr Raketen."""
from __future__ import annotations

import math
from typing import TYPE_CHECKING, Any

from ... import config as C
from ...entities import Rocket
from ...powerups import MAX_ROCKETS
from ..items import Module, StatModule
from . import define, trigger

if TYPE_CHECKING:  # pragma: no cover
    from ...world import World


def add_rockets(world: "World", n: int) -> bool:
    """Raketen bis zur Obergrenze auffüllen. True, wenn sich etwas geändert hat."""
    p = world.player
    if p.rockets >= MAX_ROCKETS:
        return False
    p.rockets = min(MAX_ROCKETS, p.rockets + n)
    return True


class AmmoPrinter(Module):
    INTERVAL = 8 * C.FPS

    def attach(self, world: "World") -> None:
        self.timer = 0
        world.hooks.on("tick", self._tick, self.id)

    def _tick(self, world: "World", **kw: Any) -> None:
        self.timer += 1
        if self.timer >= self.INTERVAL:
            self.timer = 0
            if add_rockets(world, 1):
                trigger(world, self.id)


class PayloadPlus(StatModule):
    mods = (("rocket_damage", "mul", 1.5), ("rocket_radius", "mul", 1.3))


class KillReload(Module):
    def attach(self, world: "World") -> None:
        world.hooks.on("enemy_killed", self._killed, self.id)

    def _killed(self, world: "World", enemy: Any = None, **kw: Any) -> None:
        if enemy is not None and enemy.elite:
            if add_rockets(world, 2):
                trigger(world, self.id)


class MicroMissiles(Module):
    """Jede vom Spieler gestartete Rakete bekommt zwei kleinere Begleiter (je halber Schaden)."""

    def attach(self, world: "World") -> None:
        world.hooks.on("rocket", self._rocket, self.id)

    def _rocket(self, world: "World", rocket: Any = None, **kw: Any) -> None:
        if rocket is None or rocket.source != "player":
            return  # Raketen aus Modulen (cluster, micro) teilen sich nicht
        for side in (-1, 1):
            r = Rocket(rocket.x + side * 6, rocket.y, damage=rocket.damage * 0.5, splash=rocket.splash * 0.7,
                       source="micro")
            r.vx = side * 2.5
            r.vy = -2.5
            world.add_player_bullet(r, scale=False)  # Werte stammen schon von der skalierten Rakete
        trigger(world, self.id)


class ClusterBomb(Module):
    COUNT = 6

    def attach(self, world: "World") -> None:
        world.hooks.on("bomb", self._bomb, self.id)

    def _bomb(self, world: "World", **kw: Any) -> None:
        p = world.player
        for i in range(self.COUNT):
            a = math.tau * i / self.COUNT
            r = Rocket(p.x + math.cos(a) * 10, p.y + math.sin(a) * 10, damage=3.0, homing=0.3, source="cluster")
            r.vx = math.cos(a) * 3
            r.vy = math.sin(a) * 3
            world.add_player_bullet(r)
        trigger(world, self.id)


define("ammo_printer", "AMMO PRINTER", "+1 ROCKET EVERY 8 SECONDS", "common", "rocket", AmmoPrinter)
define("payload_plus", "PAYLOAD PLUS", "ROCKET DAMAGE +50%, RADIUS +30%", "common", "rocket", PayloadPlus)
define("kill_reload", "KILL RELOAD", "ELITE KILL: +2 ROCKETS", "rare", "rocket", KillReload)
define("micro_missiles", "MICRO MISSILES", "ROCKETS SPLIT INTO 3", "rare", "rocket", MicroMissiles)
define("cluster_bomb", "CLUSTER BOMB", "BOMB RELEASES 6 SEEKER ROCKETS", "epic", "rocket", ClusterBomb)
