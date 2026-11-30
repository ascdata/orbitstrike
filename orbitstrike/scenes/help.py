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


class HelpScene(_StarScene):
    def __init__(self, app: "App", back_to: Optional[Scene] = None) -> None:
        super().__init__(app)
        self.back_to = back_to

    def update(self, inp: InputState) -> None:
        super().update(inp)
        if self.frame > 6 and (inp.back or inp.confirm or inp.click or inp.pause):
            from .title import TitleScene

            self.app.change(self.back_to or TitleScene(self.app))

    def draw(self) -> None:  # pragma: no cover
        self.draw_back()
        big_text_center(40, "HOW TO PLAY", C.YELLOW, 4)
        y = 100
        for key, text in HELP_LINES:
            pyxel.text(110, y, key, C.CYAN)
            pyxel.text(170, y, text, C.WHITE)
            y += 16
        y += 12
        for tip in HELP_TIPS:
            gfx.text_center(y, tip, C.GRAY)
            y += 14
        if (self.frame // 15) % 2 == 0:
            gfx.text_center(320, "PRESS ENTER OR CLICK TO GO BACK", C.LIGHT_BLUE)
