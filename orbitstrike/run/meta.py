"""Meta-Progression über Runs hinweg: Sternenstaub, Schiffe, Modul-Pakete, Bedrohungsstufen.

Bewusst ohne dauerhafte Werte-Boni, damit Runs fair bleiben. Freigeschaltet werden nur
Optionen (Schiffe, Module im Pool, höhere Bedrohung).

meta.json wird robust geladen: fehlende Schlüssel bekommen den Standardwert, ein Feld mit
falschem Typ ebenso, unbekannte Schlüssel, Schiffe, Pakete und Modul-IDs werden still verworfen.
Eine kaputte Datei setzt also nie das Spiel außer Gefecht.
"""
from __future__ import annotations

from dataclasses import asdict, dataclass, field
from typing import Any, Dict, List, Optional, Set

from .. import storage
from . import threat as T
from .ships import SHIP_IDS, get_ship
from .state import RunState

META_FILE = "meta.json"

# Zum Start freigeschaltet: 28 Module, jeder Tag mindestens einmal, alle Startmodule der Schiffe
STARTER_MODULES: List[str] = [
    "thermal_core", "heat_sink", "coolant_loop", "overclock",
    "tungsten_tips", "targeting_lens", "hollow_point", "rail_accelerator", "twin_barrel",
    "ammo_printer", "payload_plus", "kill_reload",
    "wingman", "repair_bot",
    "capacitor", "overshield", "reflector", "graze_core", "emergency_field",
    "arc_emitter",
    "cryo_rounds", "shatter",
    "salvage_magnet", "bounty_chip", "compound_interest", "blood_contract",
    "glass_cannon", "lucky_star",
]

# Drei Pakete mit je 5 Modulen schalten die übrigen 15 frei
MODULE_PACKS: Dict[str, List[str]] = {
    "pack_overload": ["vent_nova", "ember_rounds", "static_build", "tesla_hull", "storm_cell"],
    "pack_swarm": ["micro_missiles", "cluster_bomb", "orbit_saw", "interceptor", "drone_link"],
    "pack_void": ["split_chamber", "frost_wake", "absolute_zero", "phoenix_core", "singularity"],
}
PACK_COSTS: Dict[str, int] = {"pack_overload": 200, "pack_swarm": 300, "pack_void": 400}
PACK_NAMES: Dict[str, str] = {"pack_overload": "OVERLOAD PACK", "pack_swarm": "SWARM PACK",
                              "pack_void": "VOID PACK"}

ALL_MODULE_IDS: List[str] = STARTER_MODULES + [m for ids in MODULE_PACKS.values() for m in ids]

# Bestwerte je Schiff; jeweils das Maximum über alle Runs
BEST_KEYS = ("kills", "sector", "stardust", "win_threat")

DUST_COMBAT, DUST_ELITE, DUST_BOSS = 10, 25, 60
DUST_THREAT_PERCENT = 15


@dataclass
class MetaProgress:
    stardust: int = 0
    ships: List[str] = field(default_factory=lambda: ["starblade"])
    packs: List[str] = field(default_factory=list)
    max_threat: Dict[str, int] = field(default_factory=dict)   # höchste freigeschaltete Stufe je Schiff
    seen_modules: List[str] = field(default_factory=list)
    seen_enemies: List[str] = field(default_factory=list)
    seen_bosses: List[str] = field(default_factory=list)
    best: Dict[str, dict] = field(default_factory=dict)
    runs: int = 0
    wins: int = 0


# ---------------------------------------------------------------------- Abfragen


def unlocked_modules(meta: MetaProgress) -> Set[str]:
    result = set(STARTER_MODULES)
    for pack in meta.packs:
        result.update(MODULE_PACKS.get(pack, ()))
    return result


def max_threat_for(meta: MetaProgress, ship_id: str) -> int:
    return T.clamp(meta.max_threat.get(ship_id, 0))


def stardust_for(state: RunState) -> int:
    """10 je Gefecht, 25 je Elite, 60 je Boss, mal (1 + 0,15 x Bedrohung), ganzzahlig abgerundet."""
    c = state.counters
    base = DUST_COMBAT * c.get("combats", 0) + DUST_ELITE * c.get("elites", 0) + DUST_BOSS * c.get("bosses", 0)
    return max(0, base) * (100 + DUST_THREAT_PERCENT * T.clamp(state.threat)) // 100


# ---------------------------------------------------------------------- Run abrechnen


