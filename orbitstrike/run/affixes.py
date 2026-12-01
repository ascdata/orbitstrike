"""Elite-Affixe. Ein Elite ist ein normaler Gegner mit 3x HP, Umrandung und 1 bis 2 Affixen.

Werte wie Panzerung und Tempo setzt make_elite direkt am Gegner, alles Laufende hängt an
World-Hooks mit der Quelle f"affix_{id(enemy)}". Stirbt der Gegner oder verlässt er das Bild,
meldet er diese Hooks wieder ab. Logik ruft Pyxel nie auf, nur draw_elite_overlay zeichnet.
"""
from __future__ import annotations

import copy
import math
from typing import TYPE_CHECKING, Dict, Tuple

from .. import config as C
from ..entities import Bullet, Planet

if TYPE_CHECKING:  # pragma: no cover
    from ..entities import Enemy
    from ..world import World

AFFIXES = ("armored", "swift", "splitting", "warding", "vengeful", "regenerating")
AFFIX_TITLES = {name: name.upper() for name in AFFIXES}
AFFIX_COLORS = {
    "armored": C.WHITE,
    "swift": C.YELLOW,
    "splitting": C.LIME,
    "warding": C.CYAN,
    "vengeful": C.RED,
    "regenerating": C.PINK,
}

ELITE_HP_MULT = 3.0
ARMOR_MULT = 0.6             # ARMORED: 40 % weniger Schaden, Krits voll (World.damage_enemy)
SWIFT_TEMPO = 1.6            # SWIFT: +60 % Tempo und damit Feuerrate
SPLIT_COUNT = 2
SPLIT_HP = 0.3               # SPLITTING: Kopien mit 30 % der Elite-HP
SPLIT_CLEARANCE = 6          # Mindestabstand der Kopien zum Spieler über die Radien hinaus
WARD_RADIUS = 60             # WARDING: Nachbarn in diesem Radius bekommen ein Schild
WARD_RECHARGE = 180          # Frames, bis ein Nachbar nach verbrauchtem Schild ein neues bekommt
VENGEFUL_BULLETS = 10
VENGEFUL_SPEED = 1.8
REGEN_PER_SECOND = 0.02      # REGENERATING: 2 % der Max-HP pro Sekunde


def hook_source(enemy: "Enemy") -> str:
    return f"affix_{id(enemy)}"


def make_elite(enemy: "Enemy", affixes: Tuple[str, ...], world: "World") -> None:
    """Gegner zum Elite machen. Erst nach world.add_enemy aufrufen (HP-Faktor der Bedrohung zuerst)."""
    affixes = tuple(affixes)
    for name in affixes:
        if name not in AFFIXES:
            raise ValueError(f"unbekanntes Affix {name!r}")
    enemy.elite = True
    enemy.affixes = affixes
    enemy.max_hp = enemy.max_hp * ELITE_HP_MULT
    enemy.hp = enemy.max_hp
    if "armored" in affixes:
        enemy.damage_mult = enemy.damage_mult * ARMOR_MULT
    if "swift" in affixes:
        enemy.tempo = enemy.tempo * SWIFT_TEMPO

    source = hook_source(enemy)
    # Nachbar-ID -> (Nachbar, Frame der letzten Schildvergabe). Der Nachbar steht mit drin,
    # damit tote Einträge erkannt werden und eine wiederverwendete id() nicht in der Abklingzeit hängt.
    warded: Dict[int, Tuple["Enemy", int]] = {}

    def on_tick(w: "World", **kw) -> None:
        if not enemy.alive:
            # aus dem Bild geflogen oder anders entfernt, ohne Abschuss
            w.hooks.off_source(source)
            warded.clear()
            return
        if "warding" in affixes:
            for key in [k for k, (o, _) in warded.items() if not o.alive]:
                del warded[key]
            r2 = WARD_RADIUS * WARD_RADIUS
            for other in w.enemies:
                if other is enemy or not other.alive or other.is_boss or other.ward > 0:
                    continue
                if isinstance(other, Planet):
                    continue  # Planeten sind Hintergrund, kein Schild
                if (other.x - enemy.x) ** 2 + (other.y - enemy.y) ** 2 > r2:
                    continue
                entry = warded.get(other.id)
                if entry is None or entry[0] is not other or w.frame - entry[1] >= WARD_RECHARGE:
                    other.ward = 1
                    warded[other.id] = (other, w.frame)
        if "regenerating" in affixes and enemy.hp < enemy.max_hp:
            enemy.hp = min(enemy.max_hp, enemy.hp + enemy.max_hp * REGEN_PER_SECOND / 60.0)

    def on_killed(w: "World", enemy: "Enemy" = None, **kw) -> None:  # type: ignore[assignment]
        if enemy is not target:
            return
        w.hooks.off_source(source)
        warded.clear()
        if "vengeful" in affixes:
            _vengeful_ring(w, target)
        if "splitting" in affixes:
            _split(w, target)

    target = enemy
    world.hooks.on("tick", on_tick, source=source)
    if "vengeful" in affixes or "splitting" in affixes:
        world.hooks.on("enemy_killed", on_killed, source=source)


