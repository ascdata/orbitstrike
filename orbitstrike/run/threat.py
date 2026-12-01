"""Bedrohungsstufen 0 bis 8. Jede Stufe enthält alle niedrigeren (kumulativ).

1 Gegner +15 % HP; 2 mehr Elites; 3 Docks reparieren 30 % statt 50 %; 4 Shop +25 %;
5 Gegnerkugeln +15 % Tempo; 6 Start mit -2 Max-HP; 7 Elites haben immer 2 Affixe;
8 Bosse +1 Phase (Phasenschwellen verdichtet, HP +30 %).
"""
from __future__ import annotations

from typing import List

MAX_THREAT = 8

# Diese Datei ist die einzige Quelle für die Schwellen der Bedrohung. Wie stark "mehr Elites"
# und die Boss-Zusatzphase wirken, legt allein encounters.generate_encounter fest (Budget,
# Elite-Chance, HP x1.3 über bosses.create_boss_by_id). Nichts davon zusätzlich verdrahten.

_DESCRIPTIONS = (
    "ENEMIES +15% HP",
    "MORE ELITES",
    "DOCKS REPAIR 30% INSTEAD OF 50%",
    "SHOP PRICES +25%",
    "ENEMY BULLETS +15% SPEED",
    "START WITH -2 MAX HP",
    "ELITES ALWAYS HAVE 2 AFFIXES",
    "BOSSES +1 PHASE AND +30% HP",
)


def clamp(t: int) -> int:
    return max(0, min(MAX_THREAT, int(t)))


def enemy_hp_mult(t: int) -> float:
    return 1.15 if clamp(t) >= 1 else 1.0


def more_elites(t: int) -> bool:
    return clamp(t) >= 2


def dock_repair_ratio(t: int) -> float:
    return 0.3 if clamp(t) >= 3 else 0.5


def shop_mult(t: int) -> float:
    return 1.25 if clamp(t) >= 4 else 1.0


def enemy_bullet_speed(t: int) -> float:
    return 1.15 if clamp(t) >= 5 else 1.0


def start_hp_delta(t: int) -> int:
    return -2 if clamp(t) >= 6 else 0


def elites_two_affixes(t: int) -> bool:
    return clamp(t) >= 7


def boss_extra_phase(t: int) -> bool:
    return clamp(t) >= 8


def describe(t: int) -> List[str]:
    """Alle aktiven Modifikatoren der Stufe als Hangar-Texte."""
    t = clamp(t)
    if t == 0:
        return ["NO MODIFIERS"]
    return list(_DESCRIPTIONS[:t])
