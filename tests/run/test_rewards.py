"""Draft: Seltenheiten, Besitz, Pity, LUCKY STAR, Werte-Angebote."""
from __future__ import annotations

from collections import Counter

import pytest

from orbitstrike.run import items, rewards, synergies
from orbitstrike.run.items import ItemDef, Module
from orbitstrike.run.rewards import (
    RARITY_WEIGHTS,
    STAT_OFFERS,
    Offer,
    apply_offer,
    roll_draft,
    run_value,
    skip_draft,
)
from orbitstrike.run.rng import rng_for
from orbitstrike.run.state import RunState


def _plain() -> Module:
    return Module()


class _Lucky(Module):
    run_effects = {"draft_size": 1}


@pytest.fixture
def fake_items(monkeypatch):
    """Eigene Test-Registry: je Seltenheit 4 Module plus LUCKY STAR. Unabhängig von Task 6."""
    monkeypatch.setattr(items, "_REGISTRY", {})
    ids = []
    for rarity in items.RARITIES:
        for i in range(4):
            item_id = f"t8_{rarity}_{i}"
            items.register(ItemDef(item_id, item_id.upper(), "TEST", rarity, ("heat",), _plain))
            ids.append(item_id)
    items.register(ItemDef("lucky_star", "LUCKY STAR", "4 OPTIONS", "epic", (), _Lucky))
    return set(ids)


def _state(**kw) -> RunState:
    return RunState(seed=kw.pop("seed", 1), ship_id="starblade", **kw)


def test_constants():
    assert RARITY_WEIGHTS == {"common": 60, "rare": 30, "epic": 9, "legendary": 1}
    assert STAT_OFFERS == (("max_hp", 2), ("rockets", 3), ("bombs", 1), ("damage", 0.08))


def test_draft_never_offers_owned_and_respects_size(fake_items):
    owned = sorted(fake_items)[:6]
    for seed in range(60):
        s = _state(seed=seed, modules=list(owned))
        offers = roll_draft(s, rng_for(seed, "draft"), "combat", fake_items)
        assert len(offers) == 3
        mods = [o.item_id for o in offers if o.kind == "module"]
        assert not set(mods) & set(owned)
        assert len(mods) == len(set(mods))
        assert len(mods) >= 2
        for o in offers:
            assert o.kind in ("module", "weapon_level", "weapon_switch", "stat")


def test_draft_respects_unlocked(fake_items):
    unlocked = {"t8_common_0", "t8_rare_1", "t8_epic_2"}
    for seed in range(30):
        offers = roll_draft(_state(seed=seed), rng_for(seed, "d"), "combat", unlocked)
        assert {o.item_id for o in offers if o.kind == "module"} <= unlocked


def test_draft_falls_back_to_stats_without_modules(fake_items):
    offers = roll_draft(_state(), rng_for(1, "d"), "combat", set())
    assert len(offers) == 3
    assert all(o.kind != "module" for o in offers)
    assert sum(o.kind == "stat" for o in offers) >= 2


def test_boss_draft_is_epic_plus(fake_items):
    for seed in range(50):
        offers = roll_draft(_state(seed=seed), rng_for(seed, "b"), "boss", fake_items)
        mods = [o for o in offers if o.kind == "module"]
        assert mods and all(o.rarity in ("epic", "legendary") for o in mods)


def test_treasure_is_rare_plus_and_modules_only(fake_items):
    for seed in range(50):
        offers = roll_draft(_state(seed=seed), rng_for(seed, "t"), "treasure", fake_items)
        assert all(o.kind == "module" for o in offers)
        assert all(o.rarity != "common" for o in offers)


def test_elite_shifts_rarity_up(fake_items):
    def rarities(source):
        c = Counter()
        for seed in range(300):
            s = _state(seed=seed)
            for o in roll_draft(s, rng_for(seed, source), source, fake_items):
                if o.kind == "module":
                    c[o.rarity] += 1
        return c

    combat, elite = rarities("combat"), rarities("elite")
    assert elite["common"] == 0
    assert combat["common"] > 0
    assert elite["epic"] + elite["legendary"] > combat["epic"] + combat["legendary"]


def test_pity_guarantees_rare_after_four(fake_items):
    only_common = {i for i in fake_items if "common" in i} | {"t8_rare_0"}
    for seed in range(40):
        s = _state(seed=seed, draft_pity=4)
        offers = roll_draft(s, rng_for(seed, "p"), "combat", only_common)
        assert any(o.rarity != "common" for o in offers if o.kind == "module")
        assert s.draft_pity == 0


def test_pity_counts_up_without_rare(fake_items):
    commons = {i for i in fake_items if "common" in i}
    s = _state()
    for n in range(1, 4):
        roll_draft(s, rng_for(1, "p", n), "combat", commons)
        assert s.draft_pity == n


