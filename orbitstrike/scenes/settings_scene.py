"""Einstellungen, erreichbar aus dem Titel und aus dem Pausenmenü."""
from __future__ import annotations

from typing import TYPE_CHECKING, Optional

import pyxel

from .. import config as C
from .. import gfx
from ..input import InputState
from .base import Menu, Scene, _StarScene, big_text_center

if TYPE_CHECKING:  # pragma: no cover
    from ..app import App


class SettingsScene(_StarScene):
    def __init__(self, app: "App", back_to: Optional[Scene] = None) -> None:
        super().__init__(app)
        self.back_to = back_to
        s = app.settings

        def onoff(flag: bool) -> str:
            return "ON" if flag else "OFF"

        self.keys = ["music", "sfx", "screenshake", "difficulty", "fullscreen", "damage_numbers", "back"]
        self.menu = Menu([
            lambda: f"MUSIC        {onoff(s.music):>6}",
            lambda: f"SOUND FX     {onoff(s.sfx):>6}",
            lambda: f"SCREENSHAKE  {onoff(s.screenshake):>6}",
            lambda: f"DIFFICULTY   {s.difficulty.upper():>6}",
            lambda: f"FULLSCREEN   {onoff(s.fullscreen):>6}",
            lambda: f"DAMAGE NUMBERS {onoff(s.damage_numbers):>4}",
            "BACK",
        ], 120, spacing=20, width=220)

    @property
    def in_game(self) -> bool:
        # Jede Spielszene mit eigener World zählt, also auch eine spätere Run-Spielszene
        return getattr(self.back_to, "world", None) is not None

    @property
    def footer(self) -> str:
        """Zweite Hinweiszeile. Runs lesen die Schwierigkeit nie, dort zählt die Bedrohungsstufe."""
        if not self.in_game:
            return "EASY: MORE HP   HARD: LESS HP, TOUGHER ENEMIES"
        if getattr(self.back_to, "controller", None) is not None:
            return "RUNS USE THREAT LEVELS, NOT DIFFICULTY"
        return "DIFFICULTY APPLIES TO THE NEXT RUN"

    def _leave(self) -> None:
        from .title import TitleScene

        target = self.back_to if self.back_to is not None else TitleScene(self.app)
        self.app.change(target)

    def change(self, key: str, step: int = 1) -> None:
        s = self.app.settings
        if key == "difficulty":
            s.cycle_difficulty(step)
        elif key in ("music", "sfx", "screenshake", "fullscreen", "damage_numbers"):
            setattr(s, key, not getattr(s, key))
        else:
            return
        self.app.save_settings()
        self.app.apply_settings()
        if self.in_game:
            # Wackeln sofort übernehmen, Schwierigkeit erst in der nächsten Partie
            self.back_to.world.screenshake = s.screenshake  # type: ignore[union-attr]
            juice = getattr(self.back_to, "juice", None)
            if juice is not None:
                juice.damage_numbers = s.damage_numbers

    def update(self, inp: InputState) -> None:
        super().update(inp)
        if self.frame < 4:
            return
        if inp.back or inp.pause:
            self._leave()
            return
        action = self.menu.update(inp)
        if action is None:
            return
        kind, i = action
        key = self.keys[i]
        if key == "back":
            if kind == "select":
                self._leave()
            return
        self.change(key, -1 if kind == "left" else 1)

    def draw(self) -> None:  # pragma: no cover
        if self.in_game:
            pyxel.cls(C.BLACK)
            self.back_to.world.draw()  # type: ignore[union-attr]
            pyxel.dither(0.75)
            pyxel.rect(0, 0, C.WIDTH, C.HEIGHT, C.BLACK)
            pyxel.dither(1.0)
        else:
            self.draw_back()
        big_text_center(60, "SETTINGS", C.YELLOW, 4)
        self.menu.draw()
        hint = "LEFT/RIGHT OR ENTER TO CHANGE   ESC TO GO BACK"
        gfx.text_center(260, hint, C.GRAY)
        gfx.text_center(274, self.footer, C.LIGHT_BLUE)
