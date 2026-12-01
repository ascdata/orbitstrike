"""Schiffe und Run-Start."""
from __future__ import annotations

import pytest

from orbitstrike.run.ships import SHIPS, get_ship, new_run
from orbitstrike.weapons import WEAPON_KINDS


def test_four_ships_from_spec():
    table = {s.id: (s.hp, s.weapon_kind, s.start_modules, s.speed) for s in SHIPS}
    assert table == {
        "starblade": (10, "blaster", (), 1.0),
        "ember": (11, "spread", ("thermal_core",), 1.1),
        "warden": (13, "laser", ("capacitor",), 0.85),
        "hive": (8, "swarm", ("wingman",), 1.0),
    }


def test_ship_unlock_conditions():
    assert get_ship("starblade").unlock_cost == 0 and get_ship("starblade").unlock_rule is None
    assert get_ship("ember").unlock_cost == 300
    assert get_ship("warden").unlock_cost == 500
    assert get_ship("hive").unlock_rule == "reach_sector_2"


def test_base_stats_and_weapons():
    for ship in SHIPS:
        assert ship.base_stats["crit_chance"] == 0.05
        assert ship.base_stats["move_speed"] == ship.speed
        assert ship.weapon_kind in WEAPON_KINDS
        assert 0 <= ship.color <= 15


def test_get_ship_unknown_raises():
    with pytest.raises(KeyError):
        get_ship("nope")


def test_new_run_applies_ship_and_threat():
    s = new_run(1, "warden", 6)
    assert s.max_hp == 13 - 3 and s.hp == s.max_hp
    assert s.weapon_kind == "laser" and "capacitor" in s.modules
    assert s.threat == 6 and s.seed == 1 and s.ship_id == "warden" and not s.daily


def test_new_run_low_threat_keeps_hp_and_modules_are_copies():
    a = new_run(5, "ember", 5, daily=True)
    assert a.max_hp == 11 and a.daily and a.modules == ["thermal_core"]
    a.modules.append("x")
    assert new_run(5, "ember", 5).modules == ["thermal_core"]


def test_new_run_clamps_threat():
    assert new_run(1, "starblade", 99).threat == 8
    assert new_run(1, "starblade", -3).threat == 0


def test_base_stats_are_read_only():
    ship = get_ship("ember")
    with pytest.raises(TypeError):
        ship.base_stats["move_speed"] = 9.0  # type: ignore[index]
    new_run(1, "ember", 0)
    assert get_ship("ember").base_stats["move_speed"] == 1.1


def test_ember_extra_stats_reach_combat_base():
    # Spread hat kurze Reichweite: EMBER bekommt schnellere Kugeln und mehr Schaden
    from orbitstrike.run.stats import combine_base

    base = combine_base(get_ship("ember").base_stats)
    assert base["projectile_speed"] == 2.2 and base["damage"] == 1.2
    assert combine_base(get_ship("starblade").base_stats)["damage"] == 1.0
