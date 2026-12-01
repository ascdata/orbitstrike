"""Shop-Knoten: 3 Module, 1 Waffenangebot, Reparatur, Raketen, Bombe.

Preise nach Seltenheit (Module) bzw. fest (Dienste), mal Bedrohungsfaktor beim Erzeugen und
mal shop_mult (SCRAP-Synergie) beim Kauf. Der Bedrohungsfaktor steckt danach schon in
offer.price; Anzeige und Kauf nutzen deshalb beide shop_price(state, shop, i). Mit BLOOD CONTRACT (Run-Wirkung hp_payment) lässt
sich der volle Preis in HP zahlen, 1 HP je angefangene 20 Schrott, aber nur, wenn danach
mindestens 1 HP bleibt: ein Kauf darf nie töten.
"""
from __future__ import annotations

import math
import random
from dataclasses import dataclass
from typing import Dict, List, Optional, Set, Tuple

from . import rewards
from .items import RARITIES
from .rewards import (
    BOMB_PACK,
    REPAIR_HP,
    ROCKET_PACK,
    RARITY_WEIGHTS,
    Offer,
    apply_offer,
    module_candidates,
    module_offer,
    run_value,
    weapon_level_offer,
    weapon_max_level,
    weapon_switch_offer,
)
from .state import RunState, effective_hp, effective_max_hp

PRICES: Dict[str, int] = {"common": 40, "rare": 70, "epic": 110, "legendary": 160}
# Dienste und Waffen haben feste Grundpreise (Spec nennt nur Modulpreise)
SERVICE_PRICES: Dict[str, int] = {
    "weapon_level": 70,
    "weapon_switch": 50,
    "repair": 30,
    "rockets": 25,
    "bomb": 35,
}
SHOP_MODULES = 3
REROLL_BASE = 15
REROLL_STEP = 10
HP_PER_SCRAP = 20      # BLOOD CONTRACT: 1 HP je angefangene 20 Schrott


@dataclass
class Shop:
    offers: List[Offer]
    sold: List[bool]
    rerolls: int = 0
    threat_mult: float = 1.0   # nur für neue Angebote beim Reroll; steckt schon in offer.price


# ---------------------------------------------------------------------- Preise


def base_price(offer: Offer) -> int:
    if offer.kind == "module":
        return PRICES[offer.rarity]
    return SERVICE_PRICES.get(offer.kind, PRICES["common"])


def price(state: RunState, offer: Offer, threat_mult: float = 1.0) -> int:
    """Endpreis: offer.price (oder Grundpreis, wenn 0) x threat_mult x shop_mult, mindestens 1.

    Für Angebote eines Shops nie threat_mult übergeben, der steckt schon in offer.price:
    dafür shop_price verwenden.
    """
    raw = offer.price or base_price(offer)
    return max(1, int(round(raw * threat_mult * run_value(state, "shop_mult", 1.0))))


def shop_price(state: RunState, shop: Shop, i: int) -> int:
    """Preis von Angebot i, wie er angezeigt und beim Kauf abgebucht wird."""
    return price(state, shop.offers[i])


def hp_cost(scrap_price: int) -> int:
    return int(math.ceil(scrap_price / HP_PER_SCRAP))


def reroll_cost(shop: Shop) -> int:
    return REROLL_BASE + REROLL_STEP * shop.rerolls


# ---------------------------------------------------------------------- Erzeugen


def _priced(offer: Offer, threat_mult: float) -> Offer:
    offer.price = int(round(base_price(offer) * threat_mult))
    return offer


def _roll_modules(state: RunState, rng: random.Random, unlocked: Set[str], count: int,
                  exclude: List[str]) -> List[Offer]:
    """count Module ohne Besitz und ohne Doppelte; Seltenheit nach RARITY_WEIGHTS."""
    result: List[Offer] = []
    taken = list(exclude)
    for _ in range(count):
        candidates = module_candidates(state, unlocked, taken)
        if not candidates:
            break
        present = [r for r in RARITIES if any(d.rarity == r for d in candidates)]
        rarity = rng.choices(present, weights=[RARITY_WEIGHTS[r] for r in present])[0]
        defn = rng.choice([d for d in candidates if d.rarity == rarity])
        taken.append(defn.id)
        result.append(module_offer(defn))
    return result


def _weapon_offer(state: RunState, rng: random.Random) -> Optional[Offer]:
    level = weapon_level_offer(state)
    if level is not None and rng.random() < 0.5:
        return level
    return weapon_switch_offer(state, rng) or level


