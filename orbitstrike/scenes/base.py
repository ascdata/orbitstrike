"""Gemeinsame Bausteine aller Szenen: Scene, Menü, Sternenhintergrund, Logo, kleine Helfer.

Schnittstelle: Scene.update(inp) / Scene.draw(). update() ruft Pyxel nie auf, damit die Szenen
headless mit einem schlanken App-Ersatz getestet werden können. Die App muss bereitstellen:
change(scene), quit(), settings, highscores, save_settings(), apply_settings().
"""
from __future__ import annotations

import math
import random
from typing import TYPE_CHECKING, Callable, Optional, Sequence, Tuple, Union

import pyxel

from .. import config as C
from .. import gfx
from ..background import Starfield
from ..hud import big_text, big_text_center
from ..input import InputState

if TYPE_CHECKING:  # pragma: no cover
    from ..app import App

__all__ = [
    "ATTRACT_DELAY", "DEMO_LENGTH", "Label", "Menu", "Scene", "_StarScene", "any_input", "big_text",
    "big_text_center", "draw_logo", "format_time",
]

ATTRACT_DELAY = 20 * C.FPS      # Inaktivität auf dem Titel bis zur Demo
DEMO_LENGTH = 40 * C.FPS        # maximale Länge der Demo


def any_input(inp: InputState) -> bool:
    """True, wenn in diesem Frame eine Taste, ein Klick oder eine Richtung kam."""
    return bool(inp.confirm or inp.back or inp.pause or inp.up or inp.down or inp.left or inp.right
                or inp.click or inp.fire or inp.rocket or inp.bomb or inp.text or inp.move_x or inp.move_y)


def format_time(frames: int) -> str:
    secs = max(0, int(frames)) // C.FPS
    return f"{secs // 60:02d}:{secs % 60:02d}"


# ---------------------------------------------------------------------- Menü


Label = Union[str, Callable[[], str]]


