"""Ereignis-Callbacks der Module.

Zwei Aufrufarten auf denselben Namen:
- call(name, world, **kw): jeder Callback fn(world, **kw), Rückgabe wird ignoriert.
- filter(name, value, world, **kw): jeder Callback fn(value, world, **kw) gibt den neuen Wert zurück.

Wer welche Hooks aufruft:
- World: tick (jeden Frame), fire (bullets=), bullet_hit als filter (bullet=, enemy=),
  enemy_killed (enemy=, source=), player_hit als filter (contact=, shielded=), overheat, cooled,
  pickup (kind=), bomb, rocket (rocket=), graze (bullet=), player_dying als filter auf die HP.
- EncounterDirector bzw. run/combat.py: combat_start, combat_end.

Rekursionsschutz: Ruft ein Callback denselben Hook erneut auf, wird ab der fünften
Verschachtelungsebene nichts mehr ausgeführt (filter gibt den Wert dann unverändert zurück).
"""
from __future__ import annotations

from typing import Any, Callable, Dict, List, Tuple

HOOK_NAMES = (
    "combat_start", "tick", "fire", "bullet_hit", "enemy_killed", "player_hit", "overheat",
    "cooled", "pickup", "bomb", "rocket", "graze", "combat_end", "player_dying",
)

MAX_DEPTH = 4


class HookBus:
    def __init__(self) -> None:
        self._hooks: Dict[str, List[Tuple[str, Callable]]] = {n: [] for n in HOOK_NAMES}
        self._depth: Dict[str, int] = {n: 0 for n in HOOK_NAMES}

    def _check(self, name: str) -> None:
        if name not in self._hooks:
            raise ValueError(f"unbekannter Hook {name!r}")

    def on(self, name: str, fn: Callable, source: str) -> None:
        self._check(name)
        self._hooks[name].append((source, fn))

    def off_source(self, source: str) -> None:
        for name, entries in self._hooks.items():
            self._hooks[name] = [(s, fn) for s, fn in entries if s != source]

    def has(self, name: str) -> bool:
        """True, wenn für den Hook mindestens ein Callback registriert ist."""
        self._check(name)
        return bool(self._hooks[name])

    def call(self, name: str, world: Any, **kw: Any) -> None:
        self._check(name)
        entries = self._hooks[name]
        if not entries or self._depth[name] >= MAX_DEPTH:
            return
        self._depth[name] += 1
        try:
            # Kopie: Callbacks dürfen sich während des Aufrufs an- oder abmelden
            for _, fn in list(entries):
                fn(world, **kw)
        finally:
            self._depth[name] -= 1

    def filter(self, name: str, value: float, world: Any, **kw: Any) -> float:
        self._check(name)
        entries = self._hooks[name]
        if not entries or self._depth[name] >= MAX_DEPTH:
            return value
        self._depth[name] += 1
        try:
            for _, fn in list(entries):
                value = fn(value, world, **kw)
        finally:
            self._depth[name] -= 1
        return value
