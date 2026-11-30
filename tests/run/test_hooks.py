"""HookBus und die Hook-Aufrufe der World."""
from __future__ import annotations

import pytest

from orbitstrike import config as C
from orbitstrike.entities import Bullet, Planet
from orbitstrike.input import InputState
from orbitstrike.run.hooks import HOOK_NAMES, HookBus
from orbitstrike.run.stats import Modifier
from orbitstrike.world import World


def quiet_world(seed: int = 1) -> World:
    w = World(seed=seed)
    w.director.update = lambda world: None
    return w


def record(w: World, name: str) -> list:
    calls: list = []
    w.hooks.on(name, lambda world, **kw: calls.append(kw), "rec")
    return calls


# ---------------------------------------------------------------------- HookBus


def test_hook_names_exact():
    assert HOOK_NAMES == ("combat_start", "tick", "fire", "bullet_hit", "enemy_killed", "player_hit", "overheat",
                          "cooled", "pickup", "bomb", "rocket", "graze", "combat_end", "player_dying")


def test_filter_chains_values():
    bus = HookBus()
    bus.on("bullet_hit", lambda v, w, **k: v * 2, "a")
    bus.on("bullet_hit", lambda v, w, **k: v + 1, "b")
    assert bus.filter("bullet_hit", 1.0, None) == 3.0
    bus.off_source("a")
    assert bus.filter("bullet_hit", 1.0, None) == 2.0


def test_unknown_hook_raises():
    with pytest.raises(ValueError):
        HookBus().on("nope", print, "x")
    with pytest.raises(ValueError):
        HookBus().call("nope", None)
    with pytest.raises(ValueError):
        HookBus().filter("nope", 1.0, None)


def test_call_passes_world_and_kwargs():
    bus = HookBus()
    seen = []
    bus.on("pickup", lambda world, **kw: seen.append((world, kw)), "a")
    bus.call("pickup", "W", kind="heal")
    assert seen == [("W", {"kind": "heal"})]


def test_recursion_guard_stops_at_depth_four():
    bus = HookBus()
    depth = []

    def again(world, **kw):
        depth.append(1)
        bus.call("enemy_killed", world)

    bus.on("enemy_killed", again, "loop")
    bus.call("enemy_killed", None)
    assert len(depth) == 4


def test_off_source_during_call_is_safe():
    bus = HookBus()
    seen = []

    def once(world, **kw):
        seen.append(1)
        bus.off_source("once")

    bus.on("tick", once, "once")
    bus.on("tick", lambda world, **kw: seen.append(2), "other")
    bus.call("tick", None)
    bus.call("tick", None)
    assert seen == [1, 2, 2]


# ---------------------------------------------------------------------- World-Aufrufe


def test_world_calls_tick_fire_rocket_bomb():
    w = quiet_world()
    ticks, fires, rockets, bombs = (record(w, n) for n in ("tick", "fire", "rocket", "bomb"))
    w.update(InputState(fire=True, rocket=True, bomb=True))
    assert len(ticks) == 1
    assert len(fires) == 1 and len(fires[0]["bullets"]) == 1
    assert len(rockets) == 1 and rockets[0]["rocket"] is not None
    assert len(bombs) == 1


def test_fire_hook_not_called_without_shot():
    w = quiet_world()
    fires = record(w, "fire")
    w.update(InputState())
    assert fires == []


def test_bullet_hit_filters_damage_and_enemy_killed():
    w = quiet_world()
    w.hooks.on("bullet_hit", lambda v, world, **k: v * 10, "x")
    kills = record(w, "enemy_killed")
    e = Planet(100, 100, C.ORANGE, radius=12)  # 3 HP
    w.add_enemy(e)
    w.add_player_bullet(Bullet(100, 104, 0, 0, damage=1.0))
    w.update(InputState())
    assert not e.alive and len(kills) == 1 and kills[0]["enemy"] is e


