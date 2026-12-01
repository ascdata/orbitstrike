"""Belohnungen: Draft nach Gefechten, Angebote und ihre Anwendung auf den RunState.

Ein Draft zeigt 3 Optionen (plus draft_size aus Modulen und Synergien). Regeln laut Spec:
Module im Besitz erscheinen nicht erneut, ELITE verschiebt die Seltenheit um eine Stufe,
BOSS bietet nur EPIC+, TREASURE nur Module ab RARE, nach 4 Drafts ohne RARE+ ist die
nächste Modul-Option garantiert RARE+ (Pity). Mindestens 2 Module, wenn genug verfügbar,
sonst füllen Werte-Angebote auf.
"""
from __future__ import annotations

import random
from dataclasses import dataclass
from typing import Dict, List, Optional, Sequence, Set, Tuple

from . import synergies
from .items import RARITIES, ItemDef, all_items, run_effect
from .state import RunState

OFFER_KINDS = ("module", "weapon_level", "weapon_switch", "stat", "repair", "rockets", "bomb")
SOURCES = ("combat", "elite", "boss", "treasure")

RARITY_WEIGHTS: Dict[str, int] = {"common": 60, "rare": 30, "epic": 9, "legendary": 1}

# Dauerhafte Werte-Boni (landen in state.bonus_stats)
STAT_OFFERS: Tuple[Tuple[str, float], ...] = (("max_hp", 2), ("rockets", 3), ("bombs", 1), ("damage", 0.08))
_STAT_LABELS = {"max_hp": "+2 MAX HP", "rockets": "+3 ROCKETS", "bombs": "+1 BOMB", "damage": "+8% DAMAGE"}
_STAT_DESCS = {
    "max_hp": "RAISES MAX HP AND HEALS 2",
    "rockets": "THREE MORE ROCKETS",
    "bombs": "ONE MORE BOMB",
    "damage": "ALL DAMAGE +8% FOR THE RUN",
}

DRAFT_SIZE = 3
MIN_MODULES = 2
PITY_LIMIT = 4
SKIP_SCRAP = 10
REPAIR_HP = 3          # Shop-Reparatur
ROCKET_PACK = 3        # Shop-Raketen
BOMB_PACK = 1          # Shop-Bombe
EXTRA_MODULE_CHANCE = 0.5   # freie Plätze über MIN_MODULES: Chance auf ein weiteres Modul

# Zusammenfassung wie in items.run_effect
_SUM_KEYS = ("draft_size",)
_PRODUCT_KEYS = ("shop_mult",)


@dataclass
class Offer:
    kind: str
    label: str
    desc: str
    rarity: str = "common"
    item_id: Optional[str] = None
    weapon_kind: Optional[str] = None
    stat: Optional[Tuple[str, float]] = None
    price: int = 0


# ---------------------------------------------------------------------- Run-Wirkungen


def run_value(state: RunState, key: str, default: float) -> float:
    """Run-Wirkung aus Modulen und aktiven Synergien zusammen (Summe, Produkt oder Maximum)."""
    value = run_effect(state.modules, key, default)
    syn = synergies.run_effects(state.modules).get(key)
    if syn is None:
        return value
    if key in _SUM_KEYS:
        return value + syn
    if key in _PRODUCT_KEYS:
        return value * syn
    return max(value, syn)


# ---------------------------------------------------------------------- Seltenheit


def _shift(rarity: str, steps: int) -> str:
    idx = min(len(RARITIES) - 1, max(0, RARITIES.index(rarity) + steps))
    return RARITIES[idx]


def _allowed(source: str) -> Tuple[str, ...]:
    if source == "boss":
        return ("epic", "legendary")
    if source == "treasure":
        return ("rare", "epic", "legendary")
    return RARITIES   # ELITE fällt notfalls auch auf COMMON zurück


