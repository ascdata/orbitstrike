"""Saft-Schicht über dem Spielfeld: Schadenszahlen, Krit-Blitz, Synergie-Banner, Elite-Markierung.

Schnittstelle (für PlayScene und RunPlayScene gleich):
    layer = JuiceLayer()          optional damage_numbers=False (Einstellung DAMAGE NUMBERS)
    layer.update(world)           jeden Spielframe nach world.update, liest nur world.events
    layer.draw()                  nach world.draw, vor dem HUD

update() ruft Pyxel nie auf und verändert die World nicht. Ausgewertete Ereignisse:
crit (x, y, amount), damage (x, y, amount, crit), synergy (tag), elite_spawn (name, affixes, x, y),
encounter_clear (Gefecht vorbei, Synergie-Banner dürfen im nächsten Gefecht wieder kommen), graze (x, y).
Schadenszahlen für normale Treffer gibt es nur, wenn die World das Ereignis damage sendet
(world.flags["damage_events"]); Krits erzeugen auch ohne dieses Flag eine Zahl.
"""
from __future__ import annotations

from dataclasses import dataclass
from typing import Any, Dict, List, Optional, Set, Tuple

import pyxel

from . import config as C
from . import gfx
from .hud import Banner, big_text, draw_banner

NUMBER_FRAMES = 30        # Lebensdauer einer Schadenszahl
NUMBER_RISE = 1.2         # Anfangstempo nach oben in Pixel je Frame, bremst bis 0 ab
MAX_NUMBERS = 40          # mehr Zahlen gleichzeitig werden unlesbar, die ältesten fallen weg
FLASH_FRAMES = 5          # Krit-Blitz
SPARK_FRAMES = 8          # Streifschuss-Funke
MARKER_FRAMES = 60        # Elite-Spawn-Markierung
BANNER_FRAMES = 90        # Synergie-Banner
MAX_BANNERS = 4

NUMBER_COLOR = C.WHITE
CRIT_COLOR = C.YELLOW

# Untertitel der Synergie-Banner, Wirkungen laut run/synergies.py
SYNERGY_TEXT: Dict[str, str] = {
    "heat": "OVERHEAT LOCK ONLY 1 SECOND",
    "kinetic": "+1 PIERCE",
    "rocket": "+1 ROCKET EVERY 25 KILLS",
    "drone": "+1 WINGMAN",
    "shield": "SHIELD RECHARGES EVERY 15 SECONDS",
    "volt": "LIGHTNING HITS 2 MORE TARGETS",
    "cryo": "EVERY 3RD SLOW FREEZES",
    "scrap": "SHOP PRICES -20 %",
}


@dataclass
class Popup:
    """Aufsteigende Schadenszahl."""

    x: float
    y: float
    text: str
    color: int
    crit: bool
    age: int = 0


@dataclass
class Mark:
    """Kurzlebige Markierung an einer festen Stelle (Blitz, Funke, Elite)."""

    x: float
    y: float
    text: str = ""
    age: int = 0


def _num(data: Dict[str, Any], key: str) -> Optional[float]:
    value = data.get(key)
    if isinstance(value, bool) or not isinstance(value, (int, float)):
        return None
    return float(value)


def _number_text(amount: float) -> str:
    return str(max(1, int(amount + 0.5)))


