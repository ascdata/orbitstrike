"""Gefechts-Anbindung: World aus RunState bauen, Ergebnis ernten und zurückschreiben."""
from __future__ import annotations

import pytest

from orbitstrike.input import InputState
from orbitstrike.run import combat
from orbitstrike.run import threat as T
from orbitstrike.run.encounters import Encounter, generate_encounter
from orbitstrike.run.ships import new_run
from orbitstrike.run.state import RunState


@pytest.fixture(autouse=True)
def home(monkeypatch, tmp_path):
    monkeypatch.setenv("ORBITSTRIKE_HOME", str(tmp_path))


def run_state(**kw) -> RunState:
    state = new_run(7, "starblade", kw.pop("threat", 0))
    state.position = "r0c1"
    for key, value in kw.items():
        setattr(state, key, value)
    return state


def encounter(state: RunState, kind: str = "combat") -> Encounter:
    return generate_encounter(state.seed, state.sector, state.position, kind, state.threat)


def test_build_world_applies_state_and_harvest_roundtrip():
    state = run_state(hp=6.0, max_hp=12.0, rockets=4, bombs=2, shield=1, weapon_kind="spread",
                      weapon_level=3, modules=["tungsten_tips"])
    world = combat.build_world(state, encounter(state))
    p = world.player
    assert (p.hp, p.max_hp, p.rockets, p.bombs, p.shield) == (6.0, 12.0, 4, 2, 1)
    assert p.weapon.kind == "spread" and p.weapon.level == 3
    assert world.scrap_drops is True
    assert [m.id for m in world.modules] == ["tungsten_tips"]
    # Schiffswerte (Basis-Krit, Tempo) stehen nur im Schiff, nicht im RunState
    assert world.stats.get("crit_chance") == pytest.approx(0.05)
    assert world.stats.get("pierce") == 1
    world.scrap = 17
    world.kills = 9
    world.elite_kills = 1
    world.frame = 321
    world.director.finished = True
    result = combat.harvest(world)
    assert result.won is True
    assert (result.hp, result.rockets, result.bombs, result.shield, result.scrap) == (6.0, 4, 2, 1, 17)
    assert (result.weapon_kind, result.weapon_level) == ("spread", 3)
    assert (result.kills, result.elites, result.frames) == (9, 1, 321)
    assert result.phoenix_used is False


def test_world_seed_depends_on_seed_sector_and_node():
    a = run_state()
    b = run_state()
    c = run_state(position="r0c2")
    assert combat.combat_seed(a) == combat.combat_seed(b)
    assert combat.combat_seed(a) != combat.combat_seed(c)
    wa = combat.build_world(a, encounter(a))
    wb = combat.build_world(b, encounter(b))
    assert wa.rng.random() == wb.rng.random()


def test_bonus_stats_damage_counts_but_max_hp_is_not_added_twice():
    state = run_state(bonus_stats={"damage": 0.08, "max_hp": 2.0}, max_hp=12.0, hp=12.0)
    world = combat.build_world(state, encounter(state))
    assert world.stats.get("damage") == pytest.approx(1.08)
    assert world.player.max_hp == 12.0


def test_glass_cannon_cuts_max_hp_in_combat_only():
    state = run_state(modules=["glass_cannon"], hp=10.0, max_hp=10.0)
    world = combat.build_world(state, encounter(state))
    assert world.player.max_hp == 6.0 and world.player.hp == 6.0
    assert state.max_hp == 10.0
    world.director.finished = True
    combat.apply_result(state, combat.harvest(world))
    assert state.max_hp == 10.0 and state.hp == 6.0


def test_phoenix_saves_only_once_per_run():
    state = run_state(modules=["phoenix_core"], phoenix_used=True)
    world = combat.build_world(state, encounter(state))
    assert not world.hooks.has("player_dying")
    fresh = run_state(modules=["phoenix_core"])
    world = combat.build_world(fresh, encounter(fresh))
    assert world.hooks.has("player_dying")
    p = world.player
    world.damage_player(p.hp + 5)
    assert not world.game_over and world.flags.get("phoenix_used")
    result = combat.harvest(world)
    assert result.phoenix_used is True
    combat.apply_result(fresh, result)
    assert fresh.phoenix_used is True
    again = combat.build_world(fresh, encounter(fresh))
    assert not again.hooks.has("player_dying")


def test_phoenix_used_persists():
    state = run_state(phoenix_used=True)
    data = state.to_dict()
    assert RunState.from_dict(data).phoenix_used is True
    world = combat.build_world(state, encounter(state))
    assert world.flags["phoenix_used_before"] is True
    assert combat.harvest(world).phoenix_used is True


def test_threat_applies_exactly_once():
    state = run_state(threat=5)
    world = combat.build_world(state, encounter(state))
    for _ in range(3):
        world.update(InputState())
    assert world.enemy_hp_mult == pytest.approx(T.enemy_hp_mult(5))
    assert world.enemy_bullet_speed == pytest.approx(T.enemy_bullet_speed(5))
    assert world.enemy_hp_mult == pytest.approx(1.15)


def test_fast_forward_mutator_survives_threat_values():
    state = run_state(threat=5)
    enc = encounter(state, "anomaly")
    enc.mutator = "fast_forward"
    world = combat.build_world(state, enc)
    world.update(InputState())
    assert world.enemy_bullet_speed == pytest.approx(1.15 * 1.25)
    assert world.enemy_tempo == pytest.approx(1.25)


def test_lost_combat_and_counters():
    state = run_state(hp=3.0)
    world = combat.build_world(state, encounter(state))
    world.kills = 4
    world.frame = 100
    world.player.invuln = 0
    world.damage_player(50)
    assert world.game_over
    result = combat.harvest(world)
    assert result.won is False and result.hp == 0
    combat.apply_result(state, result)
    assert state.hp == 0
    assert state.counters["kills"] == 4 and state.counters["frames"] == 100
    assert state.counters["combats"] == 0


def test_apply_result_win_books_scrap_bonus_and_combat_end_modules():
    state = run_state(hp=5.0, max_hp=10.0, scrap=100, modules=["repair_bot", "compound_interest"])
    world = combat.build_world(state, encounter(state))
    world.scrap = 12
    world.director.finished = True
    result = combat.harvest(world)
    combat.apply_result(state, result)
    bonus = combat.clear_bonus(state)
    assert 15 <= bonus <= 25
    before_interest = 100 + 12 + bonus
    interest = min(25, int(before_interest * 0.1))
    assert state.scrap == before_interest + interest
    assert state.counters["scrap_earned"] == 12 + bonus + interest
    assert state.hp == 6.0   # REPAIR BOT
    assert state.counters["combats"] == 1


def test_seen_enemies_and_bosses_are_tracked():
    state = run_state()
    world = combat.build_world(state, encounter(state))
    from orbitstrike.bosses import create_boss_by_id
    from orbitstrike.enemies import Drifter

    world.add_enemy(Drifter(100, 50))
    world.add_enemy(create_boss_by_id("phantom", extra_phase=True))
    world.update(InputState())
    result = combat.harvest(world)
    assert "drifter" in result.enemies
    assert result.bosses == ["phantom"]
    combat.apply_result(state, result)
    assert "drifter" in state.seen_enemies and state.seen_bosses == ["phantom"]


def test_lift_darkness_removes_overlay():
    state = run_state()
    enc = encounter(state, "anomaly")
    enc.mutator = "darkness"
    world = combat.build_world(state, enc)
    world.update(InputState())
    assert world.flags.get("darkness")
    combat.lift_darkness(world)
    assert "darkness" not in world.flags
    assert world.director.encounter.mutator is None
