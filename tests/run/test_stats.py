"""Werte-System: StatBlock und seine Wirkung auf Spieler, Waffen, Raketen und Pickups."""
from __future__ import annotations

import math

import pytest

from orbitstrike import config as C
from orbitstrike import powerups as P
from orbitstrike.entities import Bullet, Planet, Rocket
from orbitstrike.input import InputState
from orbitstrike.run.stats import STAT_DEFAULTS, Modifier, StatBlock, combine_base
from orbitstrike.weapons import make_weapon
from orbitstrike.world import World


def quiet_world(seed: int = 1) -> World:
    w = World(seed=seed)
    w.director.update = lambda world: None
    return w


# ---------------------------------------------------------------------- StatBlock


def test_defaults_exact():
    assert STAT_DEFAULTS == {
        "move_speed": 1.0, "damage": 1.0, "fire_rate": 1.0, "heat_gen": 1.0, "heat_cool": 1.0,
        "crit_chance": 0.0, "crit_mult": 2.0, "pierce": 0, "extra_projectiles": 0, "projectile_speed": 1.0,
        "rocket_damage": 1.0, "rocket_radius": 1.0, "pickup_radius": 1.0, "scrap_gain": 1.0,
        "damage_taken": 1.0, "contact_damage_taken": 1.0, "shield_max": 3,
    }


def test_statblock_add_then_mul():
    s = StatBlock()
    s.add(Modifier("damage", "add", 0.5, "a"))
    s.add(Modifier("damage", "mul", 2.0, "b"))
    assert s.get("damage") == 3.0
    s.remove_source("b")
    assert s.get("damage") == 1.5


def test_statblock_base_and_unknown():
    s = StatBlock({"move_speed": 1.1})
    assert s.get("move_speed") == 1.1 and s.get("damage") == 1.0
    with pytest.raises(KeyError):
        s.get("nope")
    with pytest.raises(ValueError):
        Modifier("damage", "pow", 2.0, "x")


def test_combine_base_adds_bonus_deltas():
    base = combine_base({"move_speed": 1.1, "crit_chance": 0.05}, {"damage": 0.08, "max_hp": 2})
    assert base["move_speed"] == 1.1 and base["crit_chance"] == 0.05
    assert base["damage"] == pytest.approx(1.08)
    assert "max_hp" not in base


# ---------------------------------------------------------------------- Wirkung in der Welt


def test_damage_stat_scales_player_bullets():
    w = World(seed=1)
    w.stats.add(Modifier("damage", "mul", 2.0, "t"))
    w.update(InputState(fire=True))
    assert w.player_bullets and all(b.damage == 2.0 for b in w.player_bullets)


def test_extra_projectiles_and_heat_gen():
    w = World(seed=1)
    w.stats.add(Modifier("extra_projectiles", "add", 2, "t"))
    w.stats.add(Modifier("heat_gen", "mul", 0.5, "t"))
    w.update(InputState(fire=True))
    assert len(w.player_bullets) == 3
    assert w.player.weapon.heat < C.HEAT_PER_SHOT
    assert w.player.weapon.heat == pytest.approx(0.5 - C.HEAT_COOLDOWN)
    xs = sorted(round(b.x - w.player.x) for b in w.player_bullets)
    assert xs == [-8, 0, 8]


def test_volley_holds_this_frames_projectiles():
    w = quiet_world()
    w.update(InputState(fire=True))
    assert len(w.volley) == 1
    w.update(InputState())
    assert w.volley == []


def test_heat_cool_scales_cooling():
    w = quiet_world()
    w.stats.add(Modifier("heat_cool", "mul", 2.0, "t"))
    w.player.weapon.heat = 10.0
    w.update(InputState())
    assert w.player.weapon.heat == pytest.approx(10.0 - 2 * C.HEAT_COOLDOWN)


def count_shots(w: World, frames: int) -> int:
    shots = 0
    for _ in range(frames):
        w.player.weapon.heat = 0.0
        w.update(InputState(fire=True))
        shots += len(w.volley) > 0
    return shots


def test_fire_rate_accumulates_fractional_cooldown():
    base = quiet_world()
    base.player.weapon = make_weapon("spread")
    fast = quiet_world()
    fast.player.weapon = make_weapon("spread")
    fast.stats.add(Modifier("fire_rate", "mul", 1.3, "t"))
    n_base, n_fast = count_shots(base, 130), count_shots(fast, 130)
    assert n_base == 26
    assert n_fast == pytest.approx(26 * 1.3, abs=1)


