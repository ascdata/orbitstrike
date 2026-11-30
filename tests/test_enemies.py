from __future__ import annotations

import pytest

from orbitstrike import config as C
from orbitstrike.enemies import (
    ALL_TYPES,
    SHIELD_PIERCE_DAMAGE,
    Asteroid,
    Diver,
    FormationFighter,
    Gunship,
    Mine,
    MineLayer,
    ShieldBearer,
)
from orbitstrike.input import InputState
from orbitstrike.world import World


def quiet_world(seed: int = 1) -> World:
    w = World(seed=seed)
    w.director.update = lambda world: None  # keine Spawns des Directors
    return w


def run(w: World, frames: int) -> None:
    inp = InputState()
    for _ in range(frames):
        w.update(inp)


@pytest.mark.parametrize("cls", ALL_TYPES)
@pytest.mark.parametrize("level", [0, 4])
def test_each_type_spawns_updates_and_dies(cls, level):
    w = quiet_world()
    e = cls(C.WIDTH / 2, 60, level)
    w.add_enemy(e)
    w.player.invuln = 10_000
    run(w, 90)
    assert e.max_hp > 0
    w.damage_enemy(e, 9999)
    assert not e.alive
    run(w, 5)


@pytest.mark.parametrize("cls", ALL_TYPES)
def test_each_type_leaves_screen(cls):
    w = quiet_world(2)
    w.player.invuln = 10_000
    w.player.x, w.player.y = 10, C.HEIGHT - 10
    e = cls(C.WIDTH / 2, -20, 0)
    w.add_enemy(e)
    for _ in range(3000):
        w.update(InputState())
        w.enemy_bullets.clear()
        if not e.alive:
            break
    assert not e.alive
    run(w, 900)  # abgelegte Minen u. ä. verschwinden ebenfalls
    assert len(w.enemies) == 0


def test_hp_scales_with_level():
    assert Gunship(0, 0, 4).max_hp > Gunship(0, 0, 0).max_hp


def test_asteroid_splits_into_smaller_pieces():
    w = quiet_world()
    a = Asteroid(200, 100, 0, size=3)
    w.add_enemy(a)
    w.damage_enemy(a, 999)
    kids = [e for e in w.enemies if isinstance(e, Asteroid) and e.alive]
    assert len(kids) == 2 and all(k.size == 2 for k in kids)
    w.damage_enemy(kids[0], 999)
    smallest = [e for e in w.enemies if isinstance(e, Asteroid) and e.alive and e.size == 1]
    assert len(smallest) == 2
    w.damage_enemy(smallest[0], 999)
    # Größe 1 zerfällt nicht weiter: übrig sind ein mittlerer und ein kleiner Brocken
    assert len([e for e in w.enemies if e.alive]) == 2


def test_diver_aims_once_and_dives():
    w = quiet_world()
    w.player.invuln = 10_000
    d = Diver(100, -10, 0, hover_y=60)
    w.add_enemy(d)
    run(w, 80)
    assert d.state == "dive"
    heading = d.heading
    w.player.x = C.WIDTH - 10  # Spieler weicht aus, der Kurs bleibt
    run(w, 5)
    assert d.heading == heading


def test_gunship_fires_aimed_volleys():
    w = quiet_world()
    w.add_enemy(Gunship(240, -20, 0, hold_y=60))
    run(w, 200)
    assert len(w.enemy_bullets) >= 3
    assert all(b.kind == "enemy" for b in w.enemy_bullets)
    assert all(b.vy > 0 for b in w.enemy_bullets)  # Spieler steht unten


def test_formation_shares_path():
    w = quiet_world()
    group = [FormationFighter(200, -30, 0, slot=i, path_x=200) for i in range(5)]
    for f in group:
        w.add_enemy(f)
    run(w, 60)
    lead = group[0]
    for f in group[1:]:
        assert f.x - lead.x == pytest.approx(f.off_x)
        assert f.y - lead.y == pytest.approx(f.off_y)


def test_minelayer_drops_mines_that_burst_into_rings():
    w = quiet_world()
    w.add_enemy(MineLayer(-20, 80, 0, direction=1))
    run(w, 120)
    mines = [e for e in w.enemies if isinstance(e, Mine)]
    assert mines
    m = mines[0]
    m.fuse = 1
    before = len(w.enemy_bullets)
    run(w, 1)
    assert not m.alive
    assert len(w.enemy_bullets) >= before + 6
    assert any(name == "mine_burst" for name, _ in w.events)


def test_shot_mine_does_not_burst():
    w = quiet_world()
    m = Mine(100, 100, 0)
    w.add_enemy(m)
    w.damage_enemy(m, 5)
    assert not m.alive and not w.enemy_bullets


def test_shield_blocks_bullets_but_not_rockets_and_regenerates():
    w = quiet_world()
    s = ShieldBearer(200, 100, 0)
    w.add_enemy(s)
    hp = s.hp
    w.damage_enemy(s, 1)
    assert s.hp == hp and s.shield < s.max_shield
    w.damage_enemy(s, SHIELD_PIERCE_DAMAGE)
    assert s.hp < hp
    while s.shield_up:
        w.damage_enemy(s, 1)
    assert not s.shield_up
    hp = s.hp
    w.damage_enemy(s, 1)
    assert s.hp < hp  # ohne Schild trifft auch der Blaster
    s.y = 60
    w.player.invuln = 10_000
    run(w, s.REGEN_DELAY + 30)
    assert s.shield_up


def test_enemy_bullets_are_slow_in_stage_one():
    """Balance: Gegnerschüsse in Stage 1 bleiben langsam genug zum Ausweichen."""
    w = quiet_world()
    w.player.invuln = 10_000
    for cls in ALL_TYPES:
        w.add_enemy(cls(C.WIDTH / 2, 60, 0))
    speeds = []
    for _ in range(300):
        w.update(InputState())
        speeds += [(b.vx ** 2 + b.vy ** 2) ** 0.5 for b in w.enemy_bullets]
    assert speeds and max(speeds) <= 2.5
