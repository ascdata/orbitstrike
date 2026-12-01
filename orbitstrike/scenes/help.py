"""Hilfeseite mit Steuerung und Tipps."""
from __future__ import annotations

from typing import TYPE_CHECKING, Optional

import pyxel

from .. import config as C
from .. import gfx
from ..input import InputState
from .base import Scene, _StarScene, big_text_center

if TYPE_CHECKING:  # pragma: no cover
    from ..app import App


HELP_LINES = (
    ("MOVE", "MOUSE  /  WASD, ARROWS  /  D-PAD"),
    ("FIRE", "LEFT CLICK  /  SPACE  /  PAD A (HOLD)"),
    ("ROCKET", "RIGHT CLICK  /  E, SHIFT  /  PAD B"),
    ("BOMB", "MIDDLE CLICK  /  Q  /  PAD X"),
    ("PAUSE", "P, ESC  /  PAD START"),
)

HELP_TIPS = (
    "YOUR BLASTER OVERHEATS: RELEASE FIRE TO COOL IT DOWN.",
    "CHAIN KILLS TO BUILD A COMBO. EVERY 10 KILLS RAISE THE MULTIPLIER.",
    "ROCKETS HOME IN AND SPLASH. BOMBS CLEAR ALL ENEMY SHOTS.",
    "COLLECT POWER UPS FROM DESTROYED ENEMIES.",
)

# Zweite Seite: Grundlagen des Run-Modus
RUN_LINES = (
    ("MAP", "PICK A PATH THROUGH 3 SECTORS, BOSS AT THE END"),
    ("NODES", "COMBAT, ELITE, EVENT, SHOP, DOCK, TREASURE, ANOMALY"),
    ("DRAFT", "AFTER A FIGHT PICK 1 OF 3 REWARDS"),
    ("SYNERGY", "3 MODULES WITH THE SAME TAG UNLOCK A BONUS"),
    ("SCRAP", "SPEND IT IN SHOPS ON MODULES AND REPAIRS"),
    ("HP", "HP CARRY OVER BETWEEN FIGHTS, DOCKS REPAIR"),
)

RUN_TIPS = (
    "STARDUST FROM EVERY RUN UNLOCKS SHIPS AND MODULE PACKS.",
    "WIN A RUN TO UNLOCK THE NEXT THREAT LEVEL.",
    "ELITES ARE HARDER BUT DROP RARER MODULES.",
    "THE CODEX LISTS EVERYTHING YOU HAVE SEEN.",
)

PAGES = (
    ("HOW TO PLAY", HELP_LINES, HELP_TIPS),
    ("RUN BASICS", RUN_LINES, RUN_TIPS),
)


class HelpScene(_StarScene):
    def __init__(self, app: "App", back_to: Optional[Scene] = None) -> None:
        super().__init__(app)
        self.back_to = back_to
        self.page = 0

    def update(self, inp: InputState) -> None:
        super().update(inp)
        if inp.left or inp.right:
            step = 1 if inp.right else -1
            self.page = (self.page + step) % len(PAGES)
            return
        if self.frame > 6 and (inp.back or inp.confirm or inp.click or inp.pause):
            from .title import TitleScene

            self.app.change(self.back_to or TitleScene(self.app))

    def draw(self) -> None:  # pragma: no cover
        self.draw_back()
        title, lines, tips = PAGES[self.page]
        big_text_center(40, title, C.YELLOW, 4)
        y = 100
        for key, text in lines:
            pyxel.text(80, y, key, C.CYAN)
            pyxel.text(150, y, text, C.WHITE)
            y += 16
        y += 12
        for tip in tips:
            gfx.text_center(y, tip, C.GRAY)
            y += 14
        if (self.frame // 15) % 2 == 0:
            gfx.text_center(320, "PRESS ENTER OR CLICK TO GO BACK", C.LIGHT_BLUE)
        gfx.text_center(
            336, "LEFT / RIGHT: PAGE {}/{}".format(self.page + 1, len(PAGES)), C.GRAY
        )
