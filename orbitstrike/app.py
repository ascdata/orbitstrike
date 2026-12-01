"""Einstiegspunkt: Pyxel initialisieren, Einstellungen und Highscores laden, Szenen verwalten."""
from __future__ import annotations

from typing import TYPE_CHECKING, Optional

import pyxel

from . import audio
from . import config as C
from . import highscores as hs
from . import settings as st
from .input import PyxelInput
from .scenes import Scene, TitleScene

if TYPE_CHECKING:  # pragma: no cover
    from .run.state import RunState


class App:
    def __init__(self) -> None:
        pyxel.init(C.WIDTH, C.HEIGHT, title=C.TITLE, fps=C.FPS, quit_key=pyxel.KEY_NONE)
        pyxel.mouse(False)
        audio.setup()
        self.settings = st.load()
        self.highscores = hs.load()
        self.last_name = "AAA"
        # Einzige MetaProgress-Instanz; Hangar, Controller und Zusammenfassung nutzen genau diese
        from .run.meta import load_meta

        self.meta = load_meta()
        self.apply_settings()
        self.input = PyxelInput()
        self.scene: Scene = TitleScene(self)
        self._next: Optional[Scene] = None
        self.scene.enter()

    def run(self) -> None:  # pragma: no cover
        pyxel.run(self.update, self.draw)

    def change(self, scene: Scene) -> None:
        self._next = scene

    def quit(self) -> None:  # pragma: no cover
        pyxel.quit()

    # ------------------------------------------------------------------ Einstellungen und Highscores

    def apply_settings(self) -> None:
        """Einstellungen auf Pyxel und Audio übertragen (nur hier wird Pyxel direkt angesprochen)."""
        s = self.settings
        set_enabled = getattr(audio, "set_enabled", None)
        if set_enabled is not None:
            set_enabled(s.music, s.sfx)
        try:
            pyxel.fullscreen(s.fullscreen)
        except Exception:  # Vollbild ist z. B. im Browser nicht überall erlaubt
            pass

    def save_settings(self) -> None:
        st.save(self.settings)

    def save_highscores(self) -> None:
        hs.save(self.highscores)

    # ------------------------------------------------------------------ Run

    def start_run(self, state: "RunState") -> None:
        """Neuen Run beginnen (Hangar, Tagesrun): speichern und zur Sternenkarte."""
        from .run.controller import RunController

        RunController(self, state, self.meta).begin()

    def continue_run(self) -> bool:
        """Gespeicherten Run fortsetzen. False, wenn keiner da ist oder die Datei unbrauchbar ist."""
        from .run.controller import RunController

        return RunController.resume(self, self.meta) is not None

    # ------------------------------------------------------------------ Ablauf

    def update(self) -> None:
        self.scene.update(self.input.read())
        if self._next is not None:
            self.scene, self._next = self._next, None
            self.scene.enter()

    def draw(self) -> None:  # pragma: no cover
        self.scene.draw()
        # Fadenkreuz statt Systemcursor
        mx, my = pyxel.mouse_x, pyxel.mouse_y
        if self.input.use_mouse:
            pyxel.line(mx - 3, my, mx - 1, my, C.WHITE)
            pyxel.line(mx + 1, my, mx + 3, my, C.WHITE)
            pyxel.line(mx, my - 3, mx, my - 1, C.WHITE)
            pyxel.line(mx, my + 1, mx, my + 3, C.WHITE)


def main() -> None:  # pragma: no cover
    App().run()
