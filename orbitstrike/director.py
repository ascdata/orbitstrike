"""Spielablauf: wann welche Gegner und Bosse erscheinen. Schnittstelle: Director.update(world)."""
from __future__ import annotations

from typing import TYPE_CHECKING

from . import config as C
from .bosses import create_boss
from .entities import Planet

if TYPE_CHECKING:  # pragma: no cover
    from .world import World


class Director:
    def __init__(self) -> None:
        self.stage = 1             # angezeigte Stufe (1-basiert)
        self.boss_index = 0
        self.timer = 0
        self.boss_active = False
        self.score_for_boss = 25   # Punkte bis zum nächsten Boss

    @property
    def stage_name(self) -> str:
        return f"STAGE {self.stage}"

    def update(self, world: "World") -> None:
        self.timer += 1
        boss = world.boss
        if self.boss_active:
            if boss is None:
                self.boss_active = False
                self.stage += 1
                self.boss_index += 1
                self.score_for_boss = world.score + 25 + 10 * self.stage
                world.emit("stage_clear", stage=self.stage)
            return
        interval = max(14, 50 - self.stage * 6)
        if self.timer % interval == 0:
            r = world.rng.choice([6, 8, 8, 10, 12])
            x = world.rng.uniform(r, C.WIDTH - r)
            col = world.rng.choice([C.ORANGE, C.YELLOW, C.LIME, C.CYAN, C.GRAY, C.PINK])
            world.add_enemy(Planet(x, -r, col, radius=r, speed=world.rng.uniform(0.8, 1.3 + 0.2 * self.stage)))
        if world.score >= self.score_for_boss:
            b = create_boss(self.boss_index)
            world.add_enemy(b)
            self.boss_active = True
            world.emit("boss_spawn", name=b.title)