def record_run(meta: MetaProgress, state: RunState, unlocked: Optional[List[str]] = None) -> int:
    """Beendeten Run verbuchen: Staub gutschreiben, Regeln für Freischaltungen anwenden.

    Gibt den verdienten Staub zurück. Ist unlocked eine Liste, kommen dort die Texte neuer
    Freischaltungen hinein (für die Run-Zusammenfassung). Tagesruns schalten keine Bedrohung frei,
    weil ihre Stufe fest vorgegeben ist.
    """
    notes = unlocked if unlocked is not None else []
    dust = stardust_for(state)
    meta.stardust += dust
    meta.runs += 1
    won = state.status == "won"
    if won:
        meta.wins += 1
        current = max_threat_for(meta, state.ship_id)
        if not state.daily and state.threat >= current and state.threat < T.MAX_THREAT:
            meta.max_threat[state.ship_id] = state.threat + 1
            notes.append(f"THREAT {state.threat + 1} FOR {state.ship_id.upper()}")
    for ship_id in SHIP_IDS:
        rule = get_ship(ship_id).unlock_rule
        if ship_id not in meta.ships and rule == "reach_sector_2" and state.sector >= 2:
            meta.ships.append(ship_id)
            notes.append(f"SHIP {ship_id.upper()}")
    known = set(ALL_MODULE_IDS)
    for module_id in state.modules:
        if module_id in known and module_id not in meta.seen_modules:
            meta.seen_modules.append(module_id)
    if state.ship_id in SHIP_IDS:
        best = meta.best.setdefault(state.ship_id, {})
        values = {"kills": state.counters.get("kills", 0), "sector": state.sector, "stardust": dust}
        if won:
            values["win_threat"] = state.threat
        for key, value in values.items():
            best[key] = max(best.get(key, value), value)
    return dust


# ---------------------------------------------------------------------- Käufe


def _cost(kind: str, item_id: str) -> Optional[int]:
    """Preis eines kaufbaren Eintrags oder None, wenn er nicht kaufbar ist."""
    if kind == "ship" and item_id in SHIP_IDS:
        ship = get_ship(item_id)
        return ship.unlock_cost if ship.unlock_rule is None and ship.unlock_cost > 0 else None
    if kind == "pack" and item_id in MODULE_PACKS:
        return PACK_COSTS[item_id]
    return None


def _owned(meta: MetaProgress, kind: str, item_id: str) -> bool:
    return item_id in (meta.ships if kind == "ship" else meta.packs)


def can_unlock(meta: MetaProgress, kind: str, item_id: str) -> bool:
    cost = _cost(kind, item_id)
    return cost is not None and not _owned(meta, kind, item_id) and meta.stardust >= cost


def unlock(meta: MetaProgress, kind: str, item_id: str) -> bool:
    """Kaufen, wenn möglich. Speichert nicht selbst (Aufrufer ruft save_meta)."""
    if not can_unlock(meta, kind, item_id):
        return False
    meta.stardust -= _cost(kind, item_id) or 0
    (meta.ships if kind == "ship" else meta.packs).append(item_id)
    return True


# ---------------------------------------------------------------------- Persistenz


def save_meta(meta: MetaProgress) -> None:
    storage.save_json(META_FILE, asdict(meta))


def load_meta() -> MetaProgress:
    """Meta-Stand laden; nie eine Ausnahme, im Zweifel Standardwerte je Feld."""
    return meta_from_dict(storage.load_json(META_FILE, None))


def _is_int(v: Any) -> bool:
    return isinstance(v, int) and not isinstance(v, bool)


def _known_list(value: Any, known: Set[str]) -> List[str]:
    """Bekannte, eindeutige Strings in Originalreihenfolge; alles andere fällt weg."""
    if not isinstance(value, list):
        return []
    result: List[str] = []
    for item in value:
        if isinstance(item, str) and item in known and item not in result:
            result.append(item)
    return result


def _free_list(value: Any) -> List[str]:
    """Strings ohne bekannte Gesamtliste (Gegner, Bosse), eindeutig."""
    return _known_list(value, {v for v in value if isinstance(v, str)} if isinstance(value, list) else set())


def meta_from_dict(data: Any) -> MetaProgress:
    meta = MetaProgress()
    if not isinstance(data, dict):
        return meta
    ships = set(SHIP_IDS)
    for key in ("stardust", "runs", "wins"):
        if _is_int(data.get(key)):
            setattr(meta, key, max(0, data[key]))
    meta.ships = ["starblade"] + [s for s in _known_list(data.get("ships"), ships) if s != "starblade"]
    meta.packs = _known_list(data.get("packs"), set(MODULE_PACKS))
    meta.seen_modules = _known_list(data.get("seen_modules"), set(ALL_MODULE_IDS))
    meta.seen_enemies = _free_list(data.get("seen_enemies"))
    meta.seen_bosses = _free_list(data.get("seen_bosses"))
    raw = data.get("max_threat")
    if isinstance(raw, dict):
        meta.max_threat = {k: T.clamp(v) for k, v in raw.items() if k in ships and _is_int(v)}
    raw = data.get("best")
    if isinstance(raw, dict):
        for ship_id, values in raw.items():
            if ship_id not in ships or not isinstance(values, dict):
                continue
            clean = {k: v for k, v in values.items() if k in BEST_KEYS and _is_int(v)}
            if clean:
                meta.best[ship_id] = clean
    return meta
