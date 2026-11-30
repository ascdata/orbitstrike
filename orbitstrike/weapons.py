"""Spielerwaffen. Schnittstelle: Weapon.update(world, player, firing) und Weapon.upgrade()."""
from __future__ import annotations

from typing import TYPE_CHECKING

from . import config as C
from .entities import Bullet

if TYPE_CHECKING:  # pragma: no cover
    from .entities import Player
    from .world import World


class Weapon:
    name = "WEAPON"
    max_level = 1

    def __init__(self) -> None:
        self.level = 1
        self.heat = 0.0
        self.max_heat = C.MAX_HEAT
        self.overheated = False
        self.cooldown = 0

    def upgrade(self) -> bool:
        """Stufe erhöhen. Gibt False zurück, wenn schon maximal."""
        if self.level >= self.max_level:
            return False
        self.level += 1
        return True

    def update(self, world: "World", player: "Player", firing: bool) -> None:
        if self.cooldown:
            self.cooldown -= 1
        if firing and not self.overheated and self.cooldown == 0:
            self.fire(world, player)
            self.heat += C.HEAT_PER_SHOT
            if self.heat >= self.max_heat:
                self.heat = self.max_heat
                self.overheated = True
                world.emit("overheat")
        if self.heat > 0:
            self.heat = max(0.0, self.heat - C.HEAT_COOLDOWN)
        if self.overheated and self.heat <= 0:
            self.overheated = False

    def fire(self, world: "World", player: "Player") -> None:
        raise NotImplementedError


class Blaster(Weapon):
    """Standardwaffe aus Version 1, mit Stufen für mehr Projektile."""

    name = "BLASTER"
    max_level = 5

    def fire(self, world: "World", player: "Player") -> None:
        x, y = player.x, player.y - 8
        spreads = {1: [0], 2: [-4, 4], 3: [-6, 0, 6], 4: [-8, -3, 3, 8], 5: [-10, -5, 0, 5, 10]}[self.level]
        for off in spreads:
            vx = off * 0.08 if self.level >= 3 else 0.0
            world.add_player_bullet(Bullet(x + off, y, vx, -7.0, damage=1.0))
        self.cooldown = 1
        world.emit("shoot")
