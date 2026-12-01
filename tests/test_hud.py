"""Gefechts-HUD: Arcade zeigt SCORE, HI und Combo, das Run-Gefecht blendet sie aus.

Gezeichnet wird gegen eine Pyxel-Attrappe: alle Zeichenfunktionen werden durch einen Rekorder
ersetzt, der die Texte mitschreibt. Kein Fenster nötig.
"""
from __future__ import annotations

import types
from typing import List

import pytest
import pyxel

from orbitstrike import audio
from orbitstrike.hud import HudState, draw_hud
from orbitstrike.world import World


@pytest.fixture
def texts(monkeypatch, tmp_path) -> List[str]:
    for name in ("play_music", "stop_music", "handle_events", "play_sfx"):
        monkeypatch.setattr(audio, name, lambda *a, **k: None)
    monkeypatch.setenv("ORBITSTRIKE_HOME", str(tmp_path))
    seen: List[str] = []

    def record_text(x, y, s, col, *a, **k):
        seen.append(str(s))

    for name in dir(pyxel):
        obj = getattr(pyxel, name, None)
        if isinstance(obj, types.BuiltinFunctionType) or (callable(obj) and not isinstance(obj, type)):
            monkeypatch.setattr(pyxel, name, lambda *a, **k: None)
    monkeypatch.setattr(pyxel, "text", record_text)
    monkeypatch.setattr(pyxel, "frame_count", 0, raising=False)
    return seen


def _world() -> World:
    w = World(seed=1)
    w.score = 49
    w.combo = 3
    return w


def test_arcade_hud_shows_score_hi_and_combo(texts):
    w = _world()
    draw_hud(w, HudState(), 53)
    joined = " ".join(texts)
    assert "SCORE" in texts and "HI 0000053" in joined and "COMBO 3" in joined


def test_hud_without_score_hides_score_hi_and_combo(texts):
    w = _world()
    draw_hud(w, HudState(), 53, show_score=False)
    joined = " ".join(texts)
    assert "SCORE" not in texts and "HI " not in joined and "COMBO" not in joined
    assert any("/" in t for t in texts)          # Lebenspunkte bleiben


def test_run_play_scene_hides_arcade_score(texts):
    from orbitstrike import settings as st
    from orbitstrike.run import meta as M
    from orbitstrike.run.controller import RunController
    from orbitstrike.run.ships import new_run

    class App:
        def __init__(self) -> None:
            self.settings = st.Settings()
            self.meta = M.MetaProgress()
            self.scene = None

        def change(self, scene) -> None:
            self.scene = scene

    app = App()
    ctrl = RunController(app, new_run(1, "starblade", 0), app.meta, auto=True)
    ctrl.choose_node(ctrl.map.choices(None)[0].id)
    scene = app.scene
    scene.world.score = 49
    scene.world.combo = 3
    del texts[:]
    scene.draw()
    joined = " ".join(texts)
    assert "SCORE" not in texts and "HI " not in joined and "COMBO" not in joined
