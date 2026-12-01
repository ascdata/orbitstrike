"""Meta-Progression: Sternenstaub, Freischaltungen, robuste meta.json."""
from __future__ import annotations

import pytest

from orbitstrike import storage
from orbitstrike.run import meta as M
from orbitstrike.run.ships import SHIPS
from orbitstrike.run.state import RunState

# Kanonische Modulliste mit Tag aus der Spec (None = ohne Tag). Der Abgleich mit der echten
# Registry steht in test_module_lists_match_real_registry.
SPEC_MODULE_TAGS = {
    "thermal_core": "heat", "heat_sink": "heat", "coolant_loop": "heat", "overclock": "heat",
    "vent_nova": "heat", "ember_rounds": "heat",
    "tungsten_tips": "kinetic", "targeting_lens": "kinetic", "hollow_point": "kinetic",
    "rail_accelerator": "kinetic", "twin_barrel": "kinetic", "split_chamber": "kinetic",
    "ammo_printer": "rocket", "payload_plus": "rocket", "kill_reload": "rocket",
    "micro_missiles": "rocket", "cluster_bomb": "rocket",
    "wingman": "drone", "orbit_saw": "drone", "interceptor": "drone", "repair_bot": "drone",
    "drone_link": "drone",
    "capacitor": "shield", "overshield": "shield", "reflector": "shield", "graze_core": "shield",
    "emergency_field": "shield",
    "arc_emitter": "volt", "static_build": "volt", "tesla_hull": "volt", "storm_cell": "volt",
    "cryo_rounds": "cryo", "shatter": "cryo", "frost_wake": "cryo", "absolute_zero": "cryo",
    "salvage_magnet": "scrap", "bounty_chip": "scrap", "compound_interest": "scrap",
    "blood_contract": "scrap",
    "glass_cannon": None, "lucky_star": None, "phoenix_core": None, "singularity": None,
}


@pytest.fixture(autouse=True)
def home(monkeypatch, tmp_path):
    monkeypatch.setenv("ORBITSTRIKE_HOME", str(tmp_path))


def run(ship="starblade", threat=0, status="lost", sector=1, daily=False, **counters) -> RunState:
    return RunState(seed=1, ship_id=ship, threat=threat, status=status, sector=sector, daily=daily,
                    counters=dict(counters))


# ---------------------------------------------------------------------- Module und Pakete


def test_starter_modules_cover_all_tags_and_exist():
    assert len(SPEC_MODULE_TAGS) == 43
    assert set(M.ALL_MODULE_IDS) == set(SPEC_MODULE_TAGS)
    starter = set(M.STARTER_MODULES)
    assert len(M.STARTER_MODULES) == len(starter) == 28
    tags = {SPEC_MODULE_TAGS[m] for m in starter} - {None}
    assert tags == {"heat", "kinetic", "rocket", "drone", "shield", "volt", "cryo", "scrap"}
    packed = [m for ids in M.MODULE_PACKS.values() for m in ids]
    assert set(M.MODULE_PACKS) == {"pack_overload", "pack_swarm", "pack_void"}
    assert all(len(ids) == 5 for ids in M.MODULE_PACKS.values())
    assert len(packed) == len(set(packed)) == 15
    assert not starter & set(packed)
    assert starter | set(packed) == set(SPEC_MODULE_TAGS)
    assert M.PACK_COSTS == {"pack_overload": 200, "pack_swarm": 300, "pack_void": 400}


def test_ship_start_modules_are_starters():
    for ship in SHIPS:
        assert set(ship.start_modules) <= set(M.STARTER_MODULES)


def test_unlocked_modules_grow_with_packs():
    meta = M.MetaProgress()
    assert M.unlocked_modules(meta) == set(M.STARTER_MODULES)
    meta.packs.append("pack_swarm")
    assert M.unlocked_modules(meta) == set(M.STARTER_MODULES) | set(M.MODULE_PACKS["pack_swarm"])


# ---------------------------------------------------------------------- Sternenstaub


def test_stardust_formula():
    # 10 je Gefecht, 25 je Elite, 60 je Boss, mal (1 + 0,15 x Bedrohung)
    assert M.stardust_for(run(combats=4, elites=2, bosses=1)) == 150
    assert M.stardust_for(run(threat=2, combats=4, elites=2, bosses=1)) == 195
    assert M.stardust_for(run(threat=8, combats=10, elites=3, bosses=3)) == round(355 * 2.2)
    assert M.stardust_for(run()) == 0


def test_record_run_credits_and_counts():
    meta = M.MetaProgress(stardust=5)
    dust = M.record_run(meta, run(combats=3, kills=40))
    assert dust == 30 and meta.stardust == 35 and meta.runs == 1 and meta.wins == 0
    assert meta.best["starblade"]["kills"] == 40


def test_record_run_remembers_seen_modules_and_best():
    meta = M.MetaProgress()
    s = run(sector=2, kills=10, combats=1)
    s.modules = ["heat_sink", "heat_sink", "unbekannt"]
    M.record_run(meta, s)
    M.record_run(meta, run(kills=3))
    assert meta.seen_modules == ["heat_sink"]
    assert meta.best["starblade"]["kills"] == 10 and meta.best["starblade"]["sector"] == 2


# ---------------------------------------------------------------------- Freischaltungen