def test_lucky_star_adds_option(fake_items):
    s = _state(modules=["lucky_star"])
    offers = roll_draft(s, rng_for(1, "l"), "combat", fake_items)
    assert len(offers) == 4
    assert roll_draft(_state(modules=["lucky_star"]), rng_for(1, "l"), "boss", fake_items).__len__() == 4


def test_run_value_combines_synergies(fake_items, monkeypatch):
    monkeypatch.setattr(synergies, "run_effects", lambda ids: {"draft_size": 1, "shop_mult": 0.8})
    s = _state(modules=["lucky_star"])
    assert run_value(s, "draft_size", 0) == 2
    assert run_value(s, "shop_mult", 1.0) == pytest.approx(0.8)
    assert run_value(s, "hp_payment", 0) == 0
    assert len(roll_draft(s, rng_for(1, "x"), "combat", fake_items)) == 5


def test_draft_is_deterministic(fake_items):
    a = roll_draft(_state(), rng_for(5, "d"), "combat", fake_items)
    b = roll_draft(_state(), rng_for(5, "d"), "combat", fake_items)
    assert a == b


def test_weapon_offers_respect_max_level(fake_items):
    from orbitstrike.weapons import make_weapon
    top = make_weapon("blaster").max_level
    for seed in range(40):
        s = _state(seed=seed, weapon_level=top)
        offers = roll_draft(s, rng_for(seed, "w"), "combat", fake_items)
        assert all(o.kind != "weapon_level" for o in offers)
        for o in offers:
            if o.kind == "weapon_switch":
                assert o.weapon_kind != "blaster"


def test_apply_offer_kinds():
    s = _state(hp=5, max_hp=10, rockets=1, bombs=0)
    apply_offer(s, Offer("module", "X", "", item_id="t8_x"))
    assert s.modules == ["t8_x"]
    apply_offer(s, Offer("module", "X", "", item_id="t8_x"))
    assert s.modules == ["t8_x"]
    apply_offer(s, Offer("weapon_level", "L", "", weapon_kind="blaster"))
    assert s.weapon_level == 2
    apply_offer(s, Offer("weapon_switch", "S", "", weapon_kind="spread"))
    assert s.weapon_kind == "spread" and s.weapon_level == 2
    apply_offer(s, Offer("stat", "HP", "", stat=("max_hp", 2)))
    assert s.max_hp == 12 and s.hp == 7 and s.bonus_stats["max_hp"] == 2
    apply_offer(s, Offer("stat", "R", "", stat=("rockets", 3)))
    apply_offer(s, Offer("stat", "B", "", stat=("bombs", 1)))
    apply_offer(s, Offer("stat", "D", "", stat=("damage", 0.08)))
    apply_offer(s, Offer("stat", "D", "", stat=("damage", 0.08)))
    assert s.rockets == 4 and s.bombs == 1
    assert s.bonus_stats["damage"] == pytest.approx(0.16)
    apply_offer(s, Offer("repair", "R", ""))
    assert s.hp == 10
    apply_offer(s, Offer("rockets", "R", ""))
    apply_offer(s, Offer("bomb", "B", ""))
    assert s.rockets == 7 and s.bombs == 2


def test_apply_weapon_level_clamps():
    from orbitstrike.weapons import make_weapon
    top = make_weapon("swarm").max_level
    s = _state(weapon_kind="swarm", weapon_level=top)
    apply_offer(s, Offer("weapon_level", "L", "", weapon_kind="swarm"))
    assert s.weapon_level == top
    s = _state(weapon_kind="spread", weapon_level=5)
    apply_offer(s, Offer("weapon_switch", "S", "", weapon_kind="swarm"))
    assert s.weapon_level == top


def test_skip_draft_gives_scrap():
    s = _state(scrap=3)
    skip_draft(s)
    assert s.scrap == 13 and s.counters["scrap_earned"] == 10


def test_offer_texts_fit(fake_items):
    for seed in range(30):
        for src in rewards.SOURCES:
            for o in roll_draft(_state(seed=seed), rng_for(seed, src), src, fake_items):
                assert o.label == o.label.upper() and len(o.label) <= 24


def test_weapon_switch_text_names_level_cap(monkeypatch):
    from orbitstrike.weapons import make_weapon
    monkeypatch.setattr(rewards, "weapon_kinds", lambda: ("spread", "swarm"))
    top = make_weapon("swarm").max_level
    s = _state(weapon_kind="spread", weapon_level=top + 1)
    offer = rewards.weapon_switch_offer(s, rng_for(1, "w"))
    assert offer.desc == f"NEW WEAPON, LEVEL CAPPED AT {top}" and len(offer.desc) <= 40
    s.weapon_level = top
    assert rewards.weapon_switch_offer(s, rng_for(1, "w")).desc == "NEW WEAPON, SAME LEVEL"
