"""Synergien: ab SYNERGY_THRESHOLD Modulen desselben Tags wirkt ein Bonus.

Stub aus Welle 0: Zählen und Erkennen funktionieren schon, die Wirkungen
(attach_synergies, run_effects) füllt Task 6.
"""
from __future__ import annotations

from typing import TYPE_CHECKING, Dict, Iterable, List

from .items import TAGS, get_item

if TYPE_CHECKING:  # pragma: no cover
    from ..world import World

SYNERGY_THRESHOLD = 3


def tag_counts(module_ids: Iterable[str]) -> Dict[str, int]:
    """Anzahl Module je Tag; unbekannte IDs zählen nicht."""
    counts: Dict[str, int] = {}
    for item_id in module_ids:
        try:
            tags = get_item(item_id).tags
        except KeyError:
            continue
        for tag in tags:
            counts[tag] = counts.get(tag, 0) + 1
    return counts


def active_synergies(module_ids: Iterable[str]) -> List[str]:
    """Aktive Synergie-Tags in der Reihenfolge von TAGS."""
    counts = tag_counts(module_ids)
    return [t for t in TAGS if counts.get(t, 0) >= SYNERGY_THRESHOLD]


def attach_synergies(world: "World", module_ids: Iterable[str]) -> None:
    """Synergie-Wirkungen mit source="syn_<tag>" registrieren (Stub, Task 6)."""


def run_effects(module_ids: Iterable[str]) -> Dict[str, float]:
    """Run-weite Wirkungen aktiver Synergien, z. B. {"shop_mult": 0.8} (Stub, Task 6)."""
    return {}
