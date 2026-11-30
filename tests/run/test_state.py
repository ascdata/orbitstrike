"""Run-Zustand: Serialisierung, robuste Wiederherstellung, Speichern."""
from __future__ import annotations

from orbitstrike import storage
from orbitstrike.run.state import RunState, clear_run, load_run, save_run


def test_state_roundtrip():
    s = RunState(seed=7, ship_id="starblade", modules=["heat_sink"], visited=["r0c1"])
    assert RunState.from_dict(s.to_dict()) == s


def test_full_roundtrip_with_all_fields():
    s = RunState(seed=9, ship_id="warden", threat=3, daily=True, sector=2, map_data={"sector": 2, "nodes": {}},
                 position="r3c1", visited=["r0c0", "r1c1"], hp=7.5, max_hp=11.0, scrap=42, rockets=3, bombs=2,
                 shield=1, weapon_kind="laser", weapon_level=3, modules=["heat_sink", "tungsten_tips"],
                 bonus_stats={"damage": 0.08}, draft_pity=2, phoenix_used=True,
                 pending={"node": "r3c1", "kind": "combat"}, counters={"kills": 12}, status="active")
    assert RunState.from_dict(s.to_dict()) == s


def test_to_dict_is_json_safe_copy():
    import json

    s = RunState(seed=1, ship_id="starblade", modules=["heat_sink"])
    d = s.to_dict()
    json.dumps(d)
    d["modules"].append("x")
    assert s.modules == ["heat_sink"]


def test_from_dict_rejects_garbage_and_filters_unknown_modules():
    assert RunState.from_dict("x") is None
    assert RunState.from_dict({"seed": "nope"}) is None
    s = RunState.from_dict({"seed": 1, "ship_id": "starblade", "modules": ["heat_sink", "gone"]}, known_modules={"heat_sink"})
    assert s.modules == ["heat_sink"]


def test_from_dict_missing_fields_get_defaults():
    s = RunState.from_dict({"seed": 5, "ship_id": "ember"})
    assert s is not None and s.hp == 10.0 and s.visited == [] and s.counters["kills"] == 0
    assert s.status == "active" and s.pending is None and s.weapon_kind == "blaster"


def test_from_dict_wrong_types_mean_no_run():
    assert RunState.from_dict(None) is None
    assert RunState.from_dict({"ship_id": "starblade"}) is None
    assert RunState.from_dict({"seed": True, "ship_id": "starblade"}) is None
    assert RunState.from_dict({"seed": 1, "ship_id": 3}) is None
    assert RunState.from_dict({"seed": 1, "ship_id": "starblade", "hp": "voll"}) is None
    assert RunState.from_dict({"seed": 1, "ship_id": "starblade", "modules": "heat_sink"}) is None
    assert RunState.from_dict({"seed": 1, "ship_id": "starblade", "modules": [3]}) is None
    assert RunState.from_dict({"seed": 1, "ship_id": "starblade", "bonus_stats": {"damage": "x"}}) is None
    assert RunState.from_dict({"seed": 1, "ship_id": "starblade", "pending": [1]}) is None


def test_unknown_keys_are_ignored():
    s = RunState.from_dict({"seed": 1, "ship_id": "starblade", "future_field": 3})
    assert s is not None and s.seed == 1


def test_save_load_clear(tmp_path, monkeypatch):
    monkeypatch.setenv("ORBITSTRIKE_HOME", str(tmp_path))
    save_run(RunState(seed=3, ship_id="starblade"))
    assert load_run().seed == 3
    clear_run()
    assert load_run() is None


def test_load_run_with_broken_file(tmp_path, monkeypatch):
    monkeypatch.setenv("ORBITSTRIKE_HOME", str(tmp_path))
    (tmp_path / "run.json").write_text("{kaputt", encoding="utf-8")
    assert load_run() is None
    storage.save_json("run.json", {"seed": 4, "ship_id": "starblade", "modules": ["a", "b"]})
    assert load_run(known_modules={"b"}).modules == ["b"]
