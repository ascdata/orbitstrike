"""Parallax-Sternenfeld mit Farbthema je Stage (Nebel und ferner Planet)."""
from __future__ import annotations

import random

import pyxel

from . import config as C

# Thema: (ferne Sterne, mittlere Sterne, Nebelfarbe, Planetfarbe, Planetschatten)
THEMES = [
    (C.DARK_BLUE, C.GRAY, C.NAVY, C.LIGHT_BLUE, C.DARK_BLUE),      # OUTER RIM
    (C.BROWN, C.GRAY, C.BROWN, C.ORANGE, C.BROWN),                 # ASTEROID BELT
    (C.PURPLE, C.PINK, C.PURPLE, C.PINK, C.PURPLE),                # MINEFIELD NEBULA
    (C.NAVY, C.RED, C.NAVY, C.RED, C.BROWN),                       # PIRATE ARMADA
    (C.DARK_BLUE, C.CYAN, C.GREEN, C.LIME, C.GREEN),               # CORE APPROACH
]


class Starfield:
    def __init__(self, rng: random.Random, count: int = 120) -> None:
        self.rng = rng
        # x, y, Ebene (1 = fern, 3 = nah)
        self.stars = [[rng.uniform(0, C.WIDTH), rng.uniform(0, C.HEIGHT), rng.choice([1, 1, 1, 2, 2, 3])] for _ in range(count)]
        self.speed = 1.0
        self.theme = 0
        self.nebulae: list[list[float]] = []   # x, y, Radius
        self.planet: list[float] = []          # x, y, Radius
        self.set_theme(0)

    def set_theme(self, stage: int) -> None:
        """Farbthema und Hintergrundobjekte für die Stage wählen. stage 0 = Titelbild ohne Deko."""
        self.theme = 0 if stage <= 0 else (stage - 1) % len(THEMES)
        if stage <= 0:
            self.nebulae = []
            self.planet = []
            return
        # Eigener Zufall, damit der Spielzufall (world.rng) nicht verschoben wird
        deco = random.Random(stage * 7919)
        self.nebulae = [[deco.uniform(0, C.WIDTH), deco.uniform(-C.HEIGHT, C.HEIGHT), deco.uniform(40, 90)]
                        for _ in range(3)]
        self.planet = [deco.uniform(60, C.WIDTH - 60), deco.uniform(-200, -80), deco.uniform(18, 34)]

    def update(self) -> None:
        for s in self.stars:
            s[1] += s[2] * 0.6 * self.speed
            if s[1] > C.HEIGHT:
                s[0] = self.rng.uniform(0, C.WIDTH)
                s[1] = 0
        for n in self.nebulae:
            n[1] += 0.15 * self.speed
            if n[1] - n[2] > C.HEIGHT:
                n[1] = -n[2] - 40
        if self.planet:
            self.planet[1] += 0.08 * self.speed
            if self.planet[1] - self.planet[2] > C.HEIGHT:
                self.planet[1] = -self.planet[2] - 300

    def draw(self) -> None:  # pragma: no cover
        far, mid, neb, pcol, pshade = THEMES[self.theme]
        if self.nebulae:
            pyxel.dither(0.2)
            for x, y, r in self.nebulae:
                pyxel.circ(x, y, r, neb)
                pyxel.circ(x + r * 0.5, y + r * 0.3, r * 0.6, neb)
            pyxel.dither(1.0)
        if self.planet:
            x, y, r = self.planet
            pyxel.circ(x, y, r, pshade)
            pyxel.circ(x - r * 0.25, y - r * 0.25, r * 0.8, pcol)
            pyxel.dither(0.5)
            pyxel.circ(x + r * 0.2, y + r * 0.2, r * 0.75, pshade)
            pyxel.dither(1.0)
        for x, y, layer in self.stars:
            if layer == 1:
                pyxel.pset(x, y, far)
            elif layer == 2:
                pyxel.pset(x, y, mid)
            else:
                pyxel.pset(x, y, C.WHITE)
                if self.speed > 1.5:
                    pyxel.line(x, y, x, y - 3 * self.speed, C.GRAY)