def roll_rarity(rng: random.Random, source: str, force_rare: bool = False) -> str:
    """Seltenheit einer Modul-Option. ELITE verschiebt um eine Stufe nach oben."""
    pool = RARITIES
    if source == "boss":
        pool = ("epic", "legendary")
    elif source == "treasure" or force_rare:
        pool = ("rare", "epic", "legendary")
    rarity = rng.choices(pool, weights=[RARITY_WEIGHTS[r] for r in pool])[0]
    if source == "elite":
        rarity = _shift(rarity, 1)
    return rarity


def _pick_module(rng: random.Random, candidates: List[ItemDef], rarity: str,
                 allowed: Sequence[str]) -> Optional[ItemDef]:
    """Zufälliges Modul der Seltenheit; sonst die nächstgelegene erlaubte (bei Gleichstand höher)."""
    target = RARITIES.index(rarity)
    order = sorted(allowed, key=lambda r: (abs(RARITIES.index(r) - target), -RARITIES.index(r)))
    for r in order:
        pool = [d for d in candidates if d.rarity == r]
        if pool:
            return rng.choice(pool)
    return None


# ---------------------------------------------------------------------- Angebote bauen


def module_offer(defn: ItemDef) -> Offer:
    return Offer("module", defn.name, defn.desc, defn.rarity, item_id=defn.id)


def stat_offer(stat: Tuple[str, float]) -> Offer:
    return Offer("stat", _STAT_LABELS[stat[0]], _STAT_DESCS[stat[0]], stat=stat)


def weapon_max_level(kind: str) -> int:
    from ..weapons import make_weapon   # spät importiert: weapons zieht Pyxel nach
    return make_weapon(kind).max_level


def weapon_kinds() -> Tuple[str, ...]:
    from ..weapons import WEAPON_KINDS
    return WEAPON_KINDS


def weapon_level_offer(state: RunState) -> Optional[Offer]:
    """Waffenstufe +1, None wenn die Waffe schon maximal ist."""
    if state.weapon_level >= weapon_max_level(state.weapon_kind):
        return None
    name = state.weapon_kind.upper()
    return Offer("weapon_level", f"{name} LV {state.weapon_level + 1}", "WEAPON LEVEL +1",
                 weapon_kind=state.weapon_kind)


def weapon_switch_offer(state: RunState, rng: random.Random) -> Optional[Offer]:
    """Wechsel auf eine andere Waffe, die Stufe bleibt (begrenzt auf deren Maximum)."""
    others = [k for k in weapon_kinds() if k != state.weapon_kind]
    if not others:
        return None
    kind = rng.choice(others)
    top = weapon_max_level(kind)
    desc = "NEW WEAPON, SAME LEVEL" if state.weapon_level <= top else f"NEW WEAPON, LEVEL CAPPED AT {top}"
    return Offer("weapon_switch", f"SWITCH TO {kind.upper()}", desc, weapon_kind=kind)


def module_candidates(state: RunState, unlocked: Set[str], exclude: Sequence[str] = ()) -> List[ItemDef]:
    """Freigeschaltete Module, die weder im Besitz noch schon angeboten sind (Registry-Reihenfolge)."""
    return [d for d in all_items()
            if d.id in unlocked and d.id not in state.modules and d.id not in exclude]


def _next_module(state: RunState, rng: random.Random, source: str, unlocked: Set[str],
                 offers: List[Offer], force_rare: bool) -> Optional[Offer]:
    taken = [o.item_id for o in offers if o.item_id]
    candidates = module_candidates(state, unlocked, taken)
    allowed = _allowed(source)
    if force_rare and source != "boss":
        allowed = ("rare", "epic", "legendary")
    rarity = roll_rarity(rng, source, force_rare)
    defn = _pick_module(rng, candidates, rarity, allowed)
    if defn is None and force_rare:
        # kein RARE+ mehr verfügbar: Pity greift nicht, normal würfeln
        return _next_module(state, rng, source, unlocked, offers, False)
    return module_offer(defn) if defn else None


