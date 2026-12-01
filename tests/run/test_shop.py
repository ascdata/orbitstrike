"""Shop: Angebote, Preise, Reroll, Kauf mit Schrott und BLOOD CONTRACT."""
from __future__ import annotations

import pytest

from orbitstrike.run import items, synergies
from orbitstrike.run.items import ItemDef, Module
from orbitstrike.run.rewards import Offer
from orbitstrike.run.rng import rng_for
from orbitstrike.run.shop import (
    PRICES,
    Shop,
    buy,
    can_buy,
    generate_shop,
    price,
    reroll,
    reroll_cost,
    shop_price,
)
from orbitstrike.run.state import RunState


def _plain() -> Module:
    return Module()


class _Blood(Module):
    run_effects = {"hp_payment": 1}


@pytest.fixture
def fake_items(monkeypatch):
    """Eigene Test-Registry, unabhängig von den echten Modulen aus Task 6."""
    monkeypatch.setattr(items, "_REGISTRY", {})
    ids = []
    for rarity in items.RARITIES:
        for i in range(4):
            item_id = f"t8_{rarity}_{i}"
            items.register(ItemDef(item_id, item_id.upper(), "TEST", rarity, ("kinetic",), _plain))
            ids.append(item_id)
    items.register(ItemDef("blood_contract", "BLOOD CONTRACT", "PAY WITH HP", "epic", ("scrap",), _Blood))
    items.register(ItemDef("hollow_point", "HOLLOW POINT", "CRIT +100%", "rare", ("kinetic",), _plain))
    return set(ids)


def _state(**kw) -> RunState:
    return RunState(seed=kw.pop("seed", 1), ship_id="starblade", **kw)


def test_generate_shop_layout(fake_items):
    for seed in range(20):
        s = _state(seed=seed, modules=["t8_common_0"])
        shop = generate_shop(s, rng_for(seed, "shop"), fake_items)
        kinds = [o.kind for o in shop.offers]
        assert kinds[:3] == ["module"] * 3
        assert kinds[3] in ("weapon_level", "weapon_switch")
        assert kinds[4:] == ["repair", "rockets", "bomb"]
        ids = [o.item_id for o in shop.offers[:3]]
        assert len(set(ids)) == 3 and "t8_common_0" not in ids
        assert shop.sold == [False] * len(shop.offers) and shop.rerolls == 0


def test_shop_prices_and_reroll_cost_progression(fake_items, monkeypatch):
    assert PRICES == {"common": 40, "rare": 70, "epic": 110, "legendary": 160}
    s = _state()
    for rarity, base in PRICES.items():
        assert price(s, Offer("module", "X", "", rarity, item_id="x")) == base
    assert price(s, Offer("module", "X", "", "rare", item_id="x"), threat_mult=1.25) == 88
    shop = generate_shop(s, rng_for(1, "shop"), fake_items, threat_mult=1.25)
    mod = shop.offers[0]
    assert price(s, mod) == round(PRICES[mod.rarity] * 1.25)
    # SCRAP-Synergie: Shop -20 %
    monkeypatch.setattr(synergies, "run_effects", lambda ids: {"shop_mult": 0.8})
    assert price(s, Offer("module", "X", "", "epic", item_id="x")) == 88
    # Reroll 15, dann jeweils +10
    shop = Shop(offers=[], sold=[])
    assert [reroll_cost(Shop([], [], rerolls=n)) for n in range(4)] == [15, 25, 35, 45]
    assert reroll_cost(shop) == 15


def test_reroll_spends_scrap_and_replaces_modules(fake_items):
    s = _state(scrap=30)
    shop = generate_shop(s, rng_for(1, "shop"), fake_items)
    services = shop.offers[4:]
    assert reroll(s, shop, rng_for(1, "reroll", 1), fake_items)
    assert s.scrap == 15 and shop.rerolls == 1
    assert shop.offers[4:] == services
    assert [o.kind for o in shop.offers[:3]] == ["module"] * 3
    assert not reroll(s, shop, rng_for(1, "reroll", 2), fake_items)   # zweiter kostet 25
    assert s.scrap == 15 and shop.rerolls == 1


def test_reroll_exact_scrap(fake_items):
    s = _state(scrap=25)
    shop = generate_shop(s, rng_for(2, "shop"), fake_items)
    shop.rerolls = 1
    assert reroll(s, shop, rng_for(2, "r"), fake_items)
    assert s.scrap == 0 and shop.rerolls == 2


