"""Highscore-Tabelle."""
from __future__ import annotations

from typing import TYPE_CHECKING, Optional

import pyxel

from .. import config as C
from .. import gfx
from .. import highscores as hs
from ..input import InputState
from .base import Scene, _StarScene, big_text_center

if TYPE_CHECKING:  # pragma: no cover
    from ..app import App


def draw_table(table: hs.HighscoreTable, y: float, highlight: Optional[int], frame: int) -> None:  # pragma: no cover
    x0 = C.WIDTH / 2 - 120
    pyxel.text(x0, y, "RANK", C.GRAY)
    pyxel.text(x0 + 40, y, "NAME", C.GRAY)
    pyxel.text(x0 + 86, y, "SCORE", C.GRAY)
    pyxel.text(x0 + 140, y, "STAGE", C.GRAY)
    pyxel.text(x0 + 186, y, "DATE", C.GRAY)
    pyxel.line(x0, y + 8, x0 + 240, y + 8, C.DARK_BLUE)
    rank_cols = (C.YELLOW, C.WHITE, C.ORANGE)
    for i in range(hs.MAX_ENTRIES):
        ry = y + 14 + i * 13
        if i < len(table.entries):
            e = table.entries[i]
            col = rank_cols[i] if i < 3 else C.LIGHT_BLUE
            if i == highlight:
                pyxel.rect(x0 - 4, ry - 3, 248, 11, C.NAVY if (frame // 6) % 2 else C.PURPLE)
                col = C.WHITE
            pyxel.text(x0, ry, f"{i + 1:>2}.", col)
            pyxel.text(x0 + 40, ry, e.name, col)
            pyxel.text(x0 + 86, ry, f"{e.score:07d}", col)
            pyxel.text(x0 + 150, ry, str(e.stage), col)
            pyxel.text(x0 + 186, ry, e.date[:10], col)
        else:
            pyxel.text(x0, ry, f"{i + 1:>2}.", C.NAVY)
            pyxel.text(x0 + 40, ry, "---", C.NAVY)
            pyxel.text(x0 + 86, ry, "-------", C.NAVY)


class HighscoreScene(_StarScene):
    def __init__(self, app: "App", highlight: Optional[int] = None, back_to: Optional[Scene] = None) -> None:
        super().__init__(app)
        self.highlight = highlight
        self.back_to = back_to

    def update(self, inp: InputState) -> None:
        super().update(inp)
        if self.frame > 6 and (inp.back or inp.confirm or inp.click or inp.pause):
            from .title import TitleScene

            self.app.change(self.back_to or TitleScene(self.app))

    def draw(self) -> None:  # pragma: no cover
        self.draw_back()
        big_text_center(30, "HIGH SCORES", C.YELLOW, 4)
        draw_table(self.app.highscores, 90, self.highlight, self.frame)
        if not self.app.highscores.entries:
            gfx.text_center(160, "NO SCORES YET. GO MAKE HISTORY!", C.WHITE)
        if (self.frame // 15) % 2 == 0:
            gfx.text_center(320, "PRESS ENTER OR CLICK TO GO BACK", C.LIGHT_BLUE)