def test_win_unlocks_next_threat_per_ship():
    meta = M.MetaProgress(ships=["starblade", "ember"])
    unlocked = []
    M.record_run(meta, run(status="won", sector=3), unlocked)
    assert meta.max_threat == {"starblade": 1} and meta.wins == 1
    assert "THREAT 1 FOR STARBLADE" in unlocked
    M.record_run(meta, run(status="won", threat=1))
    M.record_run(meta, run(status="won", threat=0))       # tieferer Sieg ändert nichts
    assert M.max_threat_for(meta, "starblade") == 2
    assert M.max_threat_for(meta, "ember") == 0
    M.record_run(meta, run(status="lost", threat=2))
    assert M.max_threat_for(meta, "starblade") == 2


def test_threat_unlock_caps_at_max_and_ignores_daily():
    meta = M.MetaProgress(max_threat={"starblade": 8})
    M.record_run(meta, run(status="won", threat=8))
    assert meta.max_threat["starblade"] == 8
    meta2 = M.MetaProgress()
    M.record_run(meta2, run(status="won", threat=3, daily=True))
    assert M.max_threat_for(meta2, "starblade") == 0


def test_hive_unlocks_on_reaching_sector_two():
    meta = M.MetaProgress()
    M.record_run(meta, run(sector=1))
    assert "hive" not in meta.ships
    unlocked = []
    M.record_run(meta, run(sector=2), unlocked)
    assert "hive" in meta.ships and "SHIP HIVE" in unlocked
    M.record_run(meta, run(sector=3))
    assert meta.ships.count("hive") == 1


def test_buy_ship_and_pack():
    meta = M.MetaProgress(stardust=500)
    assert M.can_unlock(meta, "ship", "warden")          # genau 500
    assert not M.can_unlock(meta, "ship", "hive")        # nur über Regel
    assert not M.can_unlock(meta, "ship", "starblade")   # schon da
    assert M.can_unlock(meta, "ship", "ember")
    assert M.unlock(meta, "ship", "ember") and meta.stardust == 200 and "ember" in meta.ships
    assert not M.can_unlock(meta, "ship", "warden")      # 500 nötig
    assert not M.unlock(meta, "ship", "ember")
    assert not M.can_unlock(meta, "pack", "pack_swarm")
    assert M.unlock(meta, "pack", "pack_overload") and meta.stardust == 0
    assert meta.packs == ["pack_overload"]
    assert not M.can_unlock(meta, "pack", "pack_nope") and not M.can_unlock(meta, "thing", "ember")


# ---------------------------------------------------------------------- Persistenz


def test_meta_roundtrip_and_garbage():
    meta = M.MetaProgress(stardust=77, ships=["starblade", "warden"], packs=["pack_void"],
                          max_threat={"warden": 3}, seen_modules=["wingman"], seen_enemies=["fighter"],
                          seen_bosses=["galaxy_core"], best={"warden": {"kills": 5, "sector": 2}},
                          runs=4, wins=1)
    M.save_meta(meta)
    assert M.load_meta() == meta
    # Kein Inhalt, Müll, falscher Wurzeltyp: Standardwerte
    assert M.load_meta() != M.MetaProgress()
    for garbage in (None, [], "x", 5):
        storage.save_json(M.META_FILE, garbage)
        assert M.load_meta() == M.MetaProgress()


def test_missing_meta_file_gives_defaults():
    assert M.load_meta() == M.MetaProgress()
    assert M.MetaProgress().ships == ["starblade"]


def test_broken_old_meta_starts_and_drops_unknown():
    storage.save_json(M.META_FILE, {
        "stardust": "viel",                                   # falscher Typ: Standard
        "ships": ["warden", "falcon", 3],                     # unbekanntes Schiff, falscher Typ
        "packs": ["pack_swarm", "pack_old"],
        "max_threat": {"warden": 4, "falcon": 2, "ember": "x", "hive": 99},
        "seen_modules": ["wingman", "laser_v1", None],        # unbekannte Modul-ID
        "seen_enemies": "fighter",                            # falscher Typ
        "best": {"warden": {"kills": 3, "name": "x"}, "falcon": {"kills": 1}, "ember": 7},
        "runs": True,                                          # bool zählt nicht als Zahl
        "wins": 2,
        "obsolete_key": 1,                                     # unbekannter Schlüssel
    })
    meta = M.load_meta()
    assert meta.stardust == 0
    assert meta.ships == ["starblade", "warden"]
    assert meta.packs == ["pack_swarm"]
    assert meta.max_threat == {"warden": 4, "hive": 8}
    assert meta.seen_modules == ["wingman"]
    assert meta.seen_enemies == [] and meta.seen_bosses == []
    assert meta.best == {"warden": {"kills": 3}}
    assert meta.runs == 0 and meta.wins == 2


def test_negative_numbers_are_clamped():
    storage.save_json(M.META_FILE, {"stardust": -50, "runs": -1, "max_threat": {"starblade": -2}})
    meta = M.load_meta()
    assert meta.stardust == 0 and meta.runs == 0 and meta.max_threat == {"starblade": 0}


def test_module_lists_match_real_registry():
    # Querschnitt nach dem Merge von Task 6: Meta-Liste, Spec-Tabelle und Registry stimmen überein
    from orbitstrike.run.items import get_item
    from orbitstrike.run.modules import ALL_MODULE_IDS as REGISTRY_IDS

    assert set(M.ALL_MODULE_IDS) == set(REGISTRY_IDS)
    for mid, tag in SPEC_MODULE_TAGS.items():
        assert get_item(mid).tags == ((tag,) if tag else ())
