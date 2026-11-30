from __future__ import annotations

from orbitstrike import director as D
from orbitstrike.bosses import BOSS_COUNT
from orbitstrike.enemies import ENEMY_TYPES
from orbitstrike.entities import Planet
from orbitstrike.input import InputState
from orbitstrike.world import World


def play(world: World, max_frames: int, stop_after_clears: int = 2):
    """Spielt headless: Spieler unverwundbar, Bosse werden nach Erscheinen per damage_enemy getötet.

    Liefert die Liste aller Director-Ereignisse in Reihenfolge.
    """
    log = []
    clears = 0
    inp = InputState()
    for _ in range(max_frames):
        world.player.invuln = 10_000
        world.update(inp)
        for name, data in world.events:
            if name in ("stage_start", "wave_start", "boss_warning", "boss_spawn", "stage_clear"):
                log.append((name, data))
            if name == "stage_clear":
                clears += 1
        boss = world.boss
        if boss is not None and not boss.entering and boss.age > 60:
            world.damage_enemy(boss, boss.hp + 1)
        if clears >= stop_after_clears and world.director.phase == "wave":
            break
    return log


def test_all_scripted_enemy_kinds_exist():
    for stage in D.STAGES:
        assert stage["title"]
        assert len(stage["waves"]) >= 3
        for wave in stage["waves"]:
            for start, kind, count, pattern, params in wave:
                assert kind in ENEMY_TYPES
                assert count >= 1 and start >= 0


def test_two_stages_with_events_in_order():
    w = World(seed=11)
    log = play(w, 30 * 60 * 8)
    names = [n for n, _ in log]
    assert names.count("stage_clear") >= 2
    assert w.director.stage == 3

    # Reihenfolge der ersten Stage
    first = names[: names.index("stage_clear") + 1]
    assert first[0] == "stage_start"
    waves = [d["wave"] for n, d in log[: len(first)] if n == "wave_start"]
    assert waves == list(range(1, len(D.STAGES[0]["waves"]) + 1))
    assert first[-3:] == ["boss_warning", "boss_spawn", "stage_clear"]

    # Daten der Ereignisse
    starts = [d for n, d in log if n == "stage_start"]
    assert starts[0] == {"stage": 1, "title": "OUTER RIM"}
    assert starts[1] == {"stage": 2, "title": "ASTEROID BELT"}
    clears = [d["stage"] for n, d in log if n == "stage_clear"]
    assert clears[:2] == [1, 2]
    warn = [d["name"] for n, d in log if n == "boss_warning"]
    spawn = [d["name"] for n, d in log if n == "boss_spawn"]
    assert warn[:2] == spawn[:2]
    assert w.director.boss_index == 2


def test_boss_warning_comes_before_boss_and_no_spawns_during_boss():
    w = World(seed=3)
    inp = InputState()
    warned_at = None
    for f in range(30 * 60 * 5):
        w.player.invuln = 10_000
        w.update(inp)
        names = [n for n, _ in w.events]
        if "boss_warning" in names:
            warned_at = f
            # Restliche Wellengegner und Planeten verschwinden lassen
            for e in w.enemies:
                e.alive = False
        if "boss_spawn" in names:
            assert warned_at is not None and f - warned_at >= D.WARNING_FRAMES - 1
            break
    assert w.director.boss_active
    for _ in range(300):
        w.player.invuln = 10_000
        w.update(inp)
        assert all(e.is_boss for e in w.enemies), "während des Bosskampfs keine weiteren Gegner"


def test_deterministic_with_same_seed():
    def trace(seed):
        w = World(seed=seed)
        out = []
        for _ in range(2500):
            w.player.invuln = 10_000
            w.update(InputState(fire=True, move_x=0.5))
            out.append((len(w.enemies), len(w.enemy_bullets), w.score, round(sum(e.x for e in w.enemies), 3)))
        return out, w.director.wave

    assert trace(7) == trace(7)


def test_difficulty_scales_and_loops_endlessly():
    d = D.Director()
    d.stage = len(D.STAGES) + 1
    assert d.loop == 1
    assert d.stage_title.endswith("MK2")
    assert d.level > 0
    import random

    easy = D.build_group("gunship", 1, "center", {}, 0, random.Random(1))[0]
    hard = D.build_group("gunship", 1, "center", {}, d.level, random.Random(1))[0]
    assert hard.max_hp > easy.max_hp
    assert hard.interval(95) < easy.interval(95)


def test_boss_index_wraps_with_boss_count():
    w = World(seed=5)
    w.director.boss_index = BOSS_COUNT  # nach dem letzten Boss geht es von vorn los
    w.director.rush = True
    w.score = 10_000
    w.update(InputState())
    assert w.boss is not None


def test_score_rush_spawns_boss_immediately():
    w = World(seed=4)
    w.director.rush = True
    w.score = 1000
    w.update(InputState())
    names = [n for n, _ in w.events]
    assert names.index("stage_start") < names.index("boss_warning") < names.index("boss_spawn")


def test_planets_only_outside_boss_fight():
    w = World(seed=9)
    w.director.rush = True
    w.score = 1000
    for _ in range(600):
        w.player.invuln = 10_000
        w.update(InputState())
        assert not any(isinstance(e, Planet) for e in w.enemies)


def test_score_does_not_skip_stage_in_normal_play():
    # Ein großer Punktesprung (z. B. Boss-Kristall) darf die Wellen nicht überspringen
    w = World(seed=4)
    w.score = 100_000
    for _ in range(30):
        w.update(InputState())
    assert w.boss is None
    assert w.director.phase in ("intro", "wave")