class JuiceLayer:
    def __init__(self, damage_numbers: bool = True) -> None:
        self.damage_numbers = bool(damage_numbers)
        self.numbers: List[Popup] = []
        self.flashes: List[Mark] = []
        self.sparks: List[Mark] = []
        self.markers: List[Mark] = []
        self.banners: List[Banner] = []
        self.frame = 0
        self._seen_synergies: Set[str] = set()
        self._world: Any = None

    # ------------------------------------------------------------------ Logik

    @property
    def banner(self) -> Optional[Banner]:
        return self.banners[0] if self.banners else None

    def new_combat(self) -> None:
        """Neues Gefecht: Synergie-Banner dürfen wieder erscheinen."""
        self._seen_synergies.clear()

    def update(self, world: Any) -> None:
        if world is not self._world:
            # Je Gefecht gibt es eine neue World, also beginnt hier ein neues Gefecht
            self._world = world
            self.new_combat()
        if getattr(world, "hitstop", 0) <= 0:
            self._tick()  # Hit-Stop friert auch die Anzeige ein
        # Neues erst nach dem Weiterschalten, damit es im ersten Frame an seiner Stelle steht
        self._handle(getattr(world, "events", None) or [])

    def _handle(self, events: List[Any]) -> None:
        parsed: List[Tuple[str, Dict[str, Any]]] = []
        for ev in events:
            try:
                name, data = ev
            except (TypeError, ValueError):
                continue
            parsed.append((name, data if isinstance(data, dict) else {}))
        # Krit-Treffer, die schon als damage-Ereignis mit crit=True kommen, nicht doppelt zählen
        covered: List[Tuple[float, float, float]] = []
        for name, data in parsed:
            if name == "damage":
                x, y, amount = _num(data, "x"), _num(data, "y"), _num(data, "amount")
                if x is None or y is None or amount is None:
                    continue
                crit = bool(data.get("crit"))
                if crit:
                    covered.append((x, y, amount))
                if self.damage_numbers:
                    self._add_number(x, y, amount, crit)
        for name, data in parsed:
            if name == "crit":
                x, y, amount = _num(data, "x"), _num(data, "y"), _num(data, "amount")
                if x is None or y is None:
                    continue
                self.flashes.append(Mark(x, y))
                if amount is None:
                    continue
                key = (x, y, amount)
                if key in covered:
                    covered.remove(key)
                elif self.damage_numbers:
                    self._add_number(x, y, amount, True)
            elif name == "synergy":
                tag = str(data.get("tag") or "").lower()
                if tag and tag not in self._seen_synergies:
                    self._seen_synergies.add(tag)
                    self._push_banner(Banner("synergy", f"SYNERGY: {tag.upper()}", SYNERGY_TEXT.get(tag, ""),
                                             BANNER_FRAMES))
            elif name == "encounter_clear":
                self.new_combat()
            elif name == "elite_spawn":
                x, y = _num(data, "x"), _num(data, "y")
                if x is None or y is None:
                    continue
                affixes = data.get("affixes") or ()
                if isinstance(affixes, str):
                    affixes = (affixes,)
                text = " ".join(str(a).upper() for a in affixes)
                self.markers.append(Mark(x, y, text))
            elif name == "graze":
                x, y = _num(data, "x"), _num(data, "y")
                if x is not None and y is not None:
                    self.sparks.append(Mark(x, y))

    def _add_number(self, x: float, y: float, amount: float, crit: bool) -> None:
        color = CRIT_COLOR if crit else NUMBER_COLOR
        self.numbers.append(Popup(x, y, _number_text(amount), color, crit))
        if len(self.numbers) > MAX_NUMBERS:
            del self.numbers[:-MAX_NUMBERS]

    def _push_banner(self, banner: Banner) -> None:
        self.banners.append(banner)
        del self.banners[MAX_BANNERS:]

    def _tick(self) -> None:
        self.frame += 1
        for n in self.numbers:
            n.age += 1
            n.y -= NUMBER_RISE * max(0.0, 1 - n.age / NUMBER_FRAMES)
        self.numbers = [n for n in self.numbers if n.age < NUMBER_FRAMES]
        for group, life in ((self.flashes, FLASH_FRAMES), (self.sparks, SPARK_FRAMES),
                            (self.markers, MARKER_FRAMES)):
            for m in group:
                m.age += 1
            group[:] = [m for m in group if m.age < life]
        b = self.banner
        if b is not None:
            b.t += 1
            if b.done:
                self.banners.pop(0)

    # ------------------------------------------------------------------ Zeichnen

    def draw(self) -> None:  # pragma: no cover (Grafik)
        for s in self.sparks:
            r = 1 + s.age // 2
            col = C.CYAN if s.age < SPARK_FRAMES // 2 else C.LIGHT_BLUE
            pyxel.line(s.x - r, s.y, s.x + r, s.y, col)
            pyxel.line(s.x, s.y - r, s.x, s.y + r, col)
        for f in self.flashes:
            r = 3 + f.age * 3
            if f.age < 2:
                pyxel.circ(f.x, f.y, r, C.WHITE)
            else:
                pyxel.circb(f.x, f.y, r, C.YELLOW)
            for dx, dy in ((1, 0), (-1, 0), (0, 1), (0, -1)):
                pyxel.line(f.x + dx * r, f.y + dy * r, f.x + dx * (r + 4), f.y + dy * (r + 4), C.WHITE)
        for m in self.markers:
            if (m.age // 4) % 2 == 0 or m.age > MARKER_FRAMES // 2:
                r = 18 - min(8, m.age // 3)
                pyxel.circb(m.x, m.y, r, C.RED)
                pyxel.circb(m.x, m.y, r + 2, C.ORANGE)
            ty = max(2, m.y - 30)
            gfx.text_shadow(m.x - 10, ty, "ELITE", C.RED, C.BLACK)
            if m.text:
                gfx.text_shadow(m.x - len(m.text) * 2, ty + 8, m.text, C.ORANGE, C.BLACK)
        for n in self.numbers:
            fading = n.age > NUMBER_FRAMES * 2 // 3
            if n.crit:
                col = C.ORANGE if fading else n.color
                left = n.x - len(n.text) * 4
                big_text(left + 1, n.y - 5, n.text, C.BLACK, 2)
                big_text(left, n.y - 6, n.text, col, 2)
            else:
                col = C.GRAY if fading else n.color
                gfx.text_shadow(n.x - len(n.text) * 2, n.y - 3, n.text, col, C.BLACK)
        draw_banner(self.banner, self.frame)
