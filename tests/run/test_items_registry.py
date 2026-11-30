"""Modul-Registry, Beispielmodule, Synergie-Stub und Loadout."""
from __future__ import annotations

import pytest

from orbitstrike.run import items, synergies
from orbitstrike.run.items import RARITIES, TAGS, ItemDef, Module, all_items, get_item, make_module, register, run_effect
from orbitstrike.run.loadout import apply_loadout
from orbitstrike.world import World


def test_constants():
    assert RARITIES == ("common", "rare", "epic", "legendary")
    assert TAGS == ("heat", "kinetic", "rocket", "drone", "shield", "volt", "cryo", "scrap")


def test_example_modules_registered():
    hs, tt = get_item("heat_sink"), get_item("tungsten_tips")
    assert hs.rarity == "common" and hs.tags == ("heat",)
    assert tt.rarity == "common" and tt.tags == ("kinetic",)
    assert {"heat_sink", "tungsten_tips"} <= {d.id for d in all_items()}


def test_example_module_effects():
    w = World(seed=1)
    mods = apply_loadout(w, {}, ["heat_sink", "tungsten_tips"])
    assert [m.id for m in mods] == ["heat_sink", "tungsten_tips"]
    assert w.stats.get("heat_gen") == pytest.approx(0.8)
    assert w.stats.get("pierce") == 1
    assert w.modules == mods


def test_registry_rejects_duplicates_and_loadout_skips_unknown():
    with pytest.raises(ValueError):
        register(get_item("heat_sink"))
    with pytest.raises(KeyError):
        get_item("gone")
    w = World(seed=1)
    mods = apply_loadout(w, {"move_speed": 1.1}, ["gone", "heat_sink"])
    assert [m.id for m in mods] == ["heat_sink"]
    assert w.stats.get("move_speed") == 1.1


def test_register_and_run_effect(monkeypatch):
    monkeypatch.setattr(items, "_REGISTRY", dict(items._REGISTRY))

    class Lucky(Module):
        run_effects = {"draft_size": 1, "shop_mult": 0.8, "hp_payment": 1}

    for i in range(2):
        register(ItemDef(f"lucky{i}", f"LUCKY {i}", "TEST", "epic", (), Lucky))
    assert make_module("lucky0").id == "lucky0"
    ids = ["lucky0", "lucky1", "heat_sink", "gone"]
    assert run_effect(ids, "draft_size", 0) == 2
    assert run_effect(ids, "shop_mult", 1.0) == pytest.approx(0.64)
    assert run_effect(ids, "hp_payment", 0) == 1
    assert run_effect(["heat_sink"], "hp_payment", 0) == 0


def test_register_validates():
    with pytest.raises(ValueError):
        register(ItemDef("bad_rarity", "X", "", "mythic", (), Module))
    with pytest.raises(ValueError):
        register(ItemDef("bad_tag", "X", "", "rare", ("fire",), Module))


def test_module_attach_removable_by_source():
    w = World(seed=1)
    m = make_module("heat_sink")
    m.attach(w)
    assert w.stats.get("heat_gen") == pytest.approx(0.8)
    w.stats.remove_source("heat_sink")
    assert w.stats.get("heat_gen") == 1.0


def test_synergy_stub():
    assert synergies.tag_counts(["heat_sink", "tungsten_tips", "gone"]) == {"heat": 1, "kinetic": 1}
    assert synergies.active_synergies(["heat_sink"]) == []
    assert synergies.SYNERGY_THRESHOLD == 3
    assert synergies.run_effects(["heat_sink"]) == {}
    synergies.attach_synergies(World(seed=1), ["heat_sink"])


def test_apply_loadout_twice_does_not_double_hooks():
    from orbitstrike.run.loadout import apply_loadout
    from orbitstrike.world import World

    w = World(seed=1)
    apply_loadout(w, {}, ["heat_sink", "tungsten_tips"])
    before = {name: len(fns) for name, fns in w.hooks._hooks.items()} if hasattr(w.hooks, "_hooks") else None
    apply_loadout(w, {}, ["heat_sink", "tungsten_tips"])
    after = {name: len(fns) for name, fns in w.hooks._hooks.items()} if hasattr(w.hooks, "_hooks") else None
    assert before == after
    assert w.stats.get("pierce") == 1
