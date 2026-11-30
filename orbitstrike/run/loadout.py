"""Ausrüstung eines Gefechts: Grundwerte setzen, Module anbringen, Synergien aktivieren."""
from __future__ import annotations

from typing import TYPE_CHECKING, Dict, List

from .items import TAGS, Module, make_module
from .stats import StatBlock
from .synergies import attach_synergies

if TYPE_CHECKING:  # pragma: no cover
    from ..world import World


def apply_loadout(world: "World", base_stats: Dict[str, float], module_ids: List[str]) -> List[Module]:
    """Setzt world.stats neu, instanziert und attacht die Module, dann die Synergien.

    Unbekannte IDs werden übersprungen. Die Module landen zusätzlich in world.modules.
    Für Schiffswerte plus Draft-Boni base_stats mit stats.combine_base() bilden.
    """
    # Erneuter Aufruf: Hooks der alten Module und Synergien abmelden, sonst wirken sie doppelt
    for old in getattr(world, "modules", []) or []:
        world.hooks.off_source(old.id)
    for tag in TAGS:
        world.hooks.off_source(f"syn_{tag}")
    if getattr(world, "modules", None):
        world.allies.clear()  # Drohnen der alten Module verschwinden mit ihnen
    world.stats = StatBlock(base_stats)
    modules: List[Module] = []
    for item_id in module_ids:
        try:
            module = make_module(item_id)
        except KeyError:
            continue
        modules.append(module)
    for module in modules:
        module.attach(world)
    attach_synergies(world, [m.id for m in modules])
    world.modules = modules
    return modules
