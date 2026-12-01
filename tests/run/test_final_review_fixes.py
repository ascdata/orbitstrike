"""Regressionstests zu den Funden aus dem Gesamtreview des Roguelike-Branches."""
from __future__ import annotations

import pytest

from orbitstrike import audio
from orbitstrike import config as C
from orbitstrike import settings as st
from orbitstrike import storage
from orbitstrike.bosses import Drone, Turret, create_boss_by_id
from orbitstrike.entities import Enemy, Planet
from orbitstrike.input import InputState
from orbitstrike.powerups import Scrap
from orbitstrike.run import affixes as A
from orbitstrike.run import meta as M
from orbitstrike.run.affixes import make_elite
from orbitstrike.run.controller import RunController
from orbitstrike.run.encounter_director import EncounterDirector
from orbitstrike.run.encounters import Encounter
from orbitstrike.run.loadout import apply_loadout
from orbitstrike.run.ships import new_run
from orbitstrike.run.state import load_run, save_run
from orbitstrike.run.stats import Modifier
from orbitstrike.weapons import make_weapon
from orbitstrike.world import World


@pytest.fixture(autouse=True)
def quiet(monkeypatch, tmp_path):
    for name in ("play_music", "stop_music", "handle_events", "play", "play_sfx"):
        if hasattr(audio, name):
            monkeypatch.setattr(audio, name, lambda *a, **k: None)
    monkeypatch.setenv("ORBITSTRIKE_HOME", str(tmp_path))


class Dummy(Enemy):
    name = "dummy"
    radius = 8.0
    score_value = 3

    def __init__(self, x: float = 240.0, y: float = 100.0, hp: float = 100.0) -> None:
        self.max_hp = float(hp)
        super().__init__(x, y)


def arena(module_ids=(), seed: int = 1) -> World:
    w = World(seed=seed)
    w.director.update = lambda world: None
    apply_loadout(w, {}, list(module_ids))
    return w


def names(w: World, name: str) -> list:
    return [d for n, d in w.events if n == name]


# ---------------------------------------------------------------------- 1 Wellen-Timeout


LATE_WAVE = [[0, "drifter", 1, "random", {}], [800, "drifter", 1, "random", {}]]


def _play(enc: Encounter, frames: int = 2000, spawned: set = None) -> list:
    d = EncounterDirector(enc)
    w = World(seed=3, director=d)
    seen = []
    for _ in range(frames):
        w.player.invuln = 10 ** 9
        w.update(InputState())
        seen += [(n, data.get("wave")) for n, data in w.events if n in ("wave_start", "boss_warning")]
        if spawned is not None:
            spawned.update(e.name for e in w.enemies)
        if d.phase in ("cleanup", "done", "boss"):
            break
    return seen


def test_wave_timeout_with_pending_spawns_starts_every_wave_once():
    waves = [LATE_WAVE, [[0, "gunship", 1, "center", {}]], [[0, "asteroid", 1, "random", {}]]]
    spawned: set = set()
    seen = _play(Encounter(kind="combat", sector=1, biome="X", level=0.0, waves=waves), spawned=spawned)
    assert [w for n, w in seen if n == "wave_start"] == [1, 2, 3]
    assert {"drifter", "gunship", "asteroid"} <= spawned


def test_wave_timeout_before_boss_warns_only_once():
    enc = Encounter(kind="boss", sector=1, biome="X", level=0.0, waves=[LATE_WAVE], boss_id="galaxy")
    seen = _play(enc)
    assert [n for n, _ in seen].count("boss_warning") == 1


# ---------------------------------------------------------------------- 2 Feuerrate beim Blaster


def _first_bullet_damage(rate: float, kind: str = "blaster") -> float:
    w = arena()
    w.player.weapon = make_weapon(kind, 1)
    if rate != 1.0:
        w.stats.add(Modifier("fire_rate", "mul", rate, "t"))
    w.update(InputState(fire=True))
    assert w.volley
    return w.volley[0].damage


def test_fire_rate_on_blaster_turns_into_damage():
    assert _first_bullet_damage(1.0) == pytest.approx(1.0)
    assert _first_bullet_damage(1.3) == pytest.approx(1.3)


def test_fire_rate_on_slower_weapons_stays_fire_rate():
    assert _first_bullet_damage(1.3, "spread") == pytest.approx(_first_bullet_damage(1.0, "spread"))


