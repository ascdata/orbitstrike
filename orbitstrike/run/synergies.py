"""Synergien: ab SYNERGY_THRESHOLD Modulen desselben Tags wirkt ein Bonus.

Wirkungen (Spec):
- HEAT: Überhitzen sperrt nur 1 s statt bis Hitze 0 (world.flags["overheat_lock"]).
- KINETIC: +1 Durchschlag.
- ROCKET: alle 25 Abschüsse +1 Rakete.
- DRONE: +1 Wingman.
- SHIELD: Schild lädt alle 15 s.
- VOLT: Blitze +2 Ziele (ausgewertet in modules/volt.py).
- CRYO: jede 3. Verlangsamung friert 1,5 s ein (ausgewertet in modules/cryo.py).
- SCRAP: Shop -20 % (run_effects, außerhalb des Gefechts).

Alles im Gefecht trägt source="syn_<tag>". Die aktiven Tags stehen in world.flags["synergies"].
"""
from __future__ import annotations

from typing import TYPE_CHECKING, Any, Callable, Dict, Iterable, List

from .. import config as C
from .items import TAGS, get_item
from .stats import Modifier

if TYPE_CHECKING:  # pragma: no cover
    from ..world import World

SYNERGY_THRESHOLD = 3
SHIELD_INTERVAL = 15 * C.FPS
ROCKET_KILLS = 25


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


# ---------------------------------------------------------------------- Wirkungen je Tag


def _heat(world: "World", src: str) -> None:
    world.flags["overheat_lock"] = C.FPS
    world.flags["overheat_lock_src"] = src   # Merker: nur selbst gesetzte Sperre wieder entfernen


def _kinetic(world: "World", src: str) -> None:
    world.stats.add(Modifier("pierce", "add", 1, src))


class _Counter:
    """Zähler mit Aktion alle n Ereignisse."""

    def __init__(self, every: int, action: Callable[["World"], None]) -> None:
        self.every = every
        self.action = action
        self.count = 0

    def __call__(self, world: "World", **kw: Any) -> None:
        self.count += 1
        if self.count >= self.every:
            self.count = 0
            self.action(world)


def _rocket(world: "World", src: str) -> None:
    from .modules.rocket import add_rockets

    world.hooks.on("enemy_killed", _Counter(ROCKET_KILLS, lambda w: add_rockets(w, 1)), src)


def _drone(world: "World", src: str) -> None:
    from .modules.drone import add_wingman

    add_wingman(world, src)


def _shield(world: "World", src: str) -> None:
    from .modules.shield import add_shield

    world.hooks.on("tick", _Counter(SHIELD_INTERVAL, add_shield), src)


def _nothing(world: "World", src: str) -> None:
    """Wirkung wird an anderer Stelle über world.flags["synergies"] ausgewertet."""


_ATTACH: Dict[str, Callable[["World", str], None]] = {
    "heat": _heat,
    "kinetic": _kinetic,
    "rocket": _rocket,
    "drone": _drone,
    "shield": _shield,
    "volt": _nothing,
    "cryo": _nothing,
    "scrap": _nothing,
}


def attach_synergies(world: "World", module_ids: Iterable[str]) -> None:
    """Synergie-Wirkungen mit source="syn_<tag>" registrieren. Mehrfach aufrufbar.

    Entfernt zuerst alle Synergie-Hooks, -Modifikatoren, -Drohnen und selbst gesetzten Flags, dann werden die aktiven neu
    angebracht. Beim combat_start meldet jede aktive Synergie emit("synergy", tag=...).
    """
    for tag in TAGS:
        world.hooks.off_source(f"syn_{tag}")
        world.stats.remove_source(f"syn_{tag}")
    if world.flags.pop("overheat_lock_src", None):
        world.flags.pop("overheat_lock", None)
    world.flags.pop("synergies", None)
    # Drohnen früherer Synergien entfernen (ihre Hooks sind oben schon abgemeldet)
    syn_sources = {f"syn_{tag}" for tag in TAGS}
    if any(getattr(a, "owner", "") in syn_sources for a in world.allies):
        world.allies = [a for a in world.allies if getattr(a, "owner", "") not in syn_sources]
    active = active_synergies(module_ids)
    if not active:
        return
    world.flags["synergies"] = list(active)
    for tag in active:
        src = f"syn_{tag}"
        world.hooks.on("combat_start", lambda w, _tag=tag, **kw: w.emit("synergy", tag=_tag), src)
        _ATTACH[tag](world, src)


def run_effects(module_ids: Iterable[str]) -> Dict[str, float]:
    """Run-weite Wirkungen aktiver Synergien: SCRAP gibt {"shop_mult": 0.8}."""
    effects: Dict[str, float] = {}
    if "scrap" in active_synergies(module_ids):
        effects["shop_mult"] = 0.8
    return effects
