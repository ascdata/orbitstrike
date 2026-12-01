"""Spielbare Schiffe des Roguelike-Modus und der Start eines neuen Runs.

Die Logik hier ruft Pyxel nie auf. Nur draw_ship_preview zeichnet und importiert Pyxel erst
beim Aufruf, damit das Modul headless importierbar bleibt.
"""
from __future__ import annotations

import math
from dataclasses import dataclass, field
from types import MappingProxyType
from typing import Dict, Mapping, Optional, Tuple

from .. import config as C
from . import threat as T
from .state import RunState

BASE_CRIT_CHANCE = 0.05


@dataclass(frozen=True)
class ShipDef:
    id: str
    name: str
    hp: int
    weapon_kind: str
    start_modules: Tuple[str, ...]
    speed: float
    base_stats: Mapping[str, float] = field(hash=False)   # schreibgeschützt, für Änderungen dict() kopieren
    unlock_cost: int
    unlock_rule: Optional[str]   # z. B. "reach_sector_2"; solche Schiffe sind nicht kaufbar
    color: int


def _ship(id: str, name: str, hp: int, weapon: str, modules: Tuple[str, ...], speed: float,
          cost: int, rule: Optional[str], color: int,
          extra: Optional[Mapping[str, float]] = None) -> ShipDef:
    stats = MappingProxyType({"crit_chance": BASE_CRIT_CHANCE, "move_speed": speed, **(extra or {})})
    return ShipDef(id, name, hp, weapon, modules, speed, stats, cost, rule, color)


# EMBER: Spread trifft nur aus der Nähe, deshalb mehr Rumpf und Schaden (Balance 2026-12-01)
EMBER_HP = 11
EMBER_EXTRA: Mapping[str, float] = {"projectile_speed": 2.2, "damage": 1.2}

SHIPS: Tuple[ShipDef, ...] = (
    _ship("starblade", "STARBLADE", 10, "blaster", (), 1.0, 0, None, C.YELLOW),
    _ship("ember", "EMBER", EMBER_HP, "spread", ("thermal_core",), 1.1, 300, None, C.ORANGE,
          EMBER_EXTRA),
    _ship("warden", "WARDEN", 13, "laser", ("capacitor",), 0.85, 500, None, C.LIGHT_BLUE),
    _ship("hive", "HIVE", 8, "swarm", ("wingman",), 1.0, 0, "reach_sector_2", C.LIME),
)
SHIP_IDS: Tuple[str, ...] = tuple(s.id for s in SHIPS)
_BY_ID: Dict[str, ShipDef] = {s.id: s for s in SHIPS}

UNLOCK_RULE_TEXT = {"reach_sector_2": "REACH SECTOR 2"}


def get_ship(ship_id: str) -> ShipDef:
    return _BY_ID[ship_id]   # KeyError bei unbekannter ID


def new_run(seed: int, ship_id: str, threat: int, daily: bool = False) -> RunState:
    """Frischer Run: HP des Schiffs plus Bedrohungsabzug, Startmodule und Startwaffe."""
    ship = get_ship(ship_id)
    threat = T.clamp(threat)
    max_hp = float(max(1, ship.hp + T.start_hp_delta(threat)))
    return RunState(seed=int(seed), ship_id=ship.id, threat=threat, daily=daily, hp=max_hp, max_hp=max_hp,
                    weapon_kind=ship.weapon_kind, modules=list(ship.start_modules))


# ---------------------------------------------------------------------- Grafik


def draw_ship_preview(ship: ShipDef, x: float, y: float, frame: int, color: Optional[int] = None) -> None:  # pragma: no cover
    """Große Vorschau (etwa 32x32) mit Mittelpunkt (x, y); je Schiff eigene Silhouette.

    color überschreibt die Schiffsfarbe, z. B. grau für gesperrte Schiffe.
    """
    import pyxel

    col = ship.color if color is None else color
    locked = color is not None
    bob = 0 if locked else math.sin(frame / 12) * 2
    y += bob
    flame = 0 if locked else (frame // 3) % 2
    if not locked:
        pyxel.tri(x - 4, y + 12, x + 4, y + 12, x, y + 18 + flame * 3, C.ORANGE)
        pyxel.tri(x - 2, y + 12, x + 2, y + 12, x, y + 15 + flame * 2, C.YELLOW)
    if ship.id == "ember":
        # schlanker Pfeil mit nach hinten gezogenen Flammenflügeln
        pyxel.tri(x, y - 16, x - 5, y + 12, x + 5, y + 12, col)
        pyxel.tri(x - 3, y - 2, x - 16, y + 14, x - 3, y + 10, col)
        pyxel.tri(x + 3, y - 2, x + 16, y + 14, x + 3, y + 10, col)
        pyxel.line(x - 14, y + 13, x - 4, y + 3, C.RED if not locked else C.GRAY)
        pyxel.line(x + 14, y + 13, x + 4, y + 3, C.RED if not locked else C.GRAY)
        pyxel.rect(x - 1, y - 4, 3, 5, C.YELLOW if not locked else C.WHITE)
    elif ship.id == "warden":
        # breiter, gepanzerter Rumpf mit Schildbogen
        pyxel.rect(x - 10, y - 8, 21, 20, col)
        pyxel.tri(x - 10, y - 8, x + 10, y - 8, x, y - 16, col)
        pyxel.rect(x - 15, y - 2, 5, 14, col)
        pyxel.rect(x + 11, y - 2, 5, 14, col)
        pyxel.rectb(x - 10, y - 8, 21, 20, C.DARK_BLUE)
        pyxel.rect(x - 3, y - 4, 7, 5, C.WHITE if not locked else C.GRAY)
        if not locked and (frame // 10) % 2:
            for i in range(9):
                a = math.pi * (1.15 + i * 0.0875)
                pyxel.pset(x + math.cos(a) * 20, y + math.sin(a) * 20, C.CYAN)
    elif ship.id == "hive":
        # runder Kern mit kreisenden Drohnen
        pyxel.circ(x, y, 9, col)
        pyxel.circb(x, y, 9, C.GREEN)
        pyxel.circ(x, y - 1, 3, C.WHITE if not locked else C.GRAY)
        pyxel.tri(x - 6, y + 6, x - 12, y + 14, x - 2, y + 9, col)
        pyxel.tri(x + 6, y + 6, x + 12, y + 14, x + 2, y + 9, col)
        for i in range(3):
            a = frame / 15 + i * math.tau / 3 if not locked else i * math.tau / 3
            dx, dy = x + math.cos(a) * 16, y + math.sin(a) * 16
            pyxel.rect(dx - 2, dy - 2, 4, 4, col)
            pyxel.pset(dx, dy, C.WHITE if not locked else C.GRAY)
    else:
        # STARBLADE: klassischer Jäger wie im Arcade-Modus, doppelt so groß
        pyxel.tri(x, y - 16, x - 8, y + 8, x + 8, y + 8, col)
        pyxel.tri(x - 8, y + 8, x - 16, y + 16, x - 8, y, col)
        pyxel.tri(x + 8, y + 8, x + 16, y + 16, x + 8, y, col)
        pyxel.rect(x - 3, y - 3, 7, 7, C.LIME if not locked else C.GRAY)