def _vengeful_ring(world: "World", enemy: "Enemy") -> None:
    for i in range(VENGEFUL_BULLETS):
        a = i * math.tau / VENGEFUL_BULLETS
        world.add_enemy_bullet(Bullet(enemy.x, enemy.y, math.cos(a) * VENGEFUL_SPEED, math.sin(a) * VENGEFUL_SPEED,
                                      1.0, 2.5, C.RED, kind="enemy"))


def _split(world: "World", enemy: "Enemy") -> None:
    """Zwei normale Kopien mit 30 % der Elite-HP, ohne Affixe und ohne eigene Hooks."""
    hp = enemy.max_hp * SPLIT_HP
    for side in (-1, 1):
        twin = copy.copy(enemy)
        twin.id = id(twin)
        twin.status = {}
        twin.alive = True
        twin.elite = False
        twin.affixes = ()
        twin.damage_mult = 1.0
        twin.tempo = 1.0
        twin.tempo_acc = 0.0
        twin.ward = 0
        twin.flash = 0
        twin.burn_tick = 0
        twin.x = enemy.x + side * (enemy.radius + 2)
        _away_from_player(world, twin)
        world.add_enemy(twin)
        # add_enemy hat den Bedrohungsfaktor erneut angewendet, der steckt aber schon in max_hp
        twin.max_hp = hp
        twin.hp = hp


def _away_from_player(world: "World", twin: "Enemy") -> None:
    """Kopie aus dem Spieler herausschieben. Nach einem Rammen lägen die Kopien sonst im Spieler
    und stürben in derselben Kontaktprüfung sofort mit."""
    p = world.player
    dx, dy = twin.x - p.x, twin.y - p.y
    dist = math.hypot(dx, dy)
    need = p.radius + twin.radius + SPLIT_CLEARANCE
    if dist >= need:
        return
    if dist < 1e-6:
        dx, dy, dist = 0.0, -1.0, 1.0   # genau auf dem Spieler: nach oben ausweichen
    twin.x = p.x + dx / dist * need
    twin.y = p.y + dy / dist * need


def draw_elite_overlay(enemy: "Enemy") -> None:  # pragma: no cover
    """Umrandung je Affix, blinkend, damit Elites sofort auffallen."""
    import pyxel

    if not enemy.elite or not enemy.alive:
        return
    r = enemy.radius + 4
    pulse = (enemy.age // 6) % 2
    for i, name in enumerate(enemy.affixes):
        col = AFFIX_COLORS.get(name, C.WHITE)
        pyxel.circb(enemy.x, enemy.y, r + i * 2 + pulse, col)
    # kleine Markierung über dem Gegner
    y = enemy.y - r - 6
    pyxel.tri(enemy.x - 3, y, enemy.x + 3, y, enemy.x, y + 3, C.YELLOW)
