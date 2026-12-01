"""Die 43 Module des Roguelike-Modus, je Tag eine Datei.

Der Import dieses Pakets registriert alle Module in der Registry (run/items.py). items.py
importiert das Paket am Dateiende, damit get_item und all_items immer vollständig sind.

Gemeinsame Regeln:
- Hooks und Modifikatoren tragen source=self.id (Synergien source="syn_<tag>").
- Sichtbare Auslösungen senden emit("module_trigger", id=...), Kettenblitze emit("chain", points=...).
- Blitze (source "volt") und Splitter (source "split") lösen keine Kettenwirkungen aus.
"""
from __future__ import annotations

from typing import TYPE_CHECKING, Any, Optional, Tuple

from ..items import ItemDef, register

if TYPE_CHECKING:  # pragma: no cover
    from ...world import World

# Projektilquellen, die selbst keine Kettenwirkung (Blitz, Splitter, Zähler) auslösen
CHAIN_FREE = ("split", "volt")


def define(item_id: str, name: str, desc: str, rarity: str, tag: Optional[str], factory: Any) -> None:
    """Modul registrieren; tag None bedeutet ohne Tag."""
    tags: Tuple[str, ...] = (tag,) if tag else ()
    register(ItemDef(item_id, name, desc, rarity, tags, factory))


def has_module(world: "World", item_id: str) -> bool:
    """True, wenn das Modul im aktuellen Gefecht angebracht ist (zur Laufzeit, nicht in attach)."""
    return any(m.id == item_id for m in getattr(world, "modules", ()) or ())


def synergy_active(world: "World", tag: str) -> bool:
    """True, wenn die Synergie des Tags aktiv ist (gesetzt von synergies.attach_synergies)."""
    return tag in world.flags.get("synergies", ())


def trigger(world: "World", item_id: str) -> None:
    """Sichtbare Modulauslösung melden (HUD, Sound)."""
    world.emit("module_trigger", id=item_id)


def chain_source(bullet: Any) -> bool:
    """Darf dieser Treffer Kettenwirkungen auslösen? Nein für Blitze und Splitter."""
    return getattr(bullet, "source", "weapon") not in CHAIN_FREE


def is_slowed(enemy: Any) -> bool:
    return "slow" in enemy.status or "freeze" in enemy.status


# Teilmodule registrieren sich beim Import (Reihenfolge = Registrierungsreihenfolge)
from . import heat, kinetic, rocket, drone, shield, volt, cryo, scrap, misc  # noqa: E402,F401

ALL_MODULE_IDS = [
    "thermal_core", "heat_sink", "coolant_loop", "overclock", "vent_nova", "ember_rounds",
    "tungsten_tips", "targeting_lens", "hollow_point", "rail_accelerator", "twin_barrel", "split_chamber",
    "ammo_printer", "payload_plus", "kill_reload", "micro_missiles", "cluster_bomb",
    "wingman", "orbit_saw", "interceptor", "repair_bot", "drone_link",
    "capacitor", "overshield", "reflector", "graze_core", "emergency_field",
    "arc_emitter", "static_build", "tesla_hull", "storm_cell",
    "cryo_rounds", "shatter", "frost_wake", "absolute_zero",
    "salvage_magnet", "bounty_chip", "compound_interest", "blood_contract",
    "glass_cannon", "lucky_star", "phoenix_core", "singularity",
]
