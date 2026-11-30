"""Power-ups. Schnittstelle: maybe_drop(world, enemy) wird beim Tod jedes Gegners aufgerufen."""
from __future__ import annotations

from typing import TYPE_CHECKING

import pyxel

from . import config as C
from .entities import Entity

if TYPE_CHECKING:  # pragma: no cover
    from .entities import Enemy, Player
    from .world import World


class PowerUp(Entity):
    radius = 6.0
    kind = "heal"
    color = C.RED
    label = "+"

    def __init__(self, x: float, y: float) -> None:
        super().__init__(x, y)

    def update(self, world: "World") -> None:
        super().update(world)
        self.y += 0.8
        if self.y > C.HEIGHT + 10:
            self.alive = False

    def apply(self, world: "World", player: "Player") -> None:
        player.hp = min(player.max_hp, player.hp + 3)

    def draw(self) -> None:  # pragma: no cover
        pyxel.circb(self.x, self.y, 6, self.color)
        pyxel.text(self.x - 1, self.y - 2, self.label, C.WHITE)


def maybe_drop(world: "World", enemy: "Enemy") -> None:
    if world.rng.random() < enemy.drop_chance:
        world.add_pickup(PowerUp(enemy.x, enemy.y))