def test_player_hit_filter_and_contact_flag():
    w = quiet_world()
    seen = []

    def half(v, world, **kw):
        seen.append(kw)
        return v / 2

    w.hooks.on("player_hit", half, "x")
    w.damage_player(4)
    assert w.player.hp == C.PLAYER_MAX_HP - 2
    assert seen[0]["contact"] is False and seen[0]["shielded"] is False


def test_player_hit_filter_zero_means_no_hit():
    w = quiet_world()
    w.hooks.on("player_hit", lambda v, world, **kw: 0.0, "x")
    w.damage_player(4)
    assert w.player.hp == C.PLAYER_MAX_HP and w.player.invuln == 0


def test_player_dying_filter_can_prevent_death():
    w = World(seed=1)
    w.hooks.on("player_dying", lambda hp, world, **k: 5.0, "phoenix")
    w.damage_player(999)
    assert not w.game_over and w.player.hp == 5.0 and w.player.alive


def test_player_dies_without_filter():
    w = World(seed=1)
    w.damage_player(999)
    assert w.game_over


def test_overheat_and_cooled_hooks():
    w = quiet_world()
    over, cool = record(w, "overheat"), record(w, "cooled")
    w.player.weapon.heat = w.player.weapon.max_heat - 0.5
    w.update(InputState(fire=True))
    assert len(over) == 1 and w.player.weapon.overheated
    for _ in range(200):
        w.update(InputState())
        if cool:
            break
    assert len(cool) == 1


def test_overheat_lock_flag_shortens_lock():
    w = quiet_world()
    w.flags["overheat_lock"] = 30
    w.player.weapon.heat = w.player.weapon.max_heat - 0.5
    w.update(InputState(fire=True))
    for _ in range(30):
        w.update(InputState())
    assert not w.player.weapon.overheated and w.player.weapon.heat > 0


def test_pickup_hook():
    from orbitstrike import powerups as P

    w = quiet_world()
    picks = record(w, "pickup")
    w.add_pickup(P.Heal(w.player.x, w.player.y))
    w.update(InputState())
    assert picks == [{"kind": "heal"}]


def test_graze_fires_once_per_bullet():
    w = quiet_world()
    grazes = record(w, "graze")
    p = w.player
    b = Bullet(p.x + p.radius + b_radius() + 6, p.y, 0.0, 0.0, radius=b_radius(), kind="enemy")
    w.add_enemy_bullet(b)
    for _ in range(5):
        w.update(InputState())
    assert len(grazes) == 1 and grazes[0]["bullet"] is b and b.grazed
    assert w.player.hp == C.PLAYER_MAX_HP


def test_no_graze_when_far_or_hit():
    w = quiet_world()
    grazes = record(w, "graze")
    p = w.player
    w.add_enemy_bullet(Bullet(p.x + 60, p.y, 0.0, 0.0, kind="enemy"))
    w.add_enemy_bullet(Bullet(p.x, p.y, 0.0, 0.0, kind="enemy"))
    w.update(InputState())
    assert grazes == []


def b_radius() -> float:
    return 2.5


def test_graze_emits_event():
    w = quiet_world()
    p = w.player
    w.add_enemy_bullet(Bullet(p.x + p.radius + 8, p.y, 0.0, 0.0, kind="enemy"))
    w.update(InputState())
    assert any(n == "graze" for n, _ in w.events)


def test_hitstop_freezes_update():
    w = quiet_world()
    e = Planet(100, 100, C.ORANGE)
    w.add_enemy(e)
    w.request_hitstop(3)
    w.request_hitstop(1)  # kürzere Anfrage verkürzt nicht
    frame = w.frame
    for _ in range(3):
        w.update(InputState(fire=True, move_x=1.0))
    assert e.y == 100 and w.frame == frame and w.player_bullets == [] and w.hitstop == 0
    w.update(InputState())
    assert e.y > 100 and w.frame == frame + 1


