from __future__ import annotations

import pytest

from orbitstrike import powerups as P
from orbitstrike.entities import Boss, Enemy, FloatingText
from orbitstrike.input import InputState
from orbitstrike.weapons import WEAPON_KINDS, make_weapon
from orbitstrike.world import World

REQUIRED = ["heal", "weapon", "rockets", "bomb", "shield", "overdrive", "crystal"]


def quiet_world(seed: int = 1) -> World:
    w = World(seed=seed)
    w.director.update = lambda world: None
    return w


class Mob(Enemy):
    name = "mob"
    drop_chance = 0.0


def collect(w: World, pu: P.PowerUp) -> None:
    """Pickup direkt auf den Spieler legen und einen Frame laufen lassen."""
    pu.x, pu.y = w.player.x, w.player.y
    w.add_pickup(pu)
    w.update(InputState())


def has_text(w: World) -> bool:
    return any(isinstance(e, FloatingText) for e in w.effects)


def test_all_required_kinds_exist():
    assert set(REQUIRED) <= set(P.POWERUP_KINDS)


@pytest.mark.parametrize("kind", REQUIRED)
def test_pickup_emits_event_and_feedback(kind):
    w = quiet_world()
    w.player.hp = 3
    collect(w, P.make_powerup(kind, 0, 0))
    assert ("pickup", {"kind": kind}) in w.events
    assert has_text(w)
    assert not w.pickups


def test_heal():
    w = quiet_world()
    w.player.hp = 4
    collect(w, P.Heal(0, 0))
    assert w.player.hp == 7
    w.player.hp = w.player.max_hp - 1
    collect(w, P.Heal(0, 0))
    assert w.player.hp == w.player.max_hp


def test_heal_at_full_hp_gives_score():
    w = quiet_world()
    collect(w, P.Heal(0, 0))
    assert w.player.hp == w.player.max_hp
    assert w.score > 0


def test_rockets_bomb_shield():
    w = quiet_world()
    p = w.player
    r, b = p.rockets, p.bombs
    collect(w, P.RocketAmmo(0, 0))
    collect(w, P.BombPickup(0, 0))
    collect(w, P.Shield(0, 0))
    assert p.rockets == r + 5
    assert p.bombs == b + 1
    assert p.shield == 1


def test_caps():
    w = quiet_world()
    p = w.player
    p.rockets, p.bombs, p.shield = P.MAX_ROCKETS, P.MAX_BOMBS, P.MAX_SHIELD
    for cls in (P.RocketAmmo, P.BombPickup, P.Shield):
        collect(w, cls(0, 0))
    assert (p.rockets, p.bombs, p.shield) == (P.MAX_ROCKETS, P.MAX_BOMBS, P.MAX_SHIELD)


def test_shield_absorbs_hit():
    w = quiet_world()
    collect(w, P.Shield(0, 0))
    hp = w.player.hp
    w.player.invuln = 0
    w.damage_player(2)
    assert w.player.hp == hp and w.player.shield == 0


def test_overdrive_cools_and_blocks_heat():
    w = quiet_world()
    w.player.weapon.heat = w.player.weapon.max_heat
    w.player.weapon.overheated = True
    collect(w, P.Overdrive(0, 0))
    assert w.player.weapon.heat == 0 and not w.player.weapon.overheated
    assert w.player.overdrive > 0
    for _ in range(30):
        w.update(InputState(fire=True))
    assert w.player.weapon.heat == 0


def test_crystal_scores_with_multiplier():
    w = quiet_world()
    w.combo = 10  # Multiplikator 2
    collect(w, P.Crystal(0, 0, value=100))
    assert w.score == 200


def test_weapon_pickup_cycles_and_applies_current_kind():
    w = quiet_world()
    pu = P.WeaponPickup(0, 0, start="blaster")
    assert pu.weapon_kind == "blaster"
    seen = set()
    for _ in range(P.WEAPON_CYCLE * len(WEAPON_KINDS)):
        seen.add(pu.weapon_kind)
        pu.age += 1
    assert seen == set(WEAPON_KINDS)
    collect(w, P.WeaponPickup(0, 0, start="laser"))
    assert w.player.weapon.kind == "laser"
    collect(w, P.WeaponPickup(0, 0, start="laser", cycle=False))
    assert w.player.weapon.kind == "laser" and w.player.weapon.level == 2


def test_weapon_pickup_same_kind_upgrades():
    w = quiet_world()
    w.player.weapon = make_weapon("spread", 2)
    collect(w, P.WeaponPickup(0, 0, start="spread", cycle=False))
    assert w.player.weapon.level == 3


def test_drop_chance_zero_never_drops():
    w = quiet_world()
    for _ in range(500):
        P.maybe_drop(w, Mob(100, 100))
    assert not w.pickups


def test_drop_chance_one_always_drops():
    w = quiet_world()
    m = Mob(100, 100)
    m.drop_chance = 1.0
    for i in range(50):
        P.maybe_drop(w, m)
        assert len(w.pickups) == i + 1


def test_boss_drops_valuable_loot():
    w = quiet_world()
    P.maybe_drop(w, Boss(200, 100))
    kinds = {pu.kind for pu in w.pickups}
    assert "weapon" in kinds and "crystal" in kinds
    assert len(w.pickups) >= 3


def test_heal_more_likely_at_low_hp():
    w = quiet_world()
    full = dict(P.drop_weights(w))["heal"]
    w.player.hp = 2
    low = dict(P.drop_weights(w))["heal"]
    assert low > full * 5


def test_choose_kind_is_deterministic_and_covers_all():
    a, b = quiet_world(7), quiet_world(7)
    seq_a = [P.choose_kind(a) for _ in range(300)]
    seq_b = [P.choose_kind(b) for _ in range(300)]
    assert seq_a == seq_b
    assert set(seq_a) == set(P.POWERUP_KINDS)


def test_falls_slowly_blinks_and_expires():
    w = quiet_world()
    pu = P.Crystal(100, 20)
    w.player.x, w.player.y = 400, 340  # weit weg, kein Magnet
    w.add_pickup(pu)
    for _ in range(60):
        w.update(InputState())
    assert pu.alive and 20 < pu.y < 20 + 60 * P.FALL_SPEED
    assert not pu.blinking
    pu.age = P.LIFETIME - P.BLINK_FRAMES
    assert pu.blinking
    pu.age = P.LIFETIME - 1
    w.update(InputState())
    assert not pu.alive


def test_magnet_pulls_towards_player():
    w = quiet_world()
    p = w.player
    pu = P.RocketAmmo(p.x + 40, p.y - 20)
    w.add_pickup(pu)
    rockets = p.rockets
    for _ in range(30):
        w.update(InputState())
    assert p.rockets > rockets


def test_killed_enemy_with_drop_chance_drops_in_world():
    w = quiet_world()
    m = Mob(w.player.x, 50)
    m.drop_chance = 1.0
    w.add_enemy(m)
    w.damage_enemy(m, 99)
    assert len(w.pickups) == 1
