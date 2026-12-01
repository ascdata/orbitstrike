"""Gefechte: Generator, EncounterDirector und Bosse nach ID."""
from __future__ import annotations

import json

import pytest

from orbitstrike import bosses
from orbitstrike.bosses import BOSS_IDS, PhaseBoss, create_boss, create_boss_by_id
from orbitstrike.director import Director
from orbitstrike.input import InputState
from orbitstrike.run import encounters as E
from orbitstrike.run.encounter_director import EncounterDirector
from orbitstrike.run.encounters import BIOMES, ENEMY_COST, Encounter, generate_encounter, wave_cost
from orbitstrike.world import World

KINDS = ["combat", "elite", "anomaly", "boss"]


# ---------------------------------------------------------------------- Generator


def test_encounter_deterministic_and_within_budget():
    for sector in (1, 2, 3):
        for threat in (0, 2, 8):
            for node in ("r0c0", "r3c2", "r6c1"):
                for kind in ("combat", "elite", "anomaly"):
                    a = generate_encounter(11, sector, node, kind, threat)
                    b = generate_encounter(11, sector, node, kind, threat)
                    assert a == b
                    budget = E.BUDGET_BASE + E.BUDGET_PER_SECTOR * sector + E.BUDGET_ELITE_BONUS * (1 if threat >= 2 else 0)
                    assert 0 < sum(wave_cost(w) for w in a.waves) <= budget
                    assert len(a.waves) == len(E.WAVE_SHARES)
    # anderer Knoten, anderes Gefecht (über mehrere Knoten hinweg mindestens ein Unterschied)
    encs = [generate_encounter(11, 1, f"r{r}c{c}", "combat", 0).waves for r in range(6) for c in range(4)]
    assert len({json.dumps(w) for w in encs}) > 1


def test_encounter_uses_biome_pool_and_costs():
    for sector in (1, 2, 3):
        pool = set(BIOMES[sector]["enemies"])
        for i in range(30):
            enc = generate_encounter(i, sector, f"r{i % 7}c{i % 4}", "combat", 0)
            assert enc.biome == BIOMES[sector]["name"]
            for wave in enc.waves:
                for start, kind, count, pattern, params in wave:
                    assert kind in pool and kind in ENEMY_COST
                    assert count >= 1 and start >= 0
                    assert isinstance(params, dict)


def test_encounter_level_from_row():
    assert generate_encounter(1, 1, "r0c0", "combat", 0).level == pytest.approx(0.0)
    assert generate_encounter(1, 2, "r6c0", "combat", 0).level == pytest.approx(1.5)
    assert generate_encounter(1, 3, "r3c1", "combat", 0).level == pytest.approx(2.25)


def test_encounter_kinds():
    elite = generate_encounter(5, 2, "r3c1", "elite", 0)
    assert 1 <= len(elite.elites) <= 2
    for wave_index, kind, affixes in elite.elites:
        assert 0 <= wave_index < len(elite.waves)
        assert kind in BIOMES[2]["enemies"]
        assert 1 <= len(affixes) <= 2 and len(set(affixes)) == len(affixes)
    anomaly = generate_encounter(5, 1, "r4c1", "anomaly", 0)
    assert anomaly.mutator is not None and anomaly.mutator.upper().replace("_", " ") in anomaly.title
    boss = generate_encounter(5, 1, "boss", "boss", 0)
    assert len(boss.waves) == 1 and boss.boss_id in BIOMES[1]["bosses"]
    combat = generate_encounter(5, 1, "r1c1", "combat", 0)
    assert combat.mutator is None and combat.boss_id is None and combat.elites == []


def test_threat_raises_elites_and_affixes():
    low = sum(len(generate_encounter(s, 2, "r3c0", "elite", 0).elites) for s in range(40))
    high = sum(len(generate_encounter(s, 2, "r3c0", "elite", 2).elites) for s in range(40))
    assert high > low
    for s in range(20):
        for _, _, affixes in generate_encounter(s, 3, "r4c0", "elite", 7).elites:
            assert len(affixes) == 2


def test_sector_boss_pools():
    seen = {1: set(), 2: set(), 3: set()}
    for s in range(60):
        for sector in (1, 2, 3):
            seen[sector].add(generate_encounter(s, sector, "boss", "boss", 0).boss_id)
    assert seen == {1: {"galaxy", "pirate"}, 2: {"swarm", "bastion"}, 3: {"phantom"}}
    assert generate_encounter(1, 3, "boss", "boss", 0).boss_extra_phase
    assert not generate_encounter(1, 1, "boss", "boss", 0).boss_extra_phase
    assert generate_encounter(1, 1, "boss", "boss", 8).boss_extra_phase


