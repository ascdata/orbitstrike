"""Deterministischer Run-Zufall: je Zweck ein eigener, reproduzierbarer Generator."""
from __future__ import annotations

import random
import zlib


def rng_for(seed: int, *parts: object) -> random.Random:
    """Generator für einen bestimmten Zweck im Run, z. B. rng_for(seed, "map", sector).

    Der Startwert entsteht über crc32 aus "seed:teil1:teil2". Das ist plattformstabil und hängt
    nicht von PYTHONHASHSEED ab. Gleiche Teile ergeben immer dieselbe Folge, verschiedene Teile
    unabhängige Folgen, sodass ein zusätzlicher Wurf an einer Stelle keine andere verschiebt.
    """
    key = ":".join(map(str, (seed,) + parts))
    return random.Random(zlib.crc32(key.encode("utf-8")))
