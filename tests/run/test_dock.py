"""Dock: genau eine Wahl aus Reparieren, Waffe +1, Modul ausbauen."""
from __future__ import annotations

import pytest

from orbitstrike.run.dock import DOCK_CHOICES, apply_dock, dock_options
from orbitstrike.run.state import RunState


def _state(**kw) -> RunState:
    return RunState(seed=1, ship_id="starblade", **kw)


def test_dock_options_and_apply():
    assert DOCK_CHOICES == ("repair", "upgrade_weapon", "remove_module")
    s = _state(hp=2, max_hp=10, modules=["glass_cannon", "heat_sink"])
    assert dock_options(s) == ["repair", "upgrade_weapon", "remove_module"]
    apply_dock(s, "repair")
    assert s.hp == 6          # GLASS CANNON: Reparatur endet an den effektiven 6 Max-HP
    apply_dock(s, "repair")
    assert s.hp == 6
    apply_dock(s, "upgrade_weapon")
    assert s.weapon_level == 2
    apply_dock(s, "remove_module", "glass_cannon")
    assert s.modules == ["heat_sink"]
    apply_dock(s, "repair")
    assert s.hp == 10


def test_dock_repair_ratio_for_threat():
    s = _state(hp=1, max_hp=10)
    apply_dock(s, "repair", repair_ratio=0.3)
    assert s.hp == pytest.approx(4)


def test_dock_options_hide_impossible():
    s = _state(weapon_kind="swarm", weapon_level=4, modules=[])
    assert dock_options(s) == ["repair"]


def test_apply_dock_rejects_invalid():
    s = _state(modules=["heat_sink"])
    with pytest.raises(ValueError):
        apply_dock(s, "remove_module", "missing")
    with pytest.raises(ValueError):
        apply_dock(s, "remove_module")
    with pytest.raises(ValueError):
        apply_dock(s, "teleport")
    s = _state(weapon_kind="swarm", weapon_level=4)
    with pytest.raises(ValueError):
        apply_dock(s, "upgrade_weapon")
    assert s.weapon_level == 4