class Menu:
    """Vertikales Menü mit Tastatur, Gamepad und Maus (Hover wählt, Klick löst aus)."""

    def __init__(self, items: Sequence[Label], y: float, spacing: int = 16, width: int = 200,
                 x: Optional[float] = None) -> None:
        self.items = list(items)
        self.y = y
        self.spacing = spacing
        self.width = width
        self.cx = C.WIDTH / 2 if x is None else x
        self.index = 0
        self.hover: Optional[int] = None
        self.frame = 0
        self.flash = 0  # kurzes Aufleuchten nach Auswahl

    def label(self, i: int) -> str:
        item = self.items[i]
        return item() if callable(item) else item

    def rect(self, i: int) -> Tuple[float, float, float, float]:
        return (self.cx - self.width / 2, self.y + i * self.spacing - 4, self.width, self.spacing - 2)

    def hit(self, mx: Optional[float], my: Optional[float]) -> Optional[int]:
        if mx is None or my is None:
            return None
        for i in range(len(self.items)):
            x, y, w, h = self.rect(i)
            if x <= mx < x + w and y <= my < y + h:
                return i
        return None

    def update(self, inp: InputState) -> Optional[Tuple[str, int]]:
        """Liefert ("select" | "left" | "right", index) oder None."""
        self.frame += 1
        if self.flash:
            self.flash -= 1
        n = len(self.items)
        self.hover = self.hit(inp.mouse_x, inp.mouse_y)
        if self.hover is not None:
            self.index = self.hover
        if inp.up:
            self.index = (self.index - 1) % n
        if inp.down:
            self.index = (self.index + 1) % n
        if inp.click:
            # Klick nur auf einem Eintrag auslösen, Klicks ins Leere ignorieren
            if self.hover is not None:
                self.flash = 6
                return ("select", self.hover)
            return None
        if inp.confirm:
            self.flash = 6
            return ("select", self.index)
        if inp.left:
            return ("left", self.index)
        if inp.right:
            return ("right", self.index)
        return None

    def draw(self) -> None:  # pragma: no cover (Grafik)
        for i in range(len(self.items)):
            text = self.label(i)
            x, y, w, h = self.rect(i)
            ty = y + 4
            if i == self.index:
                pulse = (self.frame // 4) % 2
                pyxel.dither(0.5)
                pyxel.rect(x, y, w, h, C.DARK_BLUE)
                pyxel.dither(1.0)
                pyxel.rectb(x, y, w, h, C.WHITE if self.flash and pulse else C.LIGHT_BLUE)
                col = C.YELLOW
                off = 3 + (self.frame // 6) % 2
                tw = len(text) * 4
                pyxel.tri(self.cx - tw / 2 - 8 - off, ty, self.cx - tw / 2 - 8 - off, ty + 4,
                          self.cx - tw / 2 - 5 - off, ty + 2, col)
                pyxel.tri(self.cx + tw / 2 + 7 + off, ty, self.cx + tw / 2 + 7 + off, ty + 4,
                          self.cx + tw / 2 + 4 + off, ty + 2, col)
            else:
                col = C.GRAY if i != self.hover else C.WHITE
            gfx.text_center(ty, text, col, x=self.cx)


# ---------------------------------------------------------------------- Basis


class Scene:
    def __init__(self, app: "App") -> None:
        self.app = app
        self.frame = 0

    def enter(self) -> None:
        pass

    def update(self, inp: InputState) -> None:
        self.frame += 1

    def draw(self) -> None:  # pragma: no cover
        pass


class _StarScene(Scene):
    """Szene mit eigenem Sternenhintergrund."""

    def __init__(self, app: "App") -> None:
        super().__init__(app)
        self.stars = Starfield(random.Random())

    def update(self, inp: InputState) -> None:
        super().update(inp)
        self.stars.update()

    def draw_back(self) -> None:  # pragma: no cover
        pyxel.cls(C.BLACK)
        self.stars.draw()



# ---------------------------------------------------------------------- Logo


def draw_logo(frame: int, cy: float = 70) -> None:  # pragma: no cover (Grafik)
    """Animiertes Logo: wellende Großbuchstaben, Farbverlauf und ein Mond auf einer Umlaufbahn."""
    word1, word2 = "ORBIT", "STRIKE"
    scale1, scale2 = 8, 6
    cx = C.WIDTH / 2
    # Umlaufbahn hinter dem Schriftzug
    rx, ry = 150, 30
    a = frame / 40
    for i in range(48):
        t = i / 48 * math.tau
        if math.sin(t) < 0:
            pyxel.pset(cx + math.cos(t) * rx, cy + 22 + math.sin(t) * ry, C.DARK_BLUE)
    moon_back = math.sin(a) < 0
    mx, my = cx + math.cos(a) * rx, cy + 22 + math.sin(a) * ry
    if moon_back:
        pyxel.circ(mx, my, 4, C.PURPLE)

    colors1 = (C.YELLOW, C.ORANGE, C.RED, C.PINK, C.PEACH)
    left = cx - len(word1) * 2 * scale1
    for i, ch in enumerate(word1):
        y = cy - 22 + math.sin(frame / 8 + i * 0.7) * 3
        x = left + i * 4 * scale1
        big_text(x + 3, y + 3, ch, C.NAVY, scale1)
        big_text(x, y, ch, colors1[(i + frame // 10) % len(colors1)], scale1)
    left = cx - len(word2) * 2 * scale2
    for i, ch in enumerate(word2):
        y = cy + 30 + math.sin(frame / 8 + i * 0.7 + 2) * 2
        x = left + i * 4 * scale2
        big_text(x + 2, y + 2, ch, C.PURPLE, scale2)
        big_text(x, y, ch, C.CYAN if (frame // 20 + i) % 6 else C.WHITE, scale2)

    for i in range(48):
        t = i / 48 * math.tau
        if math.sin(t) >= 0:
            pyxel.pset(cx + math.cos(t) * rx, cy + 22 + math.sin(t) * ry, C.LIGHT_BLUE)
    if not moon_back:
        pyxel.circ(mx, my, 5, C.LIME)
        pyxel.circ(mx - 1, my - 1, 2, C.WHITE)
    # Funkeln über dem Logo
    sx = (frame * 7) % 300 + cx - 150
    if (frame // 3) % 8 == 0:
        pyxel.pset(sx, cy - 26, C.WHITE)
        pyxel.line(sx - 2, cy - 26, sx + 2, cy - 26, C.WHITE)
        pyxel.line(sx, cy - 28, sx, cy - 24, C.WHITE)


def _version() -> str:
    from .. import __version__

    return __version__