def test_encounter_roundtrip_json():
    for kind in KINDS:
        enc = generate_encounter(9, 2, "r2c3" if kind != "boss" else "boss", kind, 3)
        back = Encounter.from_dict(json.loads(json.dumps(enc.to_dict())))
        assert back == enc


# ---------------------------------------------------------------------- Bosse


def test_boss_ids_cover_all_bosses():
    assert set(BOSS_IDS) == {"galaxy", "pirate", "swarm", "bastion", "phantom"}
    assert sorted(c.__name__ for c in BOSS_IDS.values()) == sorted(c.__name__ for c in bosses.BOSSES)
    for boss_id, cls in BOSS_IDS.items():
        b = create_boss_by_id(boss_id, hp_mult=2.0)
        assert type(b) is cls and b.max_hp == pytest.approx(cls.max_hp * 2) and b.hp == b.max_hp


def test_boss_by_id_extra_phase_has_more_phases_and_hp():
    for boss_id, cls in BOSS_IDS.items():
        base = create_boss_by_id(boss_id)
        extra = create_boss_by_id(boss_id, extra_phase=True)
        assert isinstance(extra, cls) and isinstance(extra, PhaseBoss)
        assert extra.phase_count == base.phase_count + 1
        assert extra.max_hp == pytest.approx(base.max_hp * 1.3)
        expected = tuple(round(t + 0.15, 4) for t in cls.phase_thresholds) + (0.15,)
        assert tuple(round(t, 4) for t in extra.phase_thresholds) == expected
        assert extra.title == base.title


@pytest.mark.parametrize("boss_id", sorted(BOSS_IDS))
def test_extra_phase_boss_reaches_overdrive_without_errors(boss_id):
    w = World(seed=4)
    w.director.update = lambda world: None
    boss = create_boss_by_id(boss_id, extra_phase=True)
    w.add_enemy(boss)
    for _ in range(400):
        w.player.invuln = 5
        w.update(InputState())
        if not boss.entering:
            break
    for p in list(boss.parts):
        p.alive = False
    phases = []
    for _ in range(1500):
        w.player.invuln = 5
        if boss.hp > boss.max_hp * 0.1:
            boss.hp -= boss.max_hp * 0.004
        w.update(InputState())
        phases += [d["phase"] for n, d in w.events if n == "boss_phase"]
    assert boss.phase == boss.phase_count
    assert phases[-1] == boss.phase_count
    assert boss.tempo > 1.0


def test_arcade_create_boss_unchanged():
    for i in range(bosses.BOSS_COUNT):
        b = create_boss(i)
        assert type(b) is bosses.BOSSES[i]
        assert b.phase_thresholds == type(b).phase_thresholds


# ---------------------------------------------------------------------- EncounterDirector


def _run_to_end(w: World, frames: int = 9000):
    seen = []
    for _ in range(frames):
        w.player.invuln = 99
        w.update(InputState())
        seen += w.events
        for e in list(w.enemies):
            w.damage_enemy(e, 5)  # alles abschießen
        if w.director.finished:
            break
    return seen


@pytest.mark.parametrize("kind", KINDS)
def test_director_finishes_encounter_headless(kind):
    enc = generate_encounter(3, 1, "r2c1", kind, 0)
    w = World(seed=3, director=EncounterDirector(enc))
    seen = _run_to_end(w)
    assert w.director.finished
    assert [n for n, _ in seen].count("encounter_clear") == 1


@pytest.mark.parametrize("sector", [2, 3])
def test_director_finishes_boss_other_sectors(sector):
    enc = generate_encounter(8, sector, "boss", "boss", 0)
    w = World(seed=8, director=EncounterDirector(enc))
    seen = _run_to_end(w, 12000)
    assert w.director.finished
    names = [n for n, _ in seen]
    assert names.count("boss_spawn") == 1 and names.count("encounter_clear") == 1


