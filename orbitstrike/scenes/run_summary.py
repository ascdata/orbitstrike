"""Zusammenfassung nach dem Run: Sieg oder Niederlage, Statistik, Staub, Freischaltungen.

WEITER (Enter, Klick) führt in den Hangar, immer mit der gemeinsamen MetaProgress-Instanz app.meta.
"""
from __future__ import annotations

from typing import TYPE_CHECKING, List, Optional, Tuple

import pyxel

from .. import config as C
from .. import gfx
from ..input import InputState
from ..run.state import RunState
from .base import _StarScene, big_text_center, format_time

if TYPE_CHECKING:  # pragma: no cover
    from ..app import App

INPUT_DELAY = 30     # Frames, bevor eine Eingabe weiterführt (kein versehentliches Wegklicken)
MAX_MODULE_LINES = 4


def module_name(module_id: str) -> str:
    try:
        from ..run.items import get_item

        return get_item(module_id).name
    except (KeyError, ImportError):
        return module_id.upper().replace("_", " ")


def wrap(words: List[str], width: int) -> List[str]:
    """Wörter (z. B. Modulnamen) kommagetrennt auf Zeilen mit höchstens width Zeichen verteilen."""
    lines: List[str] = []
    line = ""
    for word in words:
        part = word if not line else line + ", " + word
        if len(part) > width and line:
            lines.append(line + ",")
            line = word
        else:
            line = part
    if line:
        lines.append(line)
    return lines


class RunSummaryScene(_StarScene):
    def __init__(self, app: "App", state: RunState, stardust: int, unlocks: Optional[List[str]] = None) -> None:
        super().__init__(app)
        self.state = state
        self.stardust = int(stardust)
        self.unlocks = list(unlocks or [])

    @property
    def won(self) -> bool:
        return self.state.status == "won"

    def stats(self) -> List[Tuple[str, str]]:
        s = self.state
        c = s.counters
        return [
            ("SECTOR", str(s.sector)),
            ("NODES", str(c.get("nodes", 0))),
            ("KILLS", str(c.get("kills", 0))),
            ("ELITES", str(c.get("elites", 0))),
            ("BOSSES", str(c.get("bosses", 0))),
            ("TIME", format_time(c.get("frames", 0))),
            ("SCRAP EARNED", str(c.get("scrap_earned", 0))),
        ]

    def update(self, inp: InputState) -> None:
        super().update(inp)
        if self.frame < INPUT_DELAY:
            return
        if inp.confirm or inp.click or inp.back or inp.pause:
            self.leave()

    def leave(self) -> None:
        from ..run import meta as M
        from .hangar import HangarScene

        meta = getattr(self.app, "meta", None)
        if meta is None:
            meta = M.load_meta()
        self.app.change(HangarScene(self.app, meta=meta))

    def draw(self) -> None:  # pragma: no cover
        self.draw_back()
        if self.won:
            big_text_center(24, "VICTORY", C.YELLOW if (self.frame // 8) % 2 else C.ORANGE, 4)
        else:
            big_text_center(24, "SHIP LOST", C.RED, 4)
        s = self.state
        sub = f"{s.ship_id.upper()}  THREAT {s.threat}" + ("  DAILY RUN" if s.daily else "")
        gfx.text_center(58, sub, C.GRAY)
        y = 76
        for label, value in self.stats():
            pyxel.text(150, y, label, C.LIGHT_BLUE)
            pyxel.text(330 - len(value) * 4, y, value, C.WHITE)
            y += 10
        y += 6
        gfx.text_center(y, f"MODULES ({len(s.modules)})", C.LIGHT_BLUE)
        y += 10
        names = [module_name(m) for m in s.modules] or ["NONE"]
        lines = wrap(names, 100)
        for line in lines[:MAX_MODULE_LINES]:
            gfx.text_center(y, line, C.WHITE)
            y += 9
        if len(lines) > MAX_MODULE_LINES:
            gfx.text_center(y, "...", C.GRAY)
            y += 9
        y += 8
        big_text_center(y, f"+{self.stardust} STARDUST", C.YELLOW, 2)
        y += 20
        if self.unlocks:
            gfx.text_center(y, "UNLOCKED", C.LIME)
            y += 10
            for text in self.unlocks[:4]:
                gfx.text_center(y, text, C.LIME)
                y += 9
        if self.frame >= INPUT_DELAY and (self.frame // 15) % 2:
            gfx.text_center(C.HEIGHT - 20, "ENTER OR CLICK TO CONTINUE", C.GRAY)
