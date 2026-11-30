from __future__ import annotations

from orbitstrike import config as C
from orbitstrike.entities import Planet
from orbitstrike.input import InputState
from orbitstrike.world import World


def run(world: World, frames: int, inp: InputState | None = None) -> None:
    inp = inp or InputState()
    for _ in range(frames):
        world.update(inp)


def test_world_runs_headless_for_a_while():
    w = World(seed=1)
    run(w, 600, InputState(fire=True, move_x=1.0))
    assert w.frame == 600


def test_shooting_kills_planet_and_scores():
    w = World(seed=2)
    w.director.update = lambda world: None  # keine Zufallsspawns
    w.add_enemy(Planet(w.player.x, w.player.y - 80, C.ORANGE))
    run(w, 40, InputState(fire=True))
    assert w.score >= 1
    assert w.kills == 1


def test_contact_damage_and_game_over():
    w = World(seed=3)
    w.director.update = lambda world: None
    for _ in range(20):
        w.player.invuln = 0
        w.add_enemy(Planet(w.player.x, w.player.y, C.ORANGE))
        run(w, 1)
        if w.game_over:
            break
    assert w.game_over


def test_boss_spawns_after_score_threshold():
    w = World(seed=4)
    w.director.rush = True
    w.score = 1000
    run(w, 2)
    assert w.boss is not None
    assert any(name == "boss_spawn" for name, _ in w.events) or w.director.boss_active


def test_bomb_clears_bullets():
    w = World(seed=5)
    run(w, 1)
    from orbitstrike.entities import Bullet

    w.add_enemy_bullet(Bullet(10, 10, 0, 1, kind="enemy"))
    run(w, 1, InputState(bomb=True))
    assert not w.enemy_bullets
    assert w.player.bombs == C.PLAYER_START_BOMBS - 1