def roll_draft(state: RunState, rng: random.Random, source: str, unlocked: Set[str]) -> List[Offer]:
    """Draft-Optionen erzeugen und den Pity-Zähler im state fortschreiben."""
    if source not in SOURCES:
        raise ValueError(f"unbekannte Draft-Quelle {source!r}")
    size = max(1, DRAFT_SIZE + int(run_value(state, "draft_size", 0)))
    force = state.draft_pity >= PITY_LIMIT
    offers: List[Offer] = []
    modules_only = source in ("boss", "treasure")

    # Pflicht-Module (Boss/Treasure: alle Plätze)
    wanted = size if modules_only else min(MIN_MODULES, size)
    for i in range(wanted):
        offer = _next_module(state, rng, source, unlocked, offers, force and i == 0)
        if offer is None:
            break
        offers.append(offer)

    # Übrige Plätze: weitere Module oder Waffe/Werte (Boss/Treasure: nur Werte als Notnagel)
    extras: List[Offer] = []
    if not modules_only:
        for o in (weapon_level_offer(state), weapon_switch_offer(state, rng)):
            if o is not None:
                extras.append(o)
    stats = [stat_offer(s) for s in STAT_OFFERS]
    rng.shuffle(stats)
    short = len(offers) < wanted      # zu wenig Module verfügbar
    module_left = not short and not modules_only
    while len(offers) < size:
        if module_left and rng.random() < EXTRA_MODULE_CHANCE:
            offer = _next_module(state, rng, source, unlocked, offers, False)
            if offer is not None:
                offers.append(offer)
                continue
            module_left = False
        if short or modules_only or not extras:
            source_list = stats or extras       # Notnagel: zuerst Werte-Angebote
        else:
            source_list = extras if (not stats or rng.random() < 0.5) else stats
        if not source_list:
            break
        offers.append(source_list.pop(0))

    rng.shuffle(offers)
    if any(o.kind == "module" and o.rarity != "common" for o in offers):
        state.draft_pity = 0
    else:
        state.draft_pity += 1
    return offers


# ---------------------------------------------------------------------- Anwenden


def _clamp_level(kind: str, level: int) -> int:
    return max(1, min(weapon_max_level(kind), level))


def apply_offer(state: RunState, offer: Offer) -> None:
    """Gewähltes oder gekauftes Angebot auf den Run anwenden."""
    kind = offer.kind
    if kind == "module":
        if offer.item_id and offer.item_id not in state.modules:
            state.modules.append(offer.item_id)
    elif kind == "weapon_level":
        state.weapon_level = _clamp_level(state.weapon_kind, state.weapon_level + 1)
    elif kind == "weapon_switch":
        if offer.weapon_kind:
            state.weapon_kind = offer.weapon_kind
            state.weapon_level = _clamp_level(state.weapon_kind, state.weapon_level)
    elif kind == "stat":
        if offer.stat is None:
            raise ValueError("Werte-Angebot ohne stat")
        key, value = offer.stat
        state.bonus_stats[key] = state.bonus_stats.get(key, 0.0) + float(value)
        # Ressourcen wirken sofort; damage verrechnet stats.combine_base im Gefecht
        if key == "max_hp":
            state.max_hp += value
            state.hp += value
        elif key == "rockets":
            state.rockets += int(value)
        elif key == "bombs":
            state.bombs += int(value)
    elif kind == "repair":
        amount = offer.stat[1] if offer.stat else REPAIR_HP
        state.hp = min(state.max_hp, state.hp + amount)
    elif kind == "rockets":
        state.rockets += int(offer.stat[1]) if offer.stat else ROCKET_PACK
    elif kind == "bomb":
        state.bombs += int(offer.stat[1]) if offer.stat else BOMB_PACK
    else:
        raise ValueError(f"unbekannte Angebotsart {kind!r}")


def gain_scrap(state: RunState, amount: int) -> None:
    """Schrott gutschreiben und in der Statistik zählen."""
    state.scrap += amount
    state.counters["scrap_earned"] = state.counters.get("scrap_earned", 0) + amount


def skip_draft(state: RunState) -> None:
    gain_scrap(state, SKIP_SCRAP)
