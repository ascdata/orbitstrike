"""Mutatoren für ANOMALY-Gefechte. Jeder verändert die World für die Dauer eines Gefechts.

apply_mutator setzt Werte und Hooks (Quelle "mutator"), draw_mutator_overlay zeichnet
Sichtbares (nur DARKNESS). Logik ruft Pyxel nie auf.
"""
from __future__ import annotations

import math
from typing import TYPE_CHECKING, Optional

from .. import config as C
from ..entities import Bullet

if TYPE_CHECKING:  # pragma: no cover
    from ..world import World

MUTATORS = ("darkness", "fast_forward", "glass", "bullet_rain", "magnetic")
MUTATOR_TITLES = {name: name.upper().replace("_", " ") for name in MUTATORS}
HOOK_SOURCE = "mutator"

DARKNESS_RADIUS = 90         # Sichtradius um den Spieler
FAST_FORWARD = 1.25          # alles 25 % schneller
GLASS_MULT = 2.0             # doppelter Schaden für beide Seiten
RAIN_INTERVAL = 40           # Frames zwischen zwei Regenkugeln
RAIN_SPEED = 1.6


def apply_mutator(world: "World", name: Optional[str]) -> None:
    """Mutator anwenden. Mehrfacher Aufruf mit demselben Namen wirkt nur einmal."""
    if name is None:
        return
    if name not in MUTATORS:
        raise ValueError(f"unbekannter Mutator {name!r}")
    applied = world.flags.setdefault("mutators", [])
    if name in applied:
        return
    applied.append(name)
    world.flags["mutator"] = name
    if name == "darkness":
        world.flags["darkness"] = DARKNESS_RADIUS
    elif name == "fast_forward":
        world.enemy_tempo *= FAST_FORWARD
        world.enemy_bullet_speed *= FAST_FORWARD
    elif name == "glass":
        world.enemy_damage_mult *= GLASS_MULT
        world.hooks.on("player_hit", _glass_player_hit, source=HOOK_SOURCE)
    elif name == "bullet_rain":
        world.hooks.on("tick", _bullet_rain, source=HOOK_SOURCE)
    elif name == "magnetic":
        world.flags["pickup_repel"] = True


def _glass_player_hit(damage: float, world: "World", **kw) -> float:
    return damage * GLASS_MULT


def _bullet_rain(world: "World", **kw) -> None:
    """Zusätzliche Kugeln von oben, leicht schräg. Nicht während der Bosswarnung und nach dem Gefecht."""
    if world.frame % RAIN_INTERVAL or getattr(world.director, "finished", False):
        return
    x = world.rng.uniform(16, C.WIDTH - 16)
    angle = math.pi / 2 + world.rng.uniform(-0.25, 0.25)
    world.add_enemy_bullet(Bullet(x, -6, math.cos(angle) * RAIN_SPEED, math.sin(angle) * RAIN_SPEED,
                                  1.0, 2.5, C.LIGHT_BLUE, kind="enemy"))


def draw_mutator_overlay(world: "World", name: Optional[str]) -> None:  # pragma: no cover
    """Sichtbare Wirkung eines Mutators. DARKNESS: geditherte Schwärze außerhalb des Sichtradius."""
    if name != "darkness":
        return
    import pyxel

    radius = int(world.flags.get("darkness", DARKNESS_RADIUS))
    px, py = int(world.player.x), int(world.player.y)
    r2 = radius * radius
    inner2 = (radius - 14) * (radius - 14)
    # Zeilenweise: außerhalb des Kreises volle Schwärze, am Rand ein Schachbrett-Dither
    for y in range(C.HEIGHT):
        dy = y - py
        if dy * dy >= r2:
            pyxel.line(0, y, C.WIDTH - 1, y, C.BLACK)
            continue
        half = int(math.sqrt(r2 - dy * dy))
        left, right = px - half, px + half
        if left > 0:
            pyxel.line(0, y, left - 1, y, C.BLACK)
        if right < C.WIDTH - 1:
            pyxel.line(right + 1, y, C.WIDTH - 1, y, C.BLACK)
        if dy * dy < inner2:
            inner = int(math.sqrt(inner2 - dy * dy))
        else:
            inner = 0
        for x in range(max(0, left), max(0, px - inner)):
            if (x + y) % 2 == 0:
                pyxel.pset(x, y, C.BLACK)
        for x in range(min(C.WIDTH, px + inner), min(C.WIDTH, right + 1)):
            if (x + y) % 2 == 0:
                pyxel.pset(x, y, C.BLACK)
