"""Roguelike-Modus: reine Logik ohne Pyxel-Aufrufe, deterministisch je Seed.

Zufall im Run ausschließlich über rng.rng_for(seed, ...), nie über das Modul random direkt.
"""
from __future__ import annotations
