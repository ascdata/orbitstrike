"""Dock-Knoten: genau eine Wahl aus Reparieren, Waffenstufe +1 oder Modul ausbauen."""
from __future__ import annotations

from typing import List, Optional

from .rewards import weapon_max_level
from .state import RunState

DOCK_CHOICES = ("repair", "upgrade_weapon", "remove_module")


def dock_options(state: RunState) -> List[str]:
    """Verfügbare Wahlen: Reparieren immer, Upgrade unter Max-Stufe, Ausbau nur mit Modulen."""
    options = ["repair"]
    if state.weapon_level < weapon_max_level(state.weapon_kind):
        options.append("upgrade_weapon")
    if state.modules:
        options.append("remove_module")
    return options


def apply_dock(state: RunState, choice: str, module_id: Optional[str] = None, repair_ratio: float = 0.5) -> None:
    """Wahl anwenden. repair_ratio: Anteil der Max-HP (Bedrohung 3+ senkt auf 0.3)."""
    if choice not in dock_options(state):
        raise ValueError(f"Dock-Wahl {choice!r} nicht verfügbar")
    if choice == "repair":
        state.hp = min(state.max_hp, state.hp + state.max_hp * repair_ratio)
    elif choice == "upgrade_weapon":
        state.weapon_level += 1
    else:
        if module_id not in state.modules:
            raise ValueError(f"Modul {module_id!r} nicht verbaut")
        state.modules.remove(module_id)
