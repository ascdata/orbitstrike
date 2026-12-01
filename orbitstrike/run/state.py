"""Zustand eines laufenden Runs und seine Persistenz in run.json.

Zwischen zwei Knoten wird der komplette Zustand gespeichert. Beim Laden gilt: fehlende Felder
bekommen ihren Standardwert, unbekannte Felder werden ignoriert, unbekannte Modul-IDs still
verworfen. Hat ein vorhandenes Feld den falschen Typ, gilt der Run als kaputt (kein Run).
"""
from __future__ import annotations

import copy
from dataclasses import asdict, dataclass, field, fields
from typing import Any, Callable, Dict, List, Optional

from .. import storage

RUN_FILE = "run.json"

COUNTER_KEYS = ("kills", "elites", "bosses", "combats", "frames", "scrap_earned", "nodes")
STATUSES = ("active", "won", "lost")


# GLASS CANNON kürzt die Max-HP nur im Gefecht; RunState.max_hp bleibt ungekürzt
GLASS_CANNON_ID = "glass_cannon"
GLASS_HP_FACTOR = 0.6


def glass_max_hp(max_hp: float) -> float:
    """Max-HP unter GLASS CANNON: 60 %, gerundet, mindestens 1."""
    return float(max(1, round(max_hp * GLASS_HP_FACTOR)))


def effective_max_hp(state: "RunState") -> float:
    """Max-HP, die im Gefecht tatsächlich gelten (GLASS CANNON eingerechnet)."""
    if GLASS_CANNON_ID in state.modules:
        return glass_max_hp(state.max_hp)
    return float(state.max_hp)


def effective_hp(state: "RunState") -> float:
    """HP für Anzeigen, höchstens die effektiven Max-HP."""
    return min(float(state.hp), effective_max_hp(state))


def heal(state: "RunState", amount: float) -> None:
    """Reparatur bis höchstens zu den effektiven Max-HP. Senkt nie HP, die schon darüber liegen."""
    state.hp = max(float(state.hp), min(effective_max_hp(state), float(state.hp) + amount))


def raise_max_hp(state: "RunState", amount: float) -> None:
    """Max-HP und HP um amount anheben; HP höchstens bis zur effektiven Grenze (nie senken)."""
    old = float(state.hp)
    state.max_hp += amount
    state.hp = max(old, min(old + amount, effective_max_hp(state)))


def add_module(state: "RunState", item_id: str) -> None:
    """Modul in den Run aufnehmen. GLASS CANNON kappt HP sofort auf die effektive Grenze,
    sonst ließen sich HP-Preise mit HP über der Gefechtsgrenze gratis zahlen."""
    if item_id in state.modules:
        return
    state.modules.append(item_id)
    if item_id == GLASS_CANNON_ID:
        state.hp = min(float(state.hp), effective_max_hp(state))


def _default_counters() -> Dict[str, int]:
    return {k: 0 for k in COUNTER_KEYS}


