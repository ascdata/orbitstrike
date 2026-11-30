"""Zeichen-Helfer, die von mehreren Modulen genutzt werden."""
from __future__ import annotations

import pyxel

from . import config as C


def draw_ship(x: float, y: float, color: int, down: bool = False, tilt: float = 0.0, flame: int = 0) -> None:
    """16x16-Schiff mit linker oberer Ecke (x, y). down=True zeigt nach unten."""
    w = 4 - abs(tilt) * 1.5  # Flügel werden bei Seitwärtsflug schmaler
    if down:
        pyxel.tri(x + 8, y + 16, x + 4, y + 4, x + 12, y + 4, color)
        pyxel.tri(x + 8 - w * 2, y + 4, x + 4, y + 4, x + 4, y, color)
        pyxel.tri(x + 8 + w * 2, y + 4, x + 12, y + 4, x + 12, y, color)
        pyxel.rect(x + 6, y + 6, 4, 4, C.LIME)
        if flame:
            pyxel.tri(x + 5, y, x + 11, y, x + 8, y - 4, C.ORANGE)
    else:
        pyxel.tri(x + 8, y, x + 4, y + 12, x + 12, y + 12, color)
        pyxel.tri(x + 8 - w * 2, y + 12, x + 4, y + 12, x + 4, y + 16, color)
        pyxel.tri(x + 8 + w * 2, y + 12, x + 12, y + 12, x + 12, y + 16, color)
        pyxel.rect(x + 6, y + 6, 4, 4, C.LIME)
        flame_len = 4 + flame * 2
        pyxel.tri(x + 5, y + 14, x + 11, y + 14, x + 8, y + 14 + flame_len, C.ORANGE)
        pyxel.tri(x + 6, y + 14, x + 10, y + 14, x + 8, y + 12 + flame_len, C.YELLOW)


def text_center(y: float, text: str, color: int, x: float | None = None) -> None:
    cx = C.WIDTH / 2 if x is None else x
    pyxel.text(cx - len(text) * 2, y, text, color)


def text_shadow(x: float, y: float, text: str, color: int, shadow: int = C.NAVY) -> None:
    pyxel.text(x + 1, y + 1, text, shadow)
    pyxel.text(x, y, text, color)


def bar(x: float, y: float, w: float, h: float, ratio: float, color: int, back: int = C.NAVY, border: int = C.WHITE) -> None:
    ratio = max(0.0, min(1.0, ratio))
    pyxel.rect(x, y, w, h, back)
    if ratio > 0:
        pyxel.rect(x, y, max(1, int(w * ratio)), h, color)
    pyxel.rectb(x - 1, y - 1, w + 2, h + 2, border)
