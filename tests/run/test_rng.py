"""Deterministischer Run-Zufall."""
from __future__ import annotations

import random
import zlib

from orbitstrike.run.rng import rng_for


def test_rng_for_is_stable_and_independent():
    a = rng_for(42, "map", 1).random()
    assert a == rng_for(42, "map", 1).random()
    assert a != rng_for(42, "map", 2).random()


def test_rng_for_known_value_is_platform_stable():
    # crc32 über "7:enc:1:r2c1", unabhängig von PYTHONHASHSEED
    expected = random.Random(zlib.crc32(b"7:enc:1:r2c1")).random()
    assert rng_for(7, "enc", 1, "r2c1").random() == expected


def test_rng_for_separates_parts():
    assert rng_for(1, "ab").random() != rng_for(1, "a", "b").random()
