"""Bedrohungsstufen 0 bis 8. Jede Stufe enthält alle niedrigeren (kumulativ).

1 Gegner +15 % HP; 2 mehr Elites; 3 Docks reparieren 30 % statt 50 %; 4 Shop +25 %;
5 Gegnerkugeln +15 % Tempo; 6 Start mit -2 Max-HP; 7 Elites haben immer 2 Affixe;
8 Bosse +1 Phase (Phasenschwellen verdichtet, HP +30 %).
"""
from __future__ import annotations

from typing import List

MAX_THREAT = 8

# Zusätzliche Elite-Chance je Gefechtsknoten ab Stufe 2. Die Spec sagt nur "mehr Elites",
# der Wert ist eine eigene Festlegung und kann beim Balancing (Task 11) angepasst werden.
EXTRA_ELITE_CHANCE = 0.15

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


def extra_elite_chance(t: int) -> float:
    return EXTRA_ELITE_CHANCE if clamp(t) >= 2 else 0.0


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


def boss_hp_mult(t: int) -> float:
    """HP-Faktor der Bosse, gehört zur zusätzlichen Phase auf Stufe 8."""
    return 1.3 if boss_extra_phase(t) else 1.0


def describe(t: int) -> List[str]:
    """Alle aktiven Modifikatoren der Stufe als Hangar-Texte."""
    t = clamp(t)
    if t == 0:
        return ["NO MODIFIERS"]
    return list(_DESCRIPTIONS[:t])