def test_director_public_attributes_like_director():
    enc = generate_encounter(3, 2, "r2c1", "combat", 0)
    d = EncounterDirector(enc)
    for attr in ("stage", "stage_name", "stage_title", "boss_active", "phase", "timer", "wave",
                 "wave_count", "boss_index", "level", "rush"):
        assert hasattr(d, attr), attr
        assert hasattr(Director(), attr), attr
    assert d.stage == 2 and d.wave_count == len(E.WAVE_SHARES) and d.level == enc.level
    assert d.stage_title == enc.title and not d.finished


def test_director_hooks_and_events():
    enc = generate_encounter(3, 1, "r3c1", "elite", 0)
    w = World(seed=3, director=EncounterDirector(enc, hp_mult=1.5, bullet_speed=1.2))
    calls = []
    w.hooks.on("combat_start", lambda world: calls.append("start"), source="t")
    w.hooks.on("combat_end", lambda world: calls.append("end"), source="t")
    seen = _run_to_end(w)
    assert calls == ["start", "end"]
    assert w.enemy_hp_mult == 1.5 and w.enemy_bullet_speed == 1.2
    names = [n for n, _ in seen]
    assert names.count("elite_spawn") == len(enc.elites)
    assert names.count("wave_start") == len(E.WAVE_SHARES)
    # nach dem Ende passiert nichts mehr
    for _ in range(100):
        w.update(InputState())
        assert "encounter_clear" not in [n for n, _ in w.events]
    assert not [e for e in w.enemies if e.name != "planet"]


def test_director_waits_for_wave_and_times_out():
    enc = generate_encounter(3, 1, "r2c1", "combat", 0)
    w = World(seed=3, director=EncounterDirector(enc))
    for _ in range(2000):
        w.player.invuln = 99
        w.update(InputState())  # niemand schießt: Wellen kommen nur über die Zeitgrenze
    assert w.director.wave == len(E.WAVE_SHARES)


def test_director_applies_mutator_and_boss_extra_phase():
    enc = generate_encounter(5, 1, "r4c1", "anomaly", 0)
    enc.mutator = "glass"
    w = World(seed=5, director=EncounterDirector(enc))
    w.update(InputState())
    assert w.enemy_damage_mult == 2.0
    benc = generate_encounter(5, 3, "boss", "boss", 0)
    w = World(seed=5, director=EncounterDirector(benc))
    for _ in range(3000):
        w.player.invuln = 99
        w.update(InputState())
        for e in list(w.enemies):
            if not e.is_boss:
                w.damage_enemy(e, 99)
        if w.boss is not None:
            break
    assert w.boss is not None and w.boss.phase_count == 4


def test_elites_spawn_as_elites():
    enc = generate_encounter(3, 2, "r3c1", "elite", 0)
    w = World(seed=3, director=EncounterDirector(enc))
    elites = []
    for _ in range(3000):
        w.player.invuln = 99
        w.update(InputState())
        elites += [e for e in w.enemies if e.elite and e not in elites]
        if len(elites) == len(enc.elites):
            break
    assert len(elites) == len(enc.elites)
    for e, (_, kind, affixes) in zip(elites, enc.elites):
        assert e.name == kind and e.affixes == affixes


def test_director_multiplies_threat_values_on_world():
    enc = generate_encounter(3, 1, "r2c1", "combat", 0)
    w = World(seed=3, director=EncounterDirector(enc))
    w.enemy_hp_mult = 1.5
    w.enemy_bullet_speed = 1.2
    w.update(InputState())
    assert w.enemy_hp_mult == pytest.approx(1.5) and w.enemy_bullet_speed == pytest.approx(1.2)
    w = World(seed=3, director=EncounterDirector(enc, hp_mult=2.0, bullet_speed=1.5))
    w.enemy_hp_mult = 1.5
    w.enemy_bullet_speed = 1.2
    w.update(InputState())
    assert w.enemy_hp_mult == pytest.approx(3.0) and w.enemy_bullet_speed == pytest.approx(1.8)


def test_mutator_hooks_removed_at_encounter_end():
    enc = generate_encounter(5, 1, "r4c1", "anomaly", 0)
    enc.mutator = "bullet_rain"
    w = World(seed=5, director=EncounterDirector(enc))
    w.update(InputState())
    assert "mutator" in {s for entries in w.hooks._hooks.values() for s, _ in entries}
    _run_to_end(w)
    assert w.director.finished
    assert "mutator" not in {s for entries in w.hooks._hooks.values() for s, _ in entries}
    w.enemy_bullets.clear()
    for _ in range(200):
        w.player.invuln = 99
        w.update(InputState())
    assert not w.enemy_bullets
