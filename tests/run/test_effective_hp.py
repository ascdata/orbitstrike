"""GLASS CANNON: effektive Max-HP für Anzeige und Reparaturen, state.max_hp bleibt ungekürzt."""
from __future__ import annotations

import random

from orbitstrike.run import events as E
from orbitstrike.run import shop as S
from orbitstrike.run.dock import apply_dock
from orbitstrike.run.rewards import Offer, apply_offer
from orbitstrike.run.state import RunState, effective_hp, effective_max_hp, glass_max_hp, heal


def _glass(hp: float, max_hp: float = 10) -> RunState:
    return RunState(seed=1, ship_id="starblade", hp=hp, max_hp=max_hp, modules=["glass_cannon"])


def test_effective_max_hp_with_and_without_glass():
    s = _glass(4)
    assert effective_max_hp(s) == 6
    assert s.max_hp == 10
    s.modules = []
    assert effective_max_hp(s) == 10
    assert glass_max_hp(1) == 1
    assert glass_max_hp(13) == 8


def test_effective_hp_display_never_above_limit():
    assert effective_hp(_glass(9)) == 6
    assert effective_hp(_glass(3)) == 3


def test_heal_stops_at_effective_limit_and_never_lowers():
    s = _glass(5)
    heal(s, 4)
    assert s.hp == 6
    s = _glass(9)       # GLASS CANNON gerade erst genommen: nichts wegnehmen
    heal(s, 2)
    assert s.hp == 9


def test_repairs_capped_in_dock_shop_and_event():
    s = _glass(2)
    apply_dock(s, "repair")
    assert s.hp == 6
    s = _glass(5)
    apply_offer(s, Offer("repair", "REPAIR", "", stat=("hp", 3)))
    assert s.hp == 6
    s = _glass(4)
    mirror = next(e for e in E.EVENTS if e.id == "mirror_ship")
    E.resolve_choice(s, mirror.choices[2], random.Random(1))
    assert s.hp == 6


def test_shop_repair_blocked_at_effective_full_hp():
    s = _glass(6)
    shop = S.Shop(offers=[Offer("repair", "REPAIR", "", stat=("hp", 3), price=30)], sold=[False])
    s.scrap = 100
    assert S.can_buy(s, shop, 0) == (False, "FULL HP")


def test_repair_bot_heals_only_to_effective_limit():
    from orbitstrike.run.items import make_module

    s = _glass(6)
    s.modules.append("repair_bot")
    make_module("repair_bot").on_combat_end(s)
    assert s.hp == 6
    s.hp = 4
    make_module("repair_bot").on_combat_end(s)
    assert s.hp == 5


def test_raise_max_hp_in_event_capped_at_effective_limit():
    s = _glass(6)
    s.scrap = 50
    refugees = next(e for e in E.EVENTS if e.id == "refugee_ship")
    E.resolve_choice(s, refugees.choices[0], random.Random(1))
    assert s.max_hp == 12                     # ungekürzt
    assert s.hp == effective_max_hp(s) == 7   # 12 * 0.6 = 7.2, gerundet 7


def test_stat_max_hp_offer_capped_at_effective_limit():
    s = _glass(6)
    apply_offer(s, Offer("stat", "+2 MAX HP", "", stat=("max_hp", 2)))
    assert s.max_hp == 12 and s.hp == 7
    s = RunState(seed=1, ship_id="starblade", hp=10, max_hp=10)
    apply_offer(s, Offer("stat", "+2 MAX HP", "", stat=("max_hp", 2)))
    assert s.hp == 12


def test_taking_glass_cannon_caps_hp():
    s = RunState(seed=1, ship_id="starblade", hp=10, max_hp=10)
    apply_offer(s, Offer("module", "GLASS CANNON", "", "rare", item_id="glass_cannon"))
    assert s.modules == ["glass_cannon"]
    assert s.hp == 6 and s.max_hp == 10


def test_hp_prices_use_effective_hp():
    # Altstand mit HP über der Grenze: HP-Preise rechnen trotzdem ab den effektiven 6 HP
    s = _glass(10)
    ride = next(e for e in E.EVENTS if e.id == "solar_flare").choices[0]   # 3 HP
    assert ride.available(s)
    E.resolve_choice(s, ride, random.Random(1))
    assert s.hp == 3
    s = _glass(10)
    s.modules.append("blood_contract")
    shop = S.Shop(offers=[Offer("bomb", "1 BOMB", "", stat=("bombs", 1), price=120)], sold=[False])
    assert S.can_buy(s, shop, 0) == (False, "NO SCRAP")   # 6 HP Preis bei effektiv 6 HP
    shop.offers[0].price = 40                               # 2 HP
    assert S.buy(s, shop, 0, pay_hp=True)
    assert s.hp == 4