# ---------------------------------------------------------------------- 3 Regeneration je Sekunde


def test_regenerating_heals_two_percent_per_second():
    w = arena()
    e = Dummy(hp=100)
    w.add_enemy(e)
    make_elite(e, ("regenerating",), w)
    e.hp = e.max_hp / 2
    for _ in range(C.FPS):
        w.player.invuln = 99
        w.update(InputState())
    assert e.hp == pytest.approx(e.max_hp * (0.5 + A.REGEN_PER_SECOND), rel=0.01)


# ---------------------------------------------------------------------- 4 EMERGENCY FIELD


def test_emergency_field_not_wasted_when_combat_starts_low():
    w = arena(["emergency_field"])
    p = w.player
    p.hp = p.max_hp * 0.2
    w.hooks.call("combat_start", w)
    for _ in range(5):
        w.update(InputState())
    assert p.invuln == 0
    # tödlicher Treffer rettet weiterhin
    w.damage_player(p.max_hp + 5)
    assert not w.game_over and p.hp == 1


def test_emergency_field_triggers_when_hp_falls_below_threshold():
    w = arena(["emergency_field"])
    p = w.player
    w.hooks.call("combat_start", w)
    w.update(InputState())
    w.damage_player(p.max_hp * 0.8)
    p.invuln = 0
    w.update(InputState())
    assert p.invuln >= 80


# ---------------------------------------------------------------------- 5 Schrott und Kills


def _kill(w: World, e: Enemy) -> None:
    w.add_enemy(e)
    e.hp = 0.5
    w.damage_enemy(e, 10, can_crit=False)
    assert not e.alive


def _scrap(w: World) -> int:
    return sum(1 for p in w.pickups if isinstance(p, Scrap))


def test_run_no_scrap_for_planets_and_boss_parts_and_no_kills_for_boss_spawns():
    w = arena()
    w.scrap_drops = True
    boss = create_boss_by_id("swarm")
    _kill(w, Planet(100, 100, C.ORANGE))
    assert _scrap(w) == 0
    kills = w.kills
    _kill(w, Drone(boss, 200, 100))
    fortress = create_boss_by_id("bastion")
    fortress.entering = False
    _kill(w, Turret(fortress, 0, 0, 0))
    assert _scrap(w) == 0 and w.kills == kills
    _kill(w, Dummy())
    assert _scrap(w) == 1 and w.kills == kills + 1


def test_arcade_boss_parts_still_count_as_kills():
    w = arena()
    _kill(w, Drone(create_boss_by_id("swarm"), 200, 100))
    assert w.kills == 1


# ---------------------------------------------------------------------- 6 kaputte run.json


@pytest.mark.parametrize("key,value", [("ship_id", "ufo"), ("weapon_kind", "nuke")])
def test_unknown_ship_or_weapon_discards_run(key, value):
    state = new_run(1, "starblade", 0)
    setattr(state, key, value)
    save_run(state)

    class App:
        settings = st.Settings()
        scene = None

        def change(self, scene) -> None:
            self.scene = scene

    assert RunController.resume(App(), M.MetaProgress(), start=False) is None
    assert load_run() is None
    assert storage.load_json("run.json", "fehlt") is None


# ---------------------------------------------------------------------- 7 Schadensereignis


def test_damage_event_reports_applied_amount():
    w = arena()
    w.flags["damage_events"] = True
    fortress = create_boss_by_id("bastion")
    t = Turret(fortress, 0, 0, 0)
    w.add_enemy(t)
    w.damage_enemy(t, 3, can_crit=False)        # Festung fliegt noch ein, Treffer verpufft
    assert names(w, "damage") == []
    fortress.entering = False
    w.damage_enemy(t, 8, can_crit=False)        # Turm kappt auf 5
    assert [d["amount"] for d in names(w, "damage")] == [pytest.approx(Turret.max_hit)]


# ---------------------------------------------------------------------- 8 Hinweis in den Einstellungen


def test_settings_hint_in_run_mentions_threat():
    from orbitstrike.scenes.settings_scene import SettingsScene

    class Back:
        world = object()

    class RunBack(Back):
        controller = object()

    class App:
        settings = st.Settings()

    assert "NEXT RUN" in SettingsScene(App(), back_to=Back()).footer
    run_hint = SettingsScene(App(), back_to=RunBack()).footer
    assert "THREAT" in run_hint and "DIFFICULTY APPLIES" not in run_hint
