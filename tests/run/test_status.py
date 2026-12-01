"""Statuseffekte, Tempo und Schrott."""
from __future__ import annotations

import pytest

from orbitstrike import config as C
from orbitstrike import powerups as P
from orbitstrike.bosses import create_boss
from orbitstrike.enemies import Drifter
from orbitstrike.entities import Planet
from orbitstrike.input import InputState
from orbitstrike.run.stats import Modifier
from orbitstrike.world import World


def quiet_world(seed: int = 1) -> World:
    w = World(seed=seed)
    w.director.update = lambda world: None
    return w


def test_freeze_stops_movement_and_boss_gets_slow():
    w = World(seed=1)
    e = Drifter(100, 100)
    w.add_enemy(e)
    w.apply_status(e, "freeze", 30)
    y = e.y
    w.update(InputState())
    assert e.y == y
    b = create_boss(0)
    w.add_enemy(b)
    w.apply_status(b, "freeze", 30)
    assert "freeze" not in b.status and b.status["slow"] == 15


def test_status_runs_out():
    w = quiet_world()
    e = Drifter(100, 100)
    w.add_enemy(e)
    w.apply_status(e, "freeze", 3)
    for _ in range(3):
        w.update(InputState())
    assert "freeze" not in e.status
    y = e.y
    w.update(InputState())
    assert e.y != y


def test_status_keeps_longer_duration_and_rejects_unknown():
    w = quiet_world()
    e = Drifter(100, 100)
    w.add_enemy(e)
    w.apply_status(e, "slow", 60)
    w.apply_status(e, "slow", 10)
    assert e.status["slow"] == 60
    with pytest.raises(ValueError):
        w.apply_status(e, "poison", 10)


def test_slow_halves_updates():
    w = quiet_world()
    e = Planet(100, 100, C.ORANGE)
    w.add_enemy(e)
    w.apply_status(e, "slow", 100)
    for _ in range(20):
        w.update(InputState())
    assert e.y == pytest.approx(110)


def test_burn_ticks_damage():
    w = World(seed=1)
    e = Planet(100, 100, C.ORANGE, radius=12)
    w.add_enemy(e)
    hp = e.hp
    w.apply_status(e, "burn", 60)
    for _ in range(31):
        w.update(InputState())
    assert e.hp == hp - 1


def test_tempo_speeds_up_enemy():
    w = quiet_world()
    e = Planet(100, 100, C.ORANGE)
    e.tempo = 1.5
    w.add_enemy(e)
    for _ in range(10):
        w.update(InputState())
    assert e.y == pytest.approx(115)
    w.enemy_tempo = 2.0
    for _ in range(2):
        w.update(InputState())
    assert e.y == pytest.approx(121)


def test_scrap_drop_and_collect():
    w = quiet_world()
    w.scrap_drops = True
    w.stats.add(Modifier("scrap_gain", "mul", 1.5, "t"))
    e = Drifter(w.player.x, 100)   # Planeten geben im Run keinen Schrott
    e.score_value = 1
    e.elite = True
    w.add_enemy(e)
    w.damage_enemy(e, 5)
    scraps = [p for p in w.pickups if isinstance(p, P.Scrap)]
    assert len(scraps) == 1 and scraps[0].value == 5 and scraps[0].kind == "scrap"
    s = scraps[0]
    s.x, s.y = w.player.x, w.player.y
    w.update(InputState())
    assert w.scrap == round(5 * 1.5)
    assert ("pickup", {"kind": "scrap"}) in w.events


def test_no_scrap_without_flag():
    w = quiet_world()
    e = Planet(100, 100, C.ORANGE)
    w.add_enemy(e)
    w.damage_enemy(e, 5)
    assert not any(isinstance(p, P.Scrap) for p in w.pickups)


def test_pickup_repel_flag_pushes_pickups_away():
    w = quiet_world()
    w.flags["pickup_repel"] = True
    pu = P.Heal(w.player.x, w.player.y - 30)
    w.add_pickup(pu)
    w.update(InputState())
    assert pu.y < w.player.y - 30


def test_enemy_defaults():
    e = Drifter(10, 10)
    assert e.elite is False and e.affixes == () and e.status == {} and e.tempo == 1.0
    assert e.damage_mult == 1.0 and e.ward == 0