def test_tick_not_called_during_hitstop():
    w = quiet_world()
    ticks = record(w, "tick")
    w.request_hitstop(2)
    w.update(InputState())
    assert ticks == []


def test_enemy_hp_mult_and_bullet_speed():
    w = quiet_world()
    w.enemy_hp_mult = 2.0
    w.enemy_bullet_speed = 1.5
    e = Planet(100, 100, C.ORANGE, radius=12)
    w.add_enemy(e)
    assert e.hp == 6.0 and e.max_hp == 6.0
    b = Bullet(0, 0, 1.0, 2.0, kind="enemy")
    w.add_enemy_bullet(b)
    assert (b.vx, b.vy) == (1.5, 3.0)


def test_allies_update_and_cap():
    from orbitstrike.entities import Entity

    w = quiet_world()

    class Ally(Entity):
        def update(self, world):
            super().update(world)

    added = [w.add_ally(Ally(0, 0)) for _ in range(40)]
    assert sum(added) == 32 and len(w.allies) == 32
    w.update(InputState())
    assert all(a.age == 1 for a in w.allies)
    w.allies[0].alive = False
    w.update(InputState())
    assert len(w.allies) == 31


def test_new_world_attributes_are_neutral():
    w = World(seed=1)
    assert w.scrap == 0 and w.scrap_drops is False and w.enemy_hp_mult == 1.0 and w.enemy_bullet_speed == 1.0
    assert w.hitstop == 0 and w.flags == {} and w.allies == [] and w.modules == []
    assert w.elite_kills == 0 and w.enemy_damage_mult == 1.0 and w.enemy_tempo == 1.0


def test_damage_events_only_with_flag():
    w = quiet_world()
    e = Planet(100, 100, C.ORANGE, radius=12)
    w.add_enemy(e)
    w.damage_enemy(e, 1.0)
    assert not any(n == "damage" for n, _ in w.events)
    w.flags["damage_events"] = True
    w.damage_enemy(e, 1.0)
    dmg = [d for n, d in w.events if n == "damage"]
    assert dmg == [{"x": e.x, "y": e.y, "amount": 1.0, "crit": False}]


def test_crit_only_rolls_when_chance_positive():
    w = World(seed=1)
    state = w.rng.getstate()
    e = Planet(10, 10, 1)
    w.add_enemy(e)
    w.damage_enemy(e, 0.1)
    assert w.rng.getstate() == state


def test_crit_multiplies_and_emits():
    w = quiet_world()
    w.stats.add(Modifier("crit_chance", "add", 1.0, "t"))
    w.stats.add(Modifier("crit_mult", "add", 1.0, "t"))
    e = Planet(100, 100, C.ORANGE, radius=12)
    w.add_enemy(e)
    w.damage_enemy(e, 0.5)
    assert e.hp == pytest.approx(1.5)
    assert any(n == "crit" for n, _ in w.events)
    w.damage_enemy(e, 0.5, source="burn", can_crit=False)
    assert e.hp == pytest.approx(1.0)


def test_enemy_damage_mult_ward_and_crit_ignores_armor():
    w = quiet_world()
    e = Planet(100, 100, C.ORANGE, radius=12)
    w.add_enemy(e)
    e.damage_mult = 0.5
    w.damage_enemy(e, 1.0)
    assert e.hp == pytest.approx(2.5)
    e.ward = 1
    w.damage_enemy(e, 1.0)
    assert e.hp == pytest.approx(2.5) and e.ward == 0
    w.stats.add(Modifier("crit_chance", "add", 1.0, "t"))
    w.damage_enemy(e, 1.0)
    assert e.hp == pytest.approx(0.5)  # Krit voll: 1.0 x 2.0 ohne Panzerung


def test_elite_kills_counted():
    w = quiet_world()
    e = Planet(100, 100, C.ORANGE)
    e.elite = True
    w.add_enemy(e)
    w.damage_enemy(e, 5)
    assert w.elite_kills == 1
