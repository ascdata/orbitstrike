from __future__ import annotations

import math

import pytest

from orbitstrike import bosses
from orbitstrike.bosses import BOSS_COUNT, BULLET_MAX_SPEED, BossPart, PhaseBoss, create_boss
from orbitstrike.input import InputState
from orbitstrike.world import World

ALL = list(range(BOSS_COUNT))


def arena(index: int, seed: int = 7):
    """World ohne Director-Spawns mit genau einem Boss."""
    w = World(seed=seed)
    w.director.update = lambda world: None
    boss = create_boss(index)
    w.add_enemy(boss)
    return w, boss


def run(w: World, frames: int, inp: InputState | None = None) -> None:
    inp = inp or InputState()
    for _ in range(frames):
        w.player.invuln = 5  # Spieler überlebt, damit der Kampf weiterläuft
        w.update(inp)


def wait_entered(w: World, boss) -> None:
    for _ in range(400):
        if not boss.entering:
            return
        run(w, 1)
    raise AssertionError("Boss bleibt im Einflug hängen")


def kill_parts(w: World, boss) -> None:
    for _ in range(50):
        parts = [e for e in w.enemies if isinstance(e, BossPart) and e.alive]
        if not parts:
            return
        for p in parts:
            w.damage_enemy(p, 999)
        run(w, 1)


def test_boss_count_and_variety():
    assert BOSS_COUNT >= 5
    assert len({type(create_boss(i)) for i in ALL}) == BOSS_COUNT
    for i in ALL:
        b = create_boss(i)
        assert b.is_boss and isinstance(b, PhaseBoss)
        assert 2 <= b.phase_count <= 3
        assert b.title and b.max_hp > 0 and b.hp == b.max_hp


def test_later_bosses_are_harder():
    assert create_boss(BOSS_COUNT - 1).max_hp > create_boss(0).max_hp * 2
    assert create_boss(BOSS_COUNT).max_hp > create_boss(0).max_hp
    assert create_boss(BOSS_COUNT).hp == create_boss(BOSS_COUNT).max_hp


@pytest.mark.parametrize("index", ALL)
def test_boss_runs_headless(index):
    w, boss = arena(index)
    for f in range(900):
        x = 240 + math.sin(f / 40) * 180
        run(w, 1, InputState(mouse_x=x, mouse_y=290, fire=True))
        for b in w.enemy_bullets:
            assert math.hypot(b.vx, b.vy) <= BULLET_MAX_SPEED + 1e-6
    assert w.frame == 900


@pytest.mark.parametrize("index", ALL)
def test_invulnerable_while_entering(index):
    w, boss = arena(index)
    run(w, 1)
    assert boss.entering
    w.damage_enemy(boss, 50)
    for p in [e for e in w.enemies if isinstance(e, BossPart)]:
        w.damage_enemy(p, 50)
        assert p.alive and p.hp == p.max_hp
    assert boss.alive and boss.hp == boss.max_hp


@pytest.mark.parametrize("index", ALL)
def test_phases_death_and_cleanup(index):
    w, boss = arena(index)
    run(w, 1)
    wait_entered(w, boss)
    run(w, 120)  # Teile wie Drohnen erscheinen lassen
    kill_parts(w, boss)
    phases = []
    step = boss.max_hp * 0.04
    for _ in range(200):
        if not boss.alive:
            break
        w.damage_enemy(boss, step)
        for _ in range(2):
            run(w, 1)
            phases += [d["phase"] for name, d in w.events if name == "boss_phase"]
    assert not boss.alive
    assert phases == list(range(2, boss.phase_count + 1))
    run(w, 1)
    assert w.boss is None
    assert not [e for e in w.enemies if isinstance(e, BossPart)]


def test_fortress_core_shielded_until_turrets_die():
    idx = [i for i in ALL if isinstance(create_boss(i), bosses.Fortress)][0]
    w, boss = arena(idx)
    run(w, 1)
    wait_entered(w, boss)
    turrets = [e for e in w.enemies if isinstance(e, bosses.Turret)]
    assert len(turrets) >= 3
    w.damage_enemy(boss, 20)
    assert boss.hp == boss.max_hp
    w.damage_enemy(turrets[0], 3)
    assert turrets[0].hp < turrets[0].max_hp
    kill_parts(w, boss)
    w.damage_enemy(boss, 20)
    assert boss.hp == boss.max_hp - 20


def test_swarm_mother_launches_drones_and_takes_them_along():
    idx = [i for i in ALL if isinstance(create_boss(i), bosses.SwarmMother)][0]
    w, boss = arena(idx)
    run(w, 1)
    wait_entered(w, boss)
    run(w, 130)
    assert any(isinstance(e, bosses.Drone) for e in w.enemies)
    drones = [e for e in w.enemies if isinstance(e, bosses.Drone)]
    while boss.alive:
        w.damage_enemy(boss, 10)
    assert all(not d.alive for d in drones)


def test_bomb_does_not_break_bosses():
    for i in ALL:
        w, boss = arena(i)
        run(w, 1)
        wait_entered(w, boss)
        w.player.bombs = 3
        run(w, 1, InputState(bomb=True))
        run(w, 60)
        assert boss.alive
