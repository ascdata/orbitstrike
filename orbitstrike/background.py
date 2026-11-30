"""Parallax-Sternenfeld."""
from __future__ import annotations

import random

import pyxel

from . import config as C


class Starfield:
    def __init__(self, rng: random.Random, count: int = 120) -> None:
        self.rng = rng
        # x, y, Ebene (1 = fern, 3 = nah)
        self.stars = [[rng.uniform(0, C.WIDTH), rng.uniform(0, C.HEIGHT), rng.choice([1, 1, 1, 2, 2, 3])] for _ in range(count)]
        self.speed = 1.0

    def update(self) -> None:
        for s in self.stars:
            s[1] += s[2] * 0.6 * self.speed
            if s[1] > C.HEIGHT:
                s[0] = self.rng.uniform(0, C.WIDTH)
                s[1] = 0

    def draw(self) -> None:  # pragma: no cover
        for x, y, layer in self.stars:
            if layer == 1:
                pyxel.pset(x, y, C.DARK_BLUE)
            elif layer == 2:
                pyxel.pset(x, y, C.GRAY)
            else:
                pyxel.pset(x, y, C.WHITE)
                if self.speed > 1.5:
                    pyxel.line(x, y, x, y - 3 * self.speed, C.GRAY)
