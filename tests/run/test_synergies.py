"""Synergien: Erkennung ab drei Modulen eines Tags, Wirkungen und run_effects."""
from __future__ import annotations

import pytest

from orbitstrike import config as C
from orbitstrike.input import InputState
from orbitstrike.run import synergies
from orbitstrike.run.loadout import apply_loadout
from orbitstrike.run.modules import cryo
from orbitstrike.run.synergies import SYNERGY_THRESHOLD, active_synergies, run_effects

from .test_modules import _ring, arena, dummy, events, hit

HEAT3 = ["heat_sink", "coolant_loop", "thermal_core"]


def test_synergy_activates_at_three_and_emits():
    assert SYNERGY_THRESHOLD == 3
    assert active_synergies(["heat_sink", "coolant_loop"]) == []
    assert active_synergies(["heat_sink", "coolant_loop", "thermal_core"]) == ["heat"]
    w = arena(HEAT3 + ["arc_emitter"])
    w.hooks.call("combat_start", w)
    assert [d["tag"] for d in events(w, "synergy")] == ["heat"]


def test_synergy_hooks_use_syn_source():
    w = arena(["ammo_printer", "kill_reload", "payload_plus"])
    sources = {s for entries in w.hooks._hooks.values() for s, _ in entries}
    assert "syn_rocket" in sources


def test_heat_synergy_limits_overheat_lock_and_is_removed_again():
    w = arena(HEAT3)
    assert w.flags["overheat_lock"] == C.FPS
    apply_loadout(w, {}, ["heat_sink"])
    assert "overheat_lock" not in w.flags


def test_overheat_lock_from_elsewhere_survives_loadout():
    w = arena([])
    w.flags["overheat_lock"] = 10
    apply_loadout(w, {}, ["heat_sink"])
    assert w.flags["overheat_lock"] == 10


def test_attach_synergies_twice_leaves_no_orphan_drone():
    w = arena(["wingman", "orbit_saw", "interceptor"])
    synergies.attach_synergies(w, [m.id for m in w.modules])
    assert len(w.allies) == 4
    w.update(InputState(fire=True))
    assert len([b for b in w.player_bullets if b.source == "drone"]) == 2


def test_kinetic_synergy_pierce():
    assert arena(["targeting_lens", "hollow_point", "rail_accelerator"]).stats.get("pierce") == 1
    assert arena(["tungsten_tips", "hollow_point", "rail_accelerator"]).stats.get("pierce") == 2


def test_rocket_synergy_rocket_every_25_kills():
    w = arena(["ammo_printer", "payload_plus", "micro_missiles"])
    start = w.player.rockets
    for _ in range(24):
        hit(w, dummy(w, hp=1), 5.0)
    assert w.player.rockets == start
    hit(w, dummy(w, hp=1), 5.0)
    assert w.player.rockets == start + 1


def test_drone_synergy_extra_wingman():
    w = arena(["wingman", "orbit_saw", "interceptor"])
    assert len(w.allies) == 4
    w.update(InputState(fire=True))
    assert len([b for b in w.player_bullets if b.source == "drone"]) == 2


def test_shield_synergy_recharge_every_15_seconds():
    w = arena(["capacitor", "reflector", "graze_core"])
    for _ in range(15 * C.FPS):
        w.update(InputState())
    assert w.player.shield == 1


def test_volt_synergy_two_more_targets():
    w = arena(["static_build", "arc_emitter", "tesla_hull"])
    es = _ring(w, 8)
    for _ in range(10):
        hit(w, es[0], 1.0, source="drone")  # Drohnentreffer zählen für STATIC BUILD
    assert len([e for e in es[1:] if e.hp < 100]) >= 5


def test_cryo_synergy_third_slow_freezes():
    w = arena(["cryo_rounds", "shatter", "frost_wake"])
    e = dummy(w)
    cryo.slow(w, e, 60)
    cryo.slow(w, e, 60)
    assert "freeze" not in e.status
    cryo.slow(w, e, 60)
    assert e.status.get("freeze") == pytest.approx(45)
    w2 = arena(["cryo_rounds"])
    e2 = dummy(w2)
    for _ in range(3):
        cryo.slow(w2, e2, 60)
    assert "freeze" not in e2.status


def test_scrap_synergy_run_effect_shop_discount():
    four = ["salvage_magnet", "bounty_chip", "compound_interest", "blood_contract"]
    assert run_effects(four) == {"shop_mult": 0.8}
    assert run_effects(four[:2]) == {}
    assert run_effects(HEAT3) == {}


def test_attach_synergies_is_idempotent_via_loadout():
    w = arena(["wingman", "orbit_saw", "interceptor"])
    apply_loadout(w, {}, ["wingman", "orbit_saw", "interceptor"])
    assert len(w.allies) == 4
    assert synergies.active_synergies([m.id for m in w.modules]) == ["drone"]
