"""Bedrohungsstufen: kumulative Werte aus der Spec."""
from __future__ import annotations

from orbitstrike.run import threat as T


def test_threat_values_monotonic():
    levels = range(T.MAX_THREAT + 1)
    for a, b in zip(levels, levels[1:]):
        assert T.enemy_hp_mult(b) >= T.enemy_hp_mult(a)
        assert T.more_elites(b) >= T.more_elites(a)
        assert T.dock_repair_ratio(b) <= T.dock_repair_ratio(a)
        assert T.shop_mult(b) >= T.shop_mult(a)
        assert T.enemy_bullet_speed(b) >= T.enemy_bullet_speed(a)
        assert T.start_hp_delta(b) <= T.start_hp_delta(a)
        assert T.elites_two_affixes(b) >= T.elites_two_affixes(a)
        assert T.boss_extra_phase(b) >= T.boss_extra_phase(a)


def test_threat_zero_is_neutral():
    assert T.enemy_hp_mult(0) == 1.0 and not T.more_elites(0)
    assert T.dock_repair_ratio(0) == 0.5 and T.shop_mult(0) == 1.0
    assert T.enemy_bullet_speed(0) == 1.0 and T.start_hp_delta(0) == 0
    assert not T.elites_two_affixes(0) and not T.boss_extra_phase(0)


def test_threat_steps_from_spec():
    assert T.enemy_hp_mult(1) == 1.15 and not T.more_elites(1)
    assert T.more_elites(2)
    assert T.dock_repair_ratio(2) == 0.5 and T.dock_repair_ratio(3) == 0.3
    assert T.shop_mult(3) == 1.0 and T.shop_mult(4) == 1.25
    assert T.enemy_bullet_speed(4) == 1.0 and T.enemy_bullet_speed(5) == 1.15
    assert T.start_hp_delta(5) == 0 and T.start_hp_delta(6) == -3
    assert not T.elites_two_affixes(6) and T.elites_two_affixes(7)
    assert not T.boss_extra_phase(7) and T.boss_extra_phase(8)


def test_describe_cumulative_and_uppercase():
    assert T.describe(0) == ["NO MODIFIERS"]
    for t in range(1, T.MAX_THREAT + 1):
        lines = T.describe(t)
        assert len(lines) == t
        assert all(line == line.upper() for line in lines)
    assert T.describe(T.MAX_THREAT)[:3] == T.describe(3)


def test_out_of_range_is_clamped():
    assert T.enemy_hp_mult(-1) == 1.0
    assert T.boss_extra_phase(99)
    assert len(T.describe(99)) == T.MAX_THREAT


def test_threat_has_no_second_elite_or_boss_hp_source():
    # Elite-Menge und Boss-HP regelt allein encounters.generate_encounter, sonst wirkt Bedrohung doppelt
    assert not hasattr(T, "extra_elite_chance") and not hasattr(T, "boss_hp_mult")
