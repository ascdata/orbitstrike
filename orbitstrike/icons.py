"""Modul-Icons als 12x12-Glyphen aus Pyxel-Primitiven.

Form je erstem Tag, Rahmenfarbe je Seltenheit (GRAY, CYAN, PINK, YELLOW), Buchstabe = erster
Buchstabe des Namens. icon_style ist reine Logik und headless testbar; nur die draw-Funktionen
zeichnen. Die Kartenszene ruft draw_item_icon(x, y, item, frame) per getattr auf, die
Signatur deshalb nicht ändern.
"""
from __future__ import annotations

from dataclasses import dataclass
from typing import TYPE_CHECKING, Any, Callable, Dict

import pyxel

from . import config as C

if TYPE_CHECKING:  # pragma: no cover
    from .run.items import ItemDef

SIZE = 12

RARITY_COLORS: Dict[str, int] = {"common": C.GRAY, "rare": C.CYAN, "epic": C.PINK, "legendary": C.YELLOW}

# Form und Farbe je Tag
TAG_SHAPES: Dict[str, str] = {
    "heat": "flame",
    "kinetic": "diamond",
    "rocket": "rocket",
    "drone": "orb",
    "shield": "shield",
    "volt": "bolt",
    "cryo": "crystal",
    "scrap": "gear",
}
TAG_COLORS: Dict[str, int] = {
    "heat": C.ORANGE,
    "kinetic": C.PEACH,
    "rocket": C.RED,
    "drone": C.LIME,
    "shield": C.CYAN,
    "volt": C.YELLOW,
    "cryo": C.LIGHT_BLUE,
    "scrap": C.BROWN,
}


@dataclass(frozen=True)
class IconStyle:
    shape: str
    color: int
    border: int
    letter: str


def icon_style(item: "ItemDef") -> IconStyle:
    tag = item.tags[0] if item.tags else ""
    letter = (item.name.strip()[:1] or "?").upper()
    return IconStyle(TAG_SHAPES.get(tag, "orb"), TAG_COLORS.get(tag, C.WHITE),
                     RARITY_COLORS.get(item.rarity, C.GRAY), letter)


# ---------------------------------------------------------------------- Zeichnen


