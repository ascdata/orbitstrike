"""Titelbildschirm mit Hauptmenü und Attract-Demo nach Inaktivität."""
from __future__ import annotations

import math
from typing import TYPE_CHECKING, Optional, Tuple

import pyxel

from .. import audio
from .. import config as C
from .. import gfx
from ..input import InputState
from .base import ATTRACT_DELAY, Menu, _StarScene, _version, any_input, draw_logo

if TYPE_CHECKING:  # pragma: no cover
    from ..app import App


def _codex_scene() -> Optional[type]:
    """CodexScene aus Task 12, solange sie fehlt None."""
    import importlib

    try:
        module = importlib.import_module("orbitstrike.scenes.codex")
    except ImportError:
        return None
    return getattr(module, "CodexScene", None)


class TitleScene(_StarScene):
    # CONTINUE RUN erscheint nur, wenn ein gespeicherter Run existiert
    ITEMS = ("NEW RUN", "CONTINUE RUN", "DAILY RUN", "ARCADE", "HIGHSCORES", "SETTINGS", "HOW TO PLAY", "QUIT")

    def __init__(self, app: "App") -> None:
        super().__init__(app)
        from ..run.state import load_run

        has_run = load_run() is not None
        self.items = [i for i in self.ITEMS if i != "CONTINUE RUN" or has_run]
        if _codex_scene() is not None:
            self.items.insert(self.items.index("HIGHSCORES"), "CODEX")
        self.menu = Menu(self.items, 172, spacing=13)
        self.idle = 0
        self._mouse: Tuple[Optional[float], Optional[float]] = (None, None)
        self._music = False

    def enter(self) -> None:
        if not self._music:
            self._music = True
            audio.play_music("title")

    def update(self, inp: InputState) -> None:
        super().update(inp)
        mouse = (inp.mouse_x, inp.mouse_y)
        if any_input(inp) or (mouse != self._mouse and self._mouse != (None, None)):
            self.idle = 0
        else:
            self.idle += 1
        self._mouse = mouse
        if self.idle > ATTRACT_DELAY:
            from .play import PlayScene

            self.app.change(PlayScene(self.app, demo=True))
            return
        if self.frame < 8:
            return
        if inp.back:
            self.menu.index = len(self.items) - 1
            return
        action = self.menu.update(inp)
        if action is None or action[0] != "select":
            return
        choice = self.items[action[1]]
        from .help import HelpScene
        from .highscore import HighscoreScene
        from .play import PlayScene
        from .settings_scene import SettingsScene

        if choice == "NEW RUN":
            from .hangar import HangarScene

            self.app.change(HangarScene(self.app, meta=getattr(self.app, "meta", None), back_to=self))
        elif choice == "CONTINUE RUN":
            continue_run = getattr(self.app, "continue_run", None)
            if continue_run is None or not continue_run():
                self.app.change(TitleScene(self.app))   # Run unbrauchbar: Menü ohne CONTINUE neu aufbauen
        elif choice == "DAILY RUN":
            self._start_daily()
        elif choice == "ARCADE":
            self.app.change(PlayScene(self.app))
        elif choice == "CODEX":
            codex = _codex_scene()
            if codex is not None:
                self.app.change(codex(self.app, back_to=self))
        elif choice == "HIGHSCORES":
            self.app.change(HighscoreScene(self.app, back_to=self))
        elif choice == "SETTINGS":
            self.app.change(SettingsScene(self.app, back_to=self))
        elif choice == "HOW TO PLAY":
            self.app.change(HelpScene(self.app, back_to=self))
        elif choice == "QUIT":
            self.app.quit()

    def _start_daily(self) -> None:
        import datetime

        from ..run.daily import new_daily_run

        from .confirm import start_or_confirm

        start_run = getattr(self.app, "start_run", None)
        if start_run is not None:
            start_or_confirm(self.app, self, lambda: start_run(new_daily_run(datetime.date.today())))

    def draw(self) -> None:  # pragma: no cover
        self.draw_back()
        draw_logo(self.frame)
        # Schiff fliegt unter dem Logo hin und her
        sx = C.WIDTH / 2 - 8 + math.sin(self.frame / 30) * 120
        gfx.draw_ship(sx, 150, C.YELLOW, tilt=math.cos(self.frame / 30), flame=(self.frame // 3) % 2)
        self.menu.draw()
        best = self.app.highscores.best
        if best:
            gfx.text_center(300, f"HIGH SCORE {best:07d}", C.YELLOW)
        if (self.frame // 20) % 3:
            gfx.text_center(314, "ARROWS / MOUSE / GAMEPAD   ENTER OR CLICK TO SELECT", C.GRAY)
        pyxel.text(4, C.HEIGHT - 10, "V" + _version(), C.DARK_BLUE)