def _services() -> List[Offer]:
    return [
        Offer("repair", f"REPAIR {REPAIR_HP} HP", "PATCH THE HULL", stat=("hp", REPAIR_HP)),
        Offer("rockets", f"{ROCKET_PACK} ROCKETS", "RESTOCK ROCKETS", stat=("rockets", ROCKET_PACK)),
        Offer("bomb", f"{BOMB_PACK} BOMB", "RESTOCK BOMBS", stat=("bombs", BOMB_PACK)),
    ]


def generate_shop(state: RunState, rng: random.Random, unlocked: Set[str], threat_mult: float = 1.0) -> Shop:
    offers = _roll_modules(state, rng, unlocked, SHOP_MODULES, [])
    weapon = _weapon_offer(state, rng)
    if weapon is not None:
        offers.append(weapon)
    offers.extend(_services())
    for o in offers:
        _priced(o, threat_mult)
    return Shop(offers=offers, sold=[False] * len(offers), threat_mult=threat_mult)


def can_reroll(state: RunState, unlocked: Set[str]) -> bool:
    """Gibt es Module oder ein Waffenangebot, die ein Reroll würfeln könnte?"""
    if module_candidates(state, unlocked):
        return True
    if weapon_level_offer(state) is not None:
        return True
    return any(k != state.weapon_kind for k in rewards.weapon_kinds())


def reroll(state: RunState, shop: Shop, rng: random.Random, unlocked: Set[str]) -> bool:
    """Module und Waffenangebot neu würfeln (Dienste bleiben).

    False ohne genug Schrott oder wenn es nichts zu würfeln gibt (keine Modulkandidaten und
    kein Waffenangebot); dann wird auch nichts abgebucht.
    """
    cost = reroll_cost(shop)
    if state.scrap < cost or not can_reroll(state, unlocked):
        return False
    state.scrap -= cost
    shop.rerolls += 1
    keep = [(o, s) for o, s in zip(shop.offers, shop.sold) if o.kind not in ("module", "weapon_level", "weapon_switch")]
    offers = _roll_modules(state, rng, unlocked, SHOP_MODULES, [])
    weapon = _weapon_offer(state, rng)
    if weapon is not None:
        offers.append(weapon)
    for o in offers:
        _priced(o, shop.threat_mult)
    shop.offers = offers + [o for o, _ in keep]
    shop.sold = [False] * len(offers) + [s for _, s in keep]
    return True


# ---------------------------------------------------------------------- Kaufen


def _blocked(state: RunState, shop: Shop, i: int) -> Optional[str]:
    """Grund, warum Angebot i grundsätzlich nicht kaufbar ist, sonst None."""
    if not 0 <= i < len(shop.offers):
        return ""
    if shop.sold[i]:
        return "SOLD"
    offer = shop.offers[i]
    if offer.kind == "module" and offer.item_id in state.modules:
        return "OWNED"
    if offer.kind == "weapon_level" and state.weapon_level >= weapon_max_level(state.weapon_kind):
        return "MAX LEVEL"
    if offer.kind == "weapon_switch" and offer.weapon_kind == state.weapon_kind:
        return "OWNED"
    if offer.kind == "repair" and state.hp >= effective_max_hp(state):
        return "FULL HP"
    return None


def _hp_affordable(state: RunState, cost: int) -> bool:
    return run_value(state, "hp_payment", 0) > 0 and effective_hp(state) - hp_cost(cost) >= 1


def can_buy(state: RunState, shop: Shop, i: int) -> Tuple[bool, str]:
    """(True, "") mit Schrott bezahlbar, (True, "HP") nur per BLOOD CONTRACT, sonst (False, Grund)."""
    reason = _blocked(state, shop, i)
    if reason is not None:
        return False, reason
    cost = shop_price(state, shop, i)
    if state.scrap >= cost:
        return True, ""
    if _hp_affordable(state, cost):
        return True, "HP"
    return False, "NO SCRAP"


def buy(state: RunState, shop: Shop, i: int, pay_hp: bool = False) -> bool:
    """Angebot i kaufen. pay_hp zahlt den vollen Preis in HP (nur mit hp_payment, nie tödlich)."""
    if _blocked(state, shop, i) is not None:
        return False
    cost = shop_price(state, shop, i)
    if pay_hp:
        if not _hp_affordable(state, cost):
            return False
        state.hp = effective_hp(state) - hp_cost(cost)
    else:
        if state.scrap < cost:
            return False
        state.scrap -= cost
    apply_offer(state, shop.offers[i])
    shop.sold[i] = True
    return True