@dataclass
class RunState:
    seed: int
    ship_id: str
    threat: int = 0
    daily: bool = False
    sector: int = 1
    map_data: Optional[dict] = None
    position: Optional[str] = None
    visited: List[str] = field(default_factory=list)
    hp: float = 10.0
    max_hp: float = 10.0
    scrap: int = 0
    rockets: int = 5
    bombs: int = 1
    shield: int = 0
    weapon_kind: str = "blaster"
    weapon_level: int = 1
    modules: List[str] = field(default_factory=list)
    bonus_stats: Dict[str, float] = field(default_factory=dict)   # dauerhafte Werte-Boni aus Drafts
    draft_pity: int = 0
    phoenix_used: bool = False
    pending: Optional[dict] = None        # betretener, nicht abgeschlossener Knoten {"node": id, "kind": str}
    counters: Dict[str, int] = field(default_factory=_default_counters)
    status: str = "active"
    seen_events: List[str] = field(default_factory=list)    # schon gezeigte Ereignisse (pick_event)
    seen_enemies: List[str] = field(default_factory=list)   # Gegner-IDs aus ENEMY_COST, für den Kodex
    seen_bosses: List[str] = field(default_factory=list)    # Boss-IDs aus BOSS_IDS, für den Kodex

    def __post_init__(self) -> None:
        # Zähler immer vollständig, auch wenn nur einzelne übergeben wurden
        for key in COUNTER_KEYS:
            self.counters.setdefault(key, 0)

    def to_dict(self) -> dict:
        """Tiefe Kopie als JSON-taugliches Dict."""
        return copy.deepcopy(asdict(self))

    @classmethod
    def from_dict(cls, data: Any, known_modules: Optional[set] = None) -> Optional["RunState"]:
        """Zustand aus gespeicherten Daten, None bei unbrauchbaren Daten."""
        if not isinstance(data, dict):
            return None
        kwargs: Dict[str, Any] = {}
        for f in fields(cls):
            if f.name not in data:
                if f.name in ("seed", "ship_id"):
                    return None
                continue
            value = data[f.name]
            check = _CHECKS[f.name]
            if not check(value):
                return None
            kwargs[f.name] = copy.deepcopy(value)
        for key in ("hp", "max_hp"):
            if key in kwargs:
                kwargs[key] = float(kwargs[key])
        if "bonus_stats" in kwargs:
            kwargs["bonus_stats"] = {k: float(v) for k, v in kwargs["bonus_stats"].items()}
        if known_modules is not None and "modules" in kwargs:
            kwargs["modules"] = [m for m in kwargs["modules"] if m in known_modules]
        if kwargs.get("status", "active") not in STATUSES:
            return None
        return cls(**kwargs)


# ---------------------------------------------------------------------- Typprüfung


def _is_int(v: Any) -> bool:
    return isinstance(v, int) and not isinstance(v, bool)


def _is_num(v: Any) -> bool:
    return isinstance(v, (int, float)) and not isinstance(v, bool)


def _is_str(v: Any) -> bool:
    return isinstance(v, str)


def _is_bool(v: Any) -> bool:
    return isinstance(v, bool)


def _opt(check: Callable[[Any], bool]) -> Callable[[Any], bool]:
    return lambda v: v is None or check(v)


def _list_of(check: Callable[[Any], bool]) -> Callable[[Any], bool]:
    return lambda v: isinstance(v, list) and all(check(x) for x in v)


def _dict_of(check: Callable[[Any], bool]) -> Callable[[Any], bool]:
    return lambda v: isinstance(v, dict) and all(isinstance(k, str) and check(x) for k, x in v.items())


_CHECKS: Dict[str, Callable[[Any], bool]] = {
    "seed": _is_int,
    "ship_id": _is_str,
    "threat": _is_int,
    "daily": _is_bool,
    "sector": _is_int,
    "map_data": _opt(lambda v: isinstance(v, dict)),
    "position": _opt(_is_str),
    "visited": _list_of(_is_str),
    "hp": _is_num,
    "max_hp": _is_num,
    "scrap": _is_int,
    "rockets": _is_int,
    "bombs": _is_int,
    "shield": _is_int,
    "weapon_kind": _is_str,
    "weapon_level": _is_int,
    "modules": _list_of(_is_str),
    "bonus_stats": _dict_of(_is_num),
    "draft_pity": _is_int,
    "phoenix_used": _is_bool,
    "pending": _opt(lambda v: isinstance(v, dict)),
    "counters": _dict_of(_is_int),
    "status": _is_str,
    "seen_events": _list_of(_is_str),
    "seen_enemies": _list_of(_is_str),
    "seen_bosses": _list_of(_is_str),
}


# ---------------------------------------------------------------------- Persistenz


def save_run(state: RunState) -> None:
    storage.save_json(RUN_FILE, state.to_dict())


def load_run(known_modules: Optional[set] = None) -> Optional[RunState]:
    """Gespeicherten Run laden; None, wenn keiner da ist oder die Datei unbrauchbar ist."""
    return RunState.from_dict(storage.load_json(RUN_FILE, None), known_modules=known_modules)


def clear_run() -> None:
    """Gespeicherten Run verwerfen. Schreibt null statt zu löschen (Persistenz nur über storage)."""
    storage.save_json(RUN_FILE, None)