def test_buy_with_scrap(fake_items):
    s = _state(scrap=100)
    shop = Shop(offers=[Offer("module", "X", "", "rare", item_id="hollow_point")], sold=[False])
    assert can_buy(s, shop, 0) == (True, "")
    assert buy(s, shop, 0)
    assert s.scrap == 30 and s.modules == ["hollow_point"] and shop.sold == [True]
    assert can_buy(s, shop, 0) == (False, "SOLD")
    assert not buy(s, shop, 0)


def test_can_buy_reasons(fake_items):
    s = _state(scrap=10, modules=["hollow_point"], hp=10, max_hp=10, weapon_kind="swarm", weapon_level=4)
    shop = Shop(offers=[
        Offer("module", "X", "", "rare", item_id="hollow_point"),
        Offer("module", "Y", "", "common", item_id="t8_common_1"),
        Offer("repair", "R", ""),
        Offer("weapon_level", "W", "", weapon_kind="swarm"),
    ], sold=[False] * 4)
    assert can_buy(s, shop, 0) == (False, "OWNED")
    assert can_buy(s, shop, 1) == (False, "NO SCRAP")
    assert can_buy(s, shop, 2) == (False, "FULL HP")
    assert can_buy(s, shop, 3) == (False, "MAX LEVEL")
    assert not buy(s, shop, 1) and s.scrap == 10


def test_blood_contract_never_kills(fake_items):
    s = RunState(seed=1, ship_id="starblade", modules=["blood_contract"], hp=2, scrap=0)
    shop = Shop(offers=[Offer("module", "X", "", "epic", item_id="hollow_point")], sold=[False])
    assert not buy(s, shop, 0, pay_hp=True) and s.hp == 2
    assert s.modules == ["blood_contract"] and shop.sold == [False]
    assert can_buy(s, shop, 0)[0] is False
    # genau bis 1 HP ist erlaubt: EPIC 110 Schrott = 6 HP (aufgerundet)
    s.hp = 7
    assert can_buy(s, shop, 0) == (True, "HP")
    assert buy(s, shop, 0, pay_hp=True)
    assert s.hp == 1 and s.scrap == 0 and "hollow_point" in s.modules
    # bei 1 HP ist auch der billigste Kauf unmöglich
    shop2 = Shop(offers=[Offer("rockets", "R", "", price=1)], sold=[False])
    assert not buy(s, shop2, 0, pay_hp=True) and s.hp == 1


def test_pay_hp_needs_blood_contract(fake_items):
    s = _state(hp=10, max_hp=10, scrap=0)
    shop = Shop(offers=[Offer("module", "X", "", "common", item_id="t8_common_0")], sold=[False])
    assert not buy(s, shop, 0, pay_hp=True) and s.hp == 10


def test_buy_services(fake_items):
    s = _state(scrap=500, hp=4, max_hp=10, rockets=0, bombs=0)
    shop = generate_shop(s, rng_for(3, "shop"), fake_items)
    for i in range(len(shop.offers)):
        assert buy(s, shop, i), i
    assert s.hp == 7 and s.rockets == 3 and s.bombs == 1
    assert len(s.modules) == 3 and all(shop.sold)


def test_buy_rejects_bad_index(fake_items):
    s = _state(scrap=100)
    shop = Shop(offers=[], sold=[])
    assert can_buy(s, shop, 0) == (False, "")
    assert not buy(s, shop, 3)


def test_shop_price_counts_threat_once(fake_items, monkeypatch):
    s = _state(scrap=1000)
    shop = generate_shop(s, rng_for(1, "shop"), fake_items, threat_mult=1.25)
    mod = shop.offers[0]
    assert shop_price(s, shop, 0) == round(PRICES[mod.rarity] * 1.25)
    monkeypatch.setattr(synergies, "run_effects", lambda ids: {"shop_mult": 0.8})
    expected = shop_price(s, shop, 0)
    assert expected == max(1, round(round(PRICES[mod.rarity] * 1.25) * 0.8))
    assert buy(s, shop, 0)
    assert s.scrap == 1000 - expected


def test_reroll_refuses_when_nothing_to_roll(fake_items, monkeypatch):
    """Keine Modulkandidaten, Waffe am Maximum, keine andere Waffe: Reroll kassiert nicht."""
    from orbitstrike.run import rewards
    from orbitstrike.weapons import make_weapon
    monkeypatch.setattr(rewards, "weapon_kinds", lambda: ("blaster",))
    top = make_weapon("blaster").max_level
    s = _state(scrap=100, modules=sorted(fake_items), weapon_level=top)
    shop = generate_shop(s, rng_for(1, "shop"), fake_items)
    assert not reroll(s, shop, rng_for(1, "r"), fake_items)
    assert s.scrap == 100 and shop.rerolls == 0
    s.weapon_level = top - 1
    assert reroll(s, shop, rng_for(1, "r"), fake_items)
    assert s.scrap == 85
