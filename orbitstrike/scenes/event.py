"""Ereignis-Knoten: Titel, Text tippt sich auf, Wahl treffen, Ergebnis lesen, weiter.

Wahlen werden nur über events.resolve_choice aufgelöst; nicht verfügbare Wahlen
(choice.available(state) ist False) sind grau und lassen sich weder anklicken noch bestätigen.
Bestätigen während des Tippens zeigt nur den ganzen Text. Nach CONTINUE ruft die Szene genau
einmal controller.event_done(outcome); ein Gefecht oder Draft aus dem Ergebnis startet der
Controller.
"""
from __future__ import annotations

import random
from typing import TYPE_CHECKING, Any, List, Optional, Tuple

import pyxel

from .. import config as C
from .. import gfx
from ..input import InputState
from ..run import events as E
from ..run.rng import rng_for
from .base import big_text_center
from .draft import Rect, RewardScene, wrap_text

if TYPE_CHECKING:  # pragma: no cover
    from ..app import App

CHARS_PER_FRAME = 2
TEXT_Y = 64
TEXT_STEP = 10
TEXT_CHARS = 100
CHOICE_W, CHOICE_H, CHOICE_STEP = 400, 18, 24
CONTINUE_W, CONTINUE_Y = 160, 286


class EventScene(RewardScene):
    def __init__(self, app: "App", controller: Any, event: E.EventDef,
                 rng: Optional[random.Random] = None) -> None:
        super().__init__(app, controller)
        self.event = event
        self._rng = rng
        self.outcome: Optional[E.EventOutcome] = None
        self.chosen: Optional[int] = None
        self.body = self._wrap(event.lines)
        self.result: List[str] = []
        self.shown = 0          # bereits sichtbare Zeichen der aktuell tippenden Zeilen

    def _wrap(self, lines: List[str]) -> List[str]:
        out: List[str] = []
        for line in lines:
            out.extend(wrap_text(line, TEXT_CHARS) or [""])
        return out

    def rng(self) -> random.Random:
        """Fester Zufall je Knoten und Ereignis (gleiches Ergebnis beim erneuten Spielen).

        Quelle ist der Controller (übergebener RNG oder controller.event_rng); der eigene
        Schlüssel ist nur der Rückfall ohne Controller-Methode.
        """
        if self._rng is None:
            source = getattr(self.controller, "event_rng", None)
            if source is not None:
                self._rng = source(self.event)
            else:
                s = self.state
                self._rng = rng_for(s.seed, "event", s.sector, s.position, self.event.id)
        return self._rng

    # ------------------------------------------------------------------ Abfragen

    def _typed_lines(self) -> List[str]:
        return self.result if self.outcome is not None else self.body

    def _total(self) -> int:
        return sum(len(line) for line in self._typed_lines())

    def typing(self) -> bool:
        return self.shown < self._total()

    def choice_available(self, i: int) -> bool:
        return bool(self.event.choices[i].available(self.state))

    def choices_y(self) -> float:
        return TEXT_Y + len(self.body) * TEXT_STEP + 18

    def choice_rect(self, i: int) -> Rect:
        return ((C.WIDTH - CHOICE_W) / 2, self.choices_y() + i * CHOICE_STEP, CHOICE_W, CHOICE_H)

    def continue_rect(self) -> Rect:
        return ((C.WIDTH - CONTINUE_W) / 2, CONTINUE_Y, CONTINUE_W, CHOICE_H)

    def layout(self) -> None:
        items: List[Tuple[Any, Rect]] = []
        if not self.typing():
            if self.outcome is None:
                items = [(i, self.choice_rect(i)) for i in range(len(self.event.choices))]
            else:
                items = [("continue", self.continue_rect())]
        self.hot.set(items)

    # ------------------------------------------------------------------ Eingabe

    def update(self, inp: InputState) -> None:
        if self.typing():
            self.shown += CHARS_PER_FRAME
            if self.ready() and (inp.confirm or inp.click):
                self.shown = self._total()      # Tippen überspringen, nichts auswählen
                super().update(InputState())
                return
        super().update(inp)

    def handle(self, key: Any, inp: InputState) -> None:
        if key is None:
            return
        if key == "continue":
            self.finish("event_done", self.outcome)
            return
        i = int(key)
        choice = self.event.choices[i]
        if not choice.available(self.state):
            return
        self.chosen = i
        self.outcome = E.resolve_choice(self.state, choice, self.rng())
        self.result = self._wrap(self.outcome.lines)
        self.shown = 0
        self.layout()

    # ------------------------------------------------------------------ Zeichnen

    def draw(self) -> None:  # pragma: no cover (Grafik)
        self.draw_back()
        self.draw_status("UNKNOWN SIGNAL")
        big_text_center(28, self.event.title, C.CYAN)
        typed = self.outcome is None
        self._draw_lines(self.body, TEXT_Y, C.WHITE, self.shown if typed else None)
        if self.outcome is None:
            if not self.typing():
                for i, choice in enumerate(self.event.choices):
                    self._draw_choice(i, choice)
            self.draw_hint("UP/DOWN OR MOUSE TO PICK   ENTER OR CLICK TO CHOOSE")
            return
        # gewählte Wahl stehen lassen, darunter das Ergebnis
        if self.chosen is not None:
            self._draw_choice(self.chosen, self.event.choices[self.chosen], chosen=True)
        y = self.choice_rect(self.chosen or 0)[1] + CHOICE_STEP + 10
        self._draw_lines(self.result, max(y, 0), C.YELLOW, self.shown)
        if not self.typing():
            self.draw_button("continue", "CONTINUE", color=C.LIME)
            self.draw_hint("ENTER OR CLICK TO CONTINUE")

    def _draw_lines(self, lines: List[str], y: float, col: int, shown: Optional[int]) -> None:  # pragma: no cover
        left = shown
        for line in lines:
            text = line
            if left is not None:
                if left <= 0:
                    break
                text = line[:left]
                left -= len(line)
            gfx.text_center(y, text, col)
            y += TEXT_STEP

    def _draw_choice(self, i: int, choice: E.Choice, chosen: bool = False) -> None:  # pragma: no cover
        x, y, w, h = self.choice_rect(i)
        ok = choice.available(self.state) or chosen
        sel = chosen or (self.hot.current() == i and not self.done)
        pyxel.rect(x, y, w, h, C.NAVY if sel else C.BLACK)
        pyxel.rectb(x, y, w, h, (C.YELLOW if ok else C.GRAY) if sel else C.DARK_BLUE)
        col = C.WHITE if ok else C.GRAY
        if sel and ok and not chosen and (self.frame // 6) % 2:
            col = C.YELLOW
        pyxel.text(x + 8, y + 7, f"{i + 1}. {choice.label}", col)
        cost_col = C.ORANGE if ok else C.GRAY
        if choice.cost == "FREE":
            cost_col = C.LIME if ok else C.GRAY
        pyxel.text(x + w - 8 - len(choice.cost) * 4, y + 7, choice.cost, cost_col)
