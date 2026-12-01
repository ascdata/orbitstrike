"""Rückfrage mit YES und NO, z. B. bevor ein neuer Run den gespeicherten überschreibt.

YES ruft on_yes() auf (das selbst die nächste Szene wählt), NO und ESC kehren zu back_to zurück.
update() ruft Pyxel nie auf.
"""
from __future__ import annotations

from typing import TYPE_CHECKING, Callable

from .. import config as C
from .. import gfx
from ..input import InputState
from .base import Menu, Scene, _StarScene, big_text_center

if TYPE_CHECKING:  # pragma: no cover
    from ..app import App

INPUT_DELAY = 6     # Frames ohne Eingabe, damit der auslösende Tastendruck nicht gleich antwortet


OVERWRITE_QUESTION = "OVERWRITE CURRENT RUN?"


def has_active_run() -> bool:
    """True, wenn ein gespeicherter Run läuft, den ein neuer Run überschreiben würde."""
    from ..run.state import load_run

    state = load_run()
    return state is not None and state.status == "active"


def start_or_confirm(app: "App", back_to: Scene, start: Callable[[], None]) -> None:
    """start() sofort aufrufen oder, wenn ein aktiver Run gespeichert ist, erst nachfragen."""
    if not has_active_run():
        start()
        return
    app.change(ConfirmScene(app, OVERWRITE_QUESTION, start, back_to,
                            detail="THE SAVED RUN WILL BE LOST"))


class ConfirmScene(_StarScene):
    ITEMS = ("YES", "NO")

    def __init__(self, app: "App", question: str, on_yes: Callable[[], None], back_to: Scene,
                 detail: str = "") -> None:
        super().__init__(app)
        self.question = question
        self.detail = detail
        self.on_yes = on_yes
        self.back_to = back_to
        self.menu = Menu(self.ITEMS, 190, spacing=18, width=120)
        self.menu.index = 1         # NO vorausgewählt: Überschreiben nur mit Absicht
        self.done = False

    def update(self, inp: InputState) -> None:
        super().update(inp)
        if self.done or self.frame <= INPUT_DELAY:
            return
        if inp.back or inp.pause:
            self._answer(False)
            return
        action = self.menu.update(inp)
        if action is not None and action[0] == "select":
            self._answer(self.ITEMS[action[1]] == "YES")

    def _answer(self, yes: bool) -> None:
        self.done = True
        if yes:
            self.on_yes()
        else:
            self.app.change(self.back_to)

    def draw(self) -> None:  # pragma: no cover (Grafik)
        self.draw_back()
        big_text_center(130, self.question, C.YELLOW, 2)
        if self.detail:
            gfx.text_center(160, self.detail, C.GRAY)
        self.menu.draw()
        gfx.text_center(342, "UP/DOWN SELECT   ENTER CONFIRM   ESC NO", C.GRAY)