def draw_item_icon(x: float, y: float, item: "ItemDef", frame: int = 0) -> None:  # pragma: no cover (Grafik)
    """Modul-Icon mit linker oberer Ecke (x, y), 12x12 Pixel."""
    style = icon_style(item)
    x, y = int(x), int(y)
    pyxel.rect(x, y, SIZE, SIZE, C.BLACK)
    _SHAPES.get(style.shape, _orb)(x, y, style.color)
    _letter(x, y, style.letter)
    border = style.border
    if item.rarity == "legendary" and (frame // 8) % 4 == 0:
        border = C.WHITE
    pyxel.rectb(x, y, SIZE, SIZE, border)
    if item.rarity in ("epic", "legendary"):
        # kleiner Glanzpunkt wandert um den Rahmen
        pos = (frame // 3) % 44
        side, off = divmod(pos, 11)
        px, py = ((x + off, y), (x + 11, y + off), (x + 11 - off, y + 11), (x, y + 11 - off))[side]
        pyxel.pset(px, py, C.WHITE)


def draw_offer_icon(x: float, y: float, offer: Any, frame: int = 0) -> None:  # pragma: no cover (Grafik)
    """Icon eines Draft- oder Shop-Angebots: Module über draw_item_icon, sonst Dienst-Symbol."""
    if offer.kind == "module" and offer.item_id:
        from .run.items import get_item
        try:
            draw_item_icon(x, y, get_item(offer.item_id), frame)
            return
        except KeyError:
            pass
    x, y = int(x), int(y)
    pyxel.rect(x, y, SIZE, SIZE, C.BLACK)
    fn = _SERVICES.get(offer.kind)
    if fn is not None:
        fn(x, y)
    else:
        _letter(x, y, (offer.label[:1] or "?").upper())
    pyxel.rectb(x, y, SIZE, SIZE, C.WHITE if offer.kind.startswith("weapon") else C.LIGHT_BLUE)


def _letter(x: int, y: int, ch: str) -> None:  # pragma: no cover
    pyxel.text(x + 5, y + 4, ch, C.NAVY)
    pyxel.text(x + 4, y + 3, ch, C.WHITE)


# Formen füllen grob die Mitte, der Buchstabe liegt mit Schatten darüber


def _flame(x: int, y: int, col: int) -> None:  # pragma: no cover
    pyxel.tri(x + 6, y + 1, x + 2, y + 9, x + 10, y + 9, col)
    pyxel.circ(x + 6, y + 8, 3, col)
    pyxel.pset(x + 3, y + 3, C.RED)
    pyxel.pset(x + 9, y + 4, C.RED)


def _diamond(x: int, y: int, col: int) -> None:  # pragma: no cover
    pyxel.tri(x + 6, y + 1, x + 1, y + 6, x + 11, y + 6, col)
    pyxel.tri(x + 6, y + 11, x + 1, y + 6, x + 11, y + 6, col)


def _rocket(x: int, y: int, col: int) -> None:  # pragma: no cover
    pyxel.rect(x + 3, y + 3, 6, 6, col)
    pyxel.tri(x + 3, y + 3, x + 8, y + 3, x + 6, y + 1, col)
    pyxel.tri(x + 2, y + 10, x + 3, y + 7, x + 3, y + 10, col)
    pyxel.tri(x + 9, y + 10, x + 8, y + 7, x + 8, y + 10, col)
    pyxel.pset(x + 6, y + 10, C.YELLOW)


def _orb(x: int, y: int, col: int) -> None:  # pragma: no cover
    pyxel.circ(x + 6, y + 6, 4, col)
    pyxel.pset(x + 1, y + 1, col)
    pyxel.pset(x + 10, y + 10, col)


def _shield(x: int, y: int, col: int) -> None:  # pragma: no cover
    pyxel.rect(x + 2, y + 2, 8, 5, col)
    pyxel.tri(x + 2, y + 7, x + 9, y + 7, x + 6, y + 10, col)


def _bolt(x: int, y: int, col: int) -> None:  # pragma: no cover
    pyxel.tri(x + 8, y + 1, x + 2, y + 7, x + 7, y + 6, col)
    pyxel.tri(x + 4, y + 10, x + 10, y + 5, x + 5, y + 6, col)
    pyxel.rect(x + 4, y + 4, 4, 4, col)


def _crystal(x: int, y: int, col: int) -> None:  # pragma: no cover
    pyxel.line(x + 6, y + 1, x + 6, y + 10, col)
    pyxel.line(x + 2, y + 3, x + 10, y + 9, col)
    pyxel.line(x + 2, y + 9, x + 10, y + 3, col)
    pyxel.circ(x + 6, y + 6, 3, col)


def _gear(x: int, y: int, col: int) -> None:  # pragma: no cover
    pyxel.circ(x + 6, y + 6, 4, col)
    for dx, dy in ((0, -5), (0, 5), (-5, 0), (5, 0)):
        pyxel.rect(x + 5 + dx, y + 5 + dy, 2, 2, col)


_SHAPES: Dict[str, Callable[[int, int, int], None]] = {
    "flame": _flame,
    "diamond": _diamond,
    "rocket": _rocket,
    "orb": _orb,
    "shield": _shield,
    "bolt": _bolt,
    "crystal": _crystal,
    "gear": _gear,
}


# ---------------------------------------------------------------------- Dienste und Werte


def _svc_level(x: int, y: int) -> None:  # pragma: no cover
    pyxel.tri(x + 6, y + 2, x + 2, y + 7, x + 10, y + 7, C.YELLOW)
    pyxel.rect(x + 4, y + 7, 4, 3, C.YELLOW)


def _svc_switch(x: int, y: int) -> None:  # pragma: no cover
    pyxel.tri(x + 1, y + 4, x + 5, y + 1, x + 5, y + 7, C.LIGHT_BLUE)
    pyxel.tri(x + 10, y + 7, x + 6, y + 4, x + 6, y + 10, C.ORANGE)


def _svc_stat(x: int, y: int) -> None:  # pragma: no cover
    pyxel.rect(x + 5, y + 2, 2, 8, C.LIME)
    pyxel.rect(x + 2, y + 5, 8, 2, C.LIME)


def _svc_repair(x: int, y: int) -> None:  # pragma: no cover
    pyxel.rect(x + 2, y + 2, 8, 8, C.WHITE)
    pyxel.rect(x + 5, y + 3, 2, 6, C.RED)
    pyxel.rect(x + 3, y + 5, 6, 2, C.RED)


def _svc_rockets(x: int, y: int) -> None:  # pragma: no cover
    pyxel.tri(x + 6, y + 1, x + 4, y + 4, x + 8, y + 4, C.CYAN)
    pyxel.rect(x + 4, y + 4, 5, 5, C.WHITE)
    pyxel.pset(x + 3, y + 9, C.CYAN)
    pyxel.pset(x + 8, y + 9, C.CYAN)
    pyxel.pset(x + 6, y + 10, C.ORANGE)


def _svc_bomb(x: int, y: int) -> None:  # pragma: no cover
    pyxel.circ(x + 5, y + 7, 3, C.PINK)
    pyxel.pset(x + 4, y + 6, C.WHITE)
    pyxel.line(x + 7, y + 3, x + 8, y + 2, C.BROWN)
    pyxel.pset(x + 9, y + 1, C.YELLOW)


_SERVICES: Dict[str, Callable[[int, int], None]] = {
    "weapon_level": _svc_level,
    "weapon_switch": _svc_switch,
    "stat": _svc_stat,
    "repair": _svc_repair,
    "rockets": _svc_rockets,
    "bomb": _svc_bomb,
}
