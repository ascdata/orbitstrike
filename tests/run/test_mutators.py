"""Mutatoren der ANOMALY-Gefechte."""
from __future__ import annotations

import pytest

from orbitstrike.input import InputState
from orbitstrike.powerups import Scrap
from orbitstrike.run.mutators import DARKNESS_RADIUS, MUTATORS, apply_mutator
from orbitstrike.world import World


def arena(seed: int = 3) -> World:
    w = World(seed=seed)
    w.director.update = lambda world: None
    return w


def step(w: World, n: int = 1) -> None:
    for _ in range(n):
        w.update(InputState())


@pytest.mark.parametrize("name", MUTATORS)
def test_each_mutator_changes_world(name):
    w = arena()
    apply_mutator(w, name)
    assert w.flags["mutator"] == name
    if name == "darkness":
        assert w.flags["darkness"] == DARKNESS_RADIUS == 90
    elif name == "fast_forward":
        assert w.enemy_tempo == pytest.approx(1.25)
        assert w.enemy_bullet_speed == pytest.approx(1.25)
    elif name == "glass":
        assert w.enemy_damage_mult == 2.0
        w.player.invuln = 0
        hp = w.player.hp
        w.damage_player(1.0)
        assert hp - w.player.hp == pytest.approx(2.0)
    elif name == "bullet_rain":
        step(w, 120)
        assert w.enemy_bullets
        assert all(b.vy > 0 for b in w.enemy_bullets)
    elif name == "magnetic":
        assert w.flags["pickup_repel"] is True
        s = Scrap(w.player.x, w.player.y - 30)
        w.add_pickup(s)
        d0 = abs(s.y - w.player.y)
        step(w, 5)
        assert abs(s.y - w.player.y) > d0


def test_mutator_is_applied_once():
    w = arena()
    apply_mutator(w, "fast_forward")
    apply_mutator(w, "fast_forward")
    assert w.enemy_tempo == pytest.approx(1.25)
    apply_mutator(w, "glass")
    apply_mutator(w, "glass")
    w.player.invuln = 0
    hp = w.player.hp
    w.damage_player(1.0)
    assert hp - w.player.hp == pytest.approx(2.0)


def test_unknown_mutator_rejected():
    with pytest.raises(ValueError):
        apply_mutator(arena(), "nope")


def test_none_mutator_is_noop():
    w = arena()
    apply_mutator(w, None)
    assert "mutator" not in w.flags and w.enemy_tempo == 1.0