def test_pierce_and_projectile_speed():
    w = quiet_world()
    w.stats.add(Modifier("pierce", "add", 2, "t"))
    w.stats.add(Modifier("projectile_speed", "mul", 2.0, "t"))
    b = Bullet(100, 100, 0.0, -5.0, pierce=1)
    w.add_player_bullet(b)
    assert b.pierce == 3 and isinstance(b.pierce, int) and b.vy == -10.0


def test_add_player_bullet_without_scaling():
    w = quiet_world()
    w.stats.add(Modifier("damage", "mul", 3.0, "t"))
    b = Bullet(100, 100, 0.0, -5.0, damage=1.5)
    w.add_player_bullet(b, scale=False)
    assert b.damage == 1.5 and b in w.player_bullets


def test_rocket_stats():
    w = quiet_world()
    w.stats.add(Modifier("rocket_damage", "mul", 1.5, "t"))
    w.stats.add(Modifier("rocket_radius", "mul", 1.3, "t"))
    w.update(InputState(rocket=True))
    r = next(b for b in w.player_bullets if isinstance(b, Rocket))
    assert r.damage == pytest.approx(6.0) and r.splash == pytest.approx(18.0 * 1.3)


def test_move_speed_keys_and_mouse():
    w = quiet_world()
    w.stats.add(Modifier("move_speed", "mul", 1.5, "t"))
    x = w.player.x
    w.update(InputState(move_x=-1.0))
    assert w.player.x == pytest.approx(x - C.PLAYER_KEY_SPEED * 1.5)
    w2 = quiet_world()
    w2.stats.add(Modifier("move_speed", "mul", 5.0, "t"))
    x = w2.player.x
    w2.update(InputState(mouse_x=x - 100, mouse_y=w2.player.y))
    assert w2.player.x == pytest.approx(x - 100 * 0.35)


def test_pickup_radius_scales_magnet():
    w = quiet_world()
    w.stats.add(Modifier("pickup_radius", "mul", 2.0, "t"))
    pu = P.Heal(w.player.x, w.player.y - P.MAGNET_RADIUS * 1.5)
    w.add_pickup(pu)
    w.update(InputState())
    assert pu.magnet


def test_damage_taken_and_contact():
    w = quiet_world()
    w.stats.add(Modifier("damage_taken", "mul", 0.5, "t"))
    w.stats.add(Modifier("contact_damage_taken", "mul", 0.5, "t"))
    w.damage_player(2)
    assert w.player.hp == pytest.approx(C.PLAYER_MAX_HP - 1)
    w.player.invuln = 0
    w.damage_player(2, contact=True)
    assert w.player.hp == pytest.approx(C.PLAYER_MAX_HP - 1.5)


def test_enemy_contact_counts_as_contact_damage():
    w = quiet_world()
    w.stats.add(Modifier("contact_damage_taken", "mul", 0.0, "t"))
    w.add_enemy(Planet(w.player.x, w.player.y, C.ORANGE))
    w.update(InputState())
    assert w.player.hp == C.PLAYER_MAX_HP


def test_shield_max_raises_cap():
    w = quiet_world()
    w.stats.add(Modifier("shield_max", "add", 1, "t"))
    w.player.shield = 3
    pu = P.Shield(w.player.x, w.player.y)
    w.add_pickup(pu)
    w.update(InputState())
    assert w.player.shield == 4


# ---------------------------------------------------------------------- Arcade unverändert


def test_arcade_defaults_unchanged():
    # Referenzwert vor Einführung des Werte-Systems ermittelt
    w = World(seed=11)
    for _ in range(900):
        w.update(InputState(fire=True, move_x=1.0))
    assert (w.score, w.kills, len(w.enemies)) == (1, 1, 13)


def test_arcade_mixed_inputs_unchanged():
    # Maus, Feuerpausen, Raketen und Bomben; Referenz ebenfalls vom alten Stand inklusive Zufallszustand
    w = World(seed=3)
    for n in range(1800):
        t = n / 40
        w.update(InputState(mouse_x=240 + math.sin(t) * 180, mouse_y=280 + math.cos(t * 1.3) * 40,
                            fire=n % 90 < 70, rocket=n % 25 == 0, bomb=n % 400 == 0))
    result = (w.score, w.kills, len(w.enemies), w.player.rockets, w.player.hp, w.player.weapon.kind,
              round(w.rng.random(), 12))
    assert result == (42, 25, 4, 0, 5.0, "blaster", 0.281123183148)
