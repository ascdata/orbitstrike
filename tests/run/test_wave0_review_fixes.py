"""Regressionstests zu den Review-Funden aus Welle 0."""
from __future__ import annotations

from orbitstrike import config as C
from orbitstrike.bosses import BossPart, create_boss
from orbitstrike.entities import Bullet, Planet, Rocket
from orbitstrike.input import InputState
from orbitstrike.run.stats import Modifier
from orbitstrike.world import World


def _quiet(seed: int = 1) -> World:
    w = World(seed=seed)
    w.director.update = lambda world: None
    return w


def test_kill_source_comes_from_projectile():
    w = _quiet()
    seen = []
    w.hooks.on("enemy_killed", lambda world, **k: seen.append(k.get("source")), "t")
    e = Planet(200, 100, C.ORANGE)
    w.add_enemy(e)
    b = Bullet(200, 104, 0, 0)
    b.source = "drone"
    w.add_player_bullet(b, scale=False)
    w.update(InputState())
    assert seen == ["drone"]


def test_bomb_press_during_hitstop_is_not_lost():
    w = _quiet()
    w.request_hitstop(3)
    w.update(InputState(bomb=True))
    assert w.player.bombs == C.PLAYER_START_BOMBS
    for _ in range(3):
        w.update(InputState())
    assert w.player.bombs == C.PLAYER_START_BOMBS - 1


def test_no_graze_after_death():
    w = _quiet()
    w.damage_player(999)
    assert w.game_over
    count = []
    w.hooks.on("graze", lambda world, **k: count.append(1), "t")
    p = w.player
    w.add_enemy_bullet(Bullet(p.x + p.radius + 6, p.y, 0, 0, kind="enemy"))
    w.update(InputState())
    assert not count


def test_boss_part_is_never_frozen():
    w = _quiet()
    boss = create_boss(3)
    part = BossPart(boss, 100, 100)
    w.apply_status(part, "freeze", 30)
    assert "freeze" not in part.status


def test_zero_fire_rate_does_not_crash():
    w = _quiet()
    w.stats.add(Modifier("fire_rate", "mul", 0.0, "t"))
    for _ in range(5):
        w.update(InputState(fire=True))


def test_rocket_splash_skips_direct_target():
    w = _quiet()
    e = Planet(200, 100, C.ORANGE, radius=12)
    e.hp = e.max_hp = 100
    w.add_enemy(e)
    r = Rocket(200, 104)
    w.add_player_bullet(r, scale=False)
    w.update(InputState())
    assert e.hp == 100 - r.damage


def test_new_burn_starts_full_interval():
    w = _quiet()
    e = Planet(200, 100, C.ORANGE, radius=12)
    e.hp = e.max_hp = 100
    w.add_enemy(e)
    e.burn_tick = 29
    w.apply_status(e, "burn", 60)
    w.update(InputState())
    assert e.hp == 100
