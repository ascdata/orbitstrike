"""Werte-System: Grundwerte plus Modifikatoren aus Modulen, Synergien und Drafts.

Ergebnis eines Werts: (Grundwert + Summe aller add) * Produkt aller mul. Die Standardwerte
sind neutral, eine World mit StatBlock() verhält sich exakt wie der Arcade-Modus.
"""
from __future__ import annotations

from dataclasses import dataclass
from typing import Dict, List, Optional

STAT_DEFAULTS: Dict[str, float] = {
    "move_speed": 1.0,
    "damage": 1.0,
    "fire_rate": 1.0,
    "heat_gen": 1.0,
    "heat_cool": 1.0,
    "crit_chance": 0.0,
    "crit_mult": 2.0,
    "pierce": 0,
    "extra_projectiles": 0,
    "projectile_speed": 1.0,
    "rocket_damage": 1.0,
    "rocket_radius": 1.0,
    "pickup_radius": 1.0,
    "scrap_gain": 1.0,
    "damage_taken": 1.0,
    "contact_damage_taken": 1.0,
    "shield_max": 3,
}

OPS = ("add", "mul")


@dataclass
class Modifier:
    stat: str
    op: str          # "add" oder "mul"
    value: float
    source: str      # Herkunft, z. B. Modul-ID; remove_source entfernt alle einer Herkunft

    def __post_init__(self) -> None:
        if self.op not in OPS:
            raise ValueError(f"unbekannte Operation {self.op!r}")


class StatBlock:
    def __init__(self, base: Optional[Dict[str, float]] = None) -> None:
        self.base: Dict[str, float] = dict(STAT_DEFAULTS)
        if base:
            self.base.update(base)
        self.mods: List[Modifier] = []

    def add(self, mod: Modifier) -> None:
        if mod.stat not in self.base:
            raise KeyError(mod.stat)
        self.mods.append(mod)

    def remove_source(self, source: str) -> None:
        self.mods = [m for m in self.mods if m.source != source]

    def get(self, stat: str) -> float:
        value = self.base[stat]          # KeyError bei unbekanntem Wert
        mul = 1.0
        for m in self.mods:
            if m.stat != stat:
                continue
            if m.op == "add":
                value += m.value
            else:
                mul *= m.value
        return value * mul

    def sources(self) -> List[str]:
        """Alle Herkünfte mit mindestens einem Modifikator, in Reihenfolge des Hinzufügens."""
        seen: List[str] = []
        for m in self.mods:
            if m.source not in seen:
                seen.append(m.source)
        return seen


def combine_base(base: Optional[Dict[str, float]], bonus: Optional[Dict[str, float]] = None) -> Dict[str, float]:
    """Grundwerte für StatBlock aus absoluten Schiffswerten und additiven Draft-Boni.

    base überschreibt die Standardwerte (z. B. move_speed 1.1), bonus wird aufaddiert
    (z. B. damage 0.08 ergibt 1.08). Schlüssel, die kein Kampfwert sind (max_hp, rockets,
    bombs aus RunState.bonus_stats), werden hier ignoriert; die verrechnet der Run-Zustand.
    """
    result = dict(STAT_DEFAULTS)
    for key, value in (base or {}).items():
        if key in result:
            result[key] = value
    for key, value in (bonus or {}).items():
        if key in result:
            result[key] = result[key] + value
    return result
