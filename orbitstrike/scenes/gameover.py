"""Game Over mit Namenseingabe für neue Highscores."""
from __future__ import annotations

from typing import TYPE_CHECKING, List, Optional, Tuple

import pyxel

from .. import audio
from .. import config as C
from .. import gfx
from .. import highscores as hs
from ..input import InputState
from ..world import World
from .base import _StarScene, big_text, big_text_center, format_time
from .highscore import draw_table

if TYPE_CHECKING:  # pragma: no cover
    from ..app import App


class GameOverScene(_StarScene):
    def __init__(self, app: "App", world: World) -> None:
        super().__init__(app)
        self.world = world
        self.stage = int(getattr(world.director, "stage", 1))
        self.rank = app.highscores.rank_for(world.score)
        self.entry: Optional[hs.NameEntry] = hs.NameEntry(getattr(app, "last_name", "AAA")) \
            if self.rank is not None else None
        self.highlight: Optional[int] = None
        self.phase = "entry" if self.entry is not None else "result"

    def enter(self) -> None:
        audio.play_music("gameover")

    @property
    def stats(self) -> List[Tuple[str, str]]:
        w = self.world
        return [
            ("SCORE", f"{w.score:07d}"),
            ("KILLS", str(w.kills)),
            ("MAX COMBO", str(w.max_combo)),
            ("STAGE", str(self.stage)),
            ("TIME", format_time(w.frame)),
        ]

    def update(self, inp: InputState) -> None:
        super().update(inp)
        if self.frame <= 30:
            return
        if self.phase == "entry":
            assert self.entry is not None
            self.entry.update(inp)
            if self.entry.done:
                name = self.entry.name
                self.app.last_name = name
                self.highlight = self.app.highscores.insert(hs.Entry(name, self.world.score, self.stage))
                self.app.save_highscores()
                self.phase = "result"
                self.frame = 20  # kurze Sperre, damit der Bestätigungsklick nicht gleich weiterspringt
            return
        from .play import PlayScene
        from .title import TitleScene

        if inp.back:
            self.app.change(TitleScene(self.app))
        elif inp.confirm:
            self.app.change(PlayScene(self.app))

    def draw(self) -> None:  # pragma: no cover
        self.draw_back()
        big_text_center(24, "GAME OVER", C.RED, 5, shadow=C.PURPLE)
        stats = self.stats
        if self.phase == "entry":
            y = 80
            for label, value in stats:
                pyxel.text(C.WIDTH / 2 - 70, y, label, C.GRAY)
                pyxel.text(C.WIDTH / 2 + 70 - len(value) * 4, y, value, C.WHITE)
                y += 12
            col = (C.YELLOW, C.ORANGE, C.WHITE)[(self.frame // 4) % 3]
            assert self.rank is not None and self.entry is not None
            big_text_center(160, f"NEW HIGH SCORE  RANK {self.rank + 1}", col, 2)
            gfx.text_center(184, "ENTER YOUR NAME", C.LIGHT_BLUE)
            scale = 6
            left = C.WIDTH / 2 - (hs.NAME_LEN * 32) / 2
            for i, ch in enumerate(self.entry.chars):
                x = left + i * 32
                active = i == self.entry.cursor
                big_text(x + 4, 200, ch if ch != " " else "_", C.WHITE if active else C.GRAY, scale)
                if active and (self.frame // 8) % 2:
                    pyxel.rect(x + 2, 240, 24, 3, C.YELLOW)
                    pyxel.tri(x + 14, 194, x + 10, 198, x + 18, 198, C.YELLOW)
                    pyxel.tri(x + 14, 252, x + 10, 248, x + 18, 248, C.YELLOW)
            gfx.text_center(270, "UP/DOWN: LETTER   LEFT/RIGHT: MOVE   OR JUST TYPE", C.GRAY)
            gfx.text_center(282, "ENTER / CLICK / PAD A TO CONFIRM", C.GRAY)
            return
        # Ergebnis mit Highscore-Liste
        line = "   ".join(f"{label} {value}" for label, value in stats)
        gfx.text_center(66, line, C.WHITE)
        draw_table(self.app.highscores, 90, self.highlight, self.frame)
        if self.frame > 30 and (self.frame // 15) % 2 == 0:
            gfx.text_center(330, "ENTER: RETRY   ESC: TITLE", C.WHITE)

