"""Bosse. Schnittstelle für den Director: BOSS_COUNT und create_boss(index)."""
from __future__ import annotations

import math
from typing import TYPE_CHECKING

import pyxel

from . import config as C
from . import gfx
from .entities import Boss, Bullet

if TYPE_CHECKING:  # pragma: no cover
    from .world import World


class GalaxyBoss(Boss):
    title = "GALAXY CORE"
    radius = 32.0
    max_hp = 50.0
    score_value = 50

    def update(self, world: "World") -> None:
        super().update(world)
        if self.entering:
            self.y += 1.5
            if self.y >= 70:
                self.entering = False
            return
        self.x = C.WIDTH / 2 + math.sin(self.age / 60) * 120
        if self.age % 40 == 0:
            for i in range(8):
                a = i * math.pi / 4 + self.age / 30
                world.add_enemy_bullet(Bullet(self.x, self.y, math.cos(a) * 2, math.sin(a) * 2, 1, 3, C.PINK, kind="enemy"))

    def draw(self) -> None:  # pragma: no cover
        col = C.WHITE if self.flash else C.PINK
        pyxel.circ(self.x, self.y, 32, col)
        pyxel.circb(self.x, self.y, 36, C.WHITE)
        pyxel.circb(self.x, self.y, 40 + (self.age // 6) % 3, C.WHITE)


class PirateBoss(Boss):
    title = "PIRATE CAPTAIN"
    radius = 14.0
    max_hp = 30.0
    score_value = 40

    def __init__(self) -> None:
        super().__init__()
        self.dir = 1

    def update(self, world: "World") -> None:
        super().update(world)
        if self.entering:
            self.y += 1.5
            if self.y >= 60:
                self.entering = False
            return
        self.x += 2 * self.dir
        if self.x < 30 or self.x > C.WIDTH - 30:
            self.dir *= -1
        if self.age % 30 == 0:
            dx, dy = world.player.x - self.x, world.player.y - self.y
            d = math.hypot(dx, dy) or 1
            world.add_enemy_bullet(Bullet(self.x, self.y + 10, dx / d * 4, dy / d * 4, 1, 3, C.RED, kind="enemy"))

    def draw(self) -> None:  # pragma: no cover
        gfx.draw_ship(self.x - 8, self.y - 8, C.WHITE if self.flash else C.RED, down=True, flame=(self.age // 2) % 2)


BOSSES = [GalaxyBoss, PirateBoss]
BOSS_COUNT = len(BOSSES)


def create_boss(index: int) -> Boss:
    """Boss Nummer index (0-basiert). Nach dem letzten geht es mit mehr HP von vorn los."""
    cls = BOSSES[index % BOSS_COUNT]
    boss = cls()
    loop = index // BOSS_COUNT
    if loop:
        boss.max_hp *= 1 + 0.6 * loop
        boss.hp = boss.max_hp
    return boss
