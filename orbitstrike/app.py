"""Einstiegspunkt: Pyxel initialisieren und Szenen verwalten."""
from __future__ import annotations

import pyxel

from . import audio
from . import config as C
from .input import PyxelInput
from .scenes import Scene, TitleScene


class App:
    def __init__(self) -> None:
        pyxel.init(C.WIDTH, C.HEIGHT, title=C.TITLE, fps=C.FPS, quit_key=pyxel.KEY_NONE)
        pyxel.mouse(False)
        audio.setup()
        self.input = PyxelInput()
        self.scene: Scene = TitleScene(self)
        self._next: Scene | None = None
        self.scene.enter()

    def run(self) -> None:  # pragma: no cover
        pyxel.run(self.update, self.draw)

    def change(self, scene: Scene) -> None:
        self._next = scene

    def quit(self) -> None:  # pragma: no cover
        pyxel.quit()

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
