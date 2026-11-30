"""Modul-Registry: Definitionen (ItemDef), Basisklasse Module und Run-weite Wirkungen.

Ein Modul wirkt im Gefecht über attach(world): Werte-Modifikatoren in world.stats und Hooks
in world.hooks, jeweils mit source=self.id, damit sie sich gezielt entfernen lassen.
Run-weite Wirkungen außerhalb des Gefechts (Draft-Größe, Shop-Preise, HP-Zahlung) stehen in
run_effects und werden über run_effect() zusammengefasst.
"""
from __future__ import annotations

from dataclasses import dataclass
from typing import TYPE_CHECKING, Any, Callable, Dict, Iterable, List, Tuple

from .stats import Modifier

if TYPE_CHECKING:  # pragma: no cover
    from ..world import World

RARITIES = ("common", "rare", "epic", "legendary")
TAGS = ("heat", "kinetic", "rocket", "drone", "shield", "volt", "cryo", "scrap")

# Zusammenfassung je Schlüssel in run_effect: Summe, Produkt, sonst Maximum (Schalter)
_SUM_KEYS = ("draft_size",)
_PRODUCT_KEYS = ("shop_mult",)


class Module:
    """Basisklasse aller Module. Unterklassen überschreiben attach und bei Bedarf on_combat_end."""

    id: str = ""
    run_effects: Dict[str, float] = {}   # nur lesen; bekannte Schlüssel: draft_size, shop_mult, hp_payment

    def attach(self, world: "World") -> None:
        """Werte und Hooks mit source=self.id registrieren. Wird je Gefecht einmal aufgerufen."""

    def on_combat_end(self, state: Any) -> None:
        """Nach einem gewonnenen Gefecht mit dem RunState aufgerufen (z. B. REPAIR BOT)."""

    def draw(self, world: "World") -> None:  # pragma: no cover (Grafik)
        """Optionale Zeichnung sichtbarer Teile, die keine eigenen Entitäten sind."""


class StatModule(Module):
    """Modul, das nur Werte verändert. mods: Folge aus (stat, op, value)."""

    mods: Tuple[Tuple[str, str, float], ...] = ()

    def attach(self, world: "World") -> None:
        for stat, op, value in self.mods:
            world.stats.add(Modifier(stat, op, value, self.id))


@dataclass(frozen=True)
class ItemDef:
    id: str
    name: str
    desc: str
    rarity: str
    tags: Tuple[str, ...]
    factory: Callable[[], Module]


_REGISTRY: Dict[str, ItemDef] = {}


def register(defn: ItemDef) -> None:
    if defn.id in _REGISTRY:
        raise ValueError(f"Modul {defn.id!r} ist schon registriert")
    if defn.rarity not in RARITIES:
        raise ValueError(f"unbekannte Seltenheit {defn.rarity!r}")
    for tag in defn.tags:
        if tag not in TAGS:
            raise ValueError(f"unbekannter Tag {tag!r}")
    _REGISTRY[defn.id] = defn


def get_item(item_id: str) -> ItemDef:
    return _REGISTRY[item_id]   # KeyError bei unbekannter ID


def all_items() -> List[ItemDef]:
    """Alle Definitionen in Registrierungsreihenfolge."""
    return list(_REGISTRY.values())


def make_module(item_id: str) -> Module:
    module = get_item(item_id).factory()
    module.id = item_id
    return module


def run_effect(module_ids: Iterable[str], key: str, default: float) -> float:
    """Run-weite Wirkung aller bekannten Module zu einem Schlüssel.

    draft_size: default plus Summe; shop_mult: default mal Produkt; sonst Maximum aus default
    und allen Werten (Schalter wie hp_payment). Unbekannte IDs werden übersprungen.
    """
    values = []
    for item_id in module_ids:
        if item_id not in _REGISTRY:
            continue
        effects = make_module(item_id).run_effects
        if key in effects:
            values.append(effects[key])
    if key in _SUM_KEYS:
        return default + sum(values)
    if key in _PRODUCT_KEYS:
        result = default
        for v in values:
            result *= v
        return result
    return max([default] + values)


# ---------------------------------------------------------------------- Beispielmodule
# Task 6 verschiebt diese beiden nach run/modules/heat.py und kinetic.py.


class HeatSink(StatModule):
    mods = (("heat_gen", "mul", 0.8),)


class TungstenTips(StatModule):
    mods = (("pierce", "add", 1),)


register(ItemDef("heat_sink", "HEAT SINK", "HEAT BUILDUP -20%", "common", ("heat",), HeatSink))
register(ItemDef("tungsten_tips", "TUNGSTEN TIPS", "+1 PIERCE", "common", ("kinetic",), TungstenTips))
