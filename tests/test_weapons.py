from __future__ import annotations

import pytest

from orbitstrike import config as C
from orbitstrike.entities import Bullet, Enemy
from orbitstrike.input import InputState
from orbitstrike.weapons import (
    WEAPON_CLASSES,
    WEAPON_KINDS,
    Blaster,
    apply_weapon_pickup,
    make_weapon,
)
from orbitstrike.world import World


def quiet_world(seed: int = 1) -> World:
    w = World(seed=seed)
    w.director.update = lambda world: None  # keine Zufallsspawns
    return w


class Dummy(Enemy):
    """Unbewegliches Ziel mit viel HP."""

    name = "dummy"
    max_hp = 100.0
    radius = 8.0


def test_at_least_four_weapons():
    assert len(WEAPON_KINDS) >= 4
    assert {"blaster", "spread", "laser"} <= set(WEAPON_KINDS)


@pytest.mark.parametrize("kind", WEAPON_KINDS)
def test_every_weapon_fires_on_every_level(kind):
    for level in range(1, WEAPON_CLASSES[kind].max_level + 1):
        w = quiet_world()
        w.player.weapon = make_weapon(kind, level)
        assert w.player.weapon.level == level
        w.add_enemy(Dummy(w.player.x, 60))  # Ziel für Lenkwaffen
        for _ in range(20):
            w.update(InputState(fire=True))
        assert w.player_bullets, f"{kind} LV{level} erzeugt keine Projektile"
        assert w.player.weapon.heat > 0


@pytest.mark.parametrize("kind", WEAPON_KINDS)
def test_overheat_blocks_firing(kind):
    w = quiet_world()
    weapon = make_weapon(kind, 1)
    w.player.weapon = weapon
    for _ in range(600):
        w.update(InputState(fire=True))
        if weapon.overheated:
            break
    assert weapon.overheated, f"{kind} überhitzt nie"
    w.player_bullets.clear()
    weapon.cooldown = 0
    weapon.update(w, w.player, True)
    assert not w.player_bullets
    # nach dem Abkühlen wieder schussbereit
    for _ in range(400):
        weapon.update(w, w.player, False)
    assert not weapon.overheated and weapon.heat == 0
    weapon.cooldown = 0
    weapon.update(w, w.player, True)
    assert w.player_bullets


def test_overdrive_prevents_heat():
    w = quiet_world()
    w.player.overdrive = 100
    for _ in range(60):
        w.update(InputState(fire=True))
    assert w.player.weapon.heat == 0
    assert not w.player.weapon.overheated
    assert w.player.overdrive == 40


def test_upgrade_until_max():
    b = Blaster()
    for lvl in range(2, b.max_level + 1):
        assert b.upgrade()
        assert b.level == lvl
    assert not b.upgrade()
    assert b.level == b.max_level


def test_make_weapon_clamps_level():
    assert make_weapon("laser", 99).level == WEAPON_CLASSES["laser"].max_level
    assert make_weapon("laser", 0).level == 1


def test_pickup_same_kind_upgrades():
    w = quiet_world()
    p = w.player
    assert p.weapon.kind == "blaster"
    assert apply_weapon_pickup(p, "blaster") == "upgrade"
    assert p.weapon.level == 2
    p.weapon.level = p.weapon.max_level
    assert apply_weapon_pickup(p, "blaster") == "max"


def test_pickup_other_kind_switches_and_keeps_level_minus_one():
    w = quiet_world()
    p = w.player
    p.weapon = make_weapon("blaster", 4)
    assert apply_weapon_pickup(p, "laser") == "switch"
    assert p.weapon.kind == "laser" and p.weapon.level == 3
    p.weapon = make_weapon("laser", 1)
    apply_weapon_pickup(p, "spread")
    assert p.weapon.kind == "spread" and p.weapon.level == 1


def test_switch_keeps_heat_ratio():
    w = quiet_world()
    p = w.player
    p.weapon.heat = p.weapon.max_heat / 2
    apply_weapon_pickup(p, "wave")
    assert p.weapon.heat == pytest.approx(p.weapon.max_heat / 2)


def test_laser_is_piercing_laser_bullet():
    w = quiet_world()
    w.player.weapon = make_weapon("laser", 1)
    w.player.weapon.update(w, w.player, True)
    b = w.player_bullets[0]
    assert isinstance(b, Bullet) and b.kind == "laser" and b.pierce >= 2


def test_laser_pierces_several_enemies():
    w = quiet_world()
    w.player.weapon = make_weapon("laser", 1)
    x = w.player.x
    targets = [Dummy(x, w.player.y - 60 - i * 30) for i in range(3)]
    for t in targets:
        w.add_enemy(t)
    w.update(InputState(fire=True))
    for _ in range(30):
        w.update(InputState())
    assert all(t.hp < t.max_hp for t in targets)


def test_blaster_bullet_stops_at_first_enemy():
    w = quiet_world()
    x = w.player.x
    targets = [Dummy(x, w.player.y - 60 - i * 30) for i in range(2)]
    for t in targets:
        w.add_enemy(t)
    w.update(InputState(fire=True))
    for _ in range(30):
        w.update(InputState())
    assert targets[0].hp < targets[0].max_hp
    assert targets[1].hp == targets[1].max_hp


def test_spread_has_short_range():
    w = quiet_world()
    w.player.weapon = make_weapon("spread", 5)
    w.update(InputState(fire=True))
    assert len(w.player_bullets) >= 9
    for _ in range(60):
        w.update(InputState())
    assert not w.player_bullets


def test_rocket_hits_and_splashes():
    w = quiet_world()
    a = Dummy(w.player.x, w.player.y - 100)
    b = Dummy(w.player.x + 12, w.player.y - 100)
    w.add_enemy(a)
    w.add_enemy(b)
    rockets = w.player.rockets
    w.update(InputState(rocket=True))
    assert w.player.rockets == rockets - 1
    for _ in range(60):
        w.update(InputState())
    assert a.hp < a.max_hp and b.hp < b.max_hp


def test_blaster_uses_default_heat_constant():
    assert Blaster.heat_per_shot == C.HEAT_PER_SHOT
