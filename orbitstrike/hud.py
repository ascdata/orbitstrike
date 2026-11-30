"""Anzeige während des Spiels."""
from __future__ import annotations

import pyxel

from . import config as C
from . import gfx


def draw_hud(world) -> None:  # pragma: no cover - Grafik
    p = world.player
    gfx.text_shadow(8, 8, f"SCORE {world.score:07d}", C.WHITE)
    if world.multiplier > 1:
        gfx.text_shadow(8, 16, f"x{world.multiplier} COMBO {world.combo}", C.YELLOW)
    gfx.text_shadow(C.WIDTH - 60, 8, world.director.stage_name, C.LIGHT_BLUE)

    y = C.HEIGHT - 30
    pyxel.text(8, y - 8, "HP", C.WHITE)
    gfx.bar(24, y - 8, 90, 5, p.hp / p.max_hp, C.RED if p.hp < 4 else C.LIME)
    w = p.weapon
    pyxel.text(8, y, "HT", C.WHITE)
    heat_col = C.RED if w.overheated and (world.frame // 4) % 2 else C.ORANGE
    gfx.bar(24, y, 90, 5, w.heat / w.max_heat, heat_col)
    pyxel.text(8, y + 10, f"{w.name} LV{w.level}", C.LIGHT_BLUE)
    pyxel.text(120, y - 8, f"ROCKETS {p.rockets}", C.CYAN)
    pyxel.text(120, y, f"BOMBS   {p.bombs}", C.PINK)
    if p.shield:
        pyxel.text(120, y + 10, f"SHIELD  {p.shield}", C.CYAN)

    boss = world.boss
    if boss is not None:
        gfx.text_center(8, boss.title, C.RED)
        gfx.bar(C.WIDTH / 2 - 100, 18, 200, 5, boss.hp / boss.max_hp, C.RED)
