"""Kodex: Zählung je Reiter, Unentdecktes als ???, Szenen-Navigation headless."""
from __future__ import annotations

import pytest

from orbitstrike import highscores as hs
from orbitstrike import settings as st
from orbitstrike.bosses import BOSS_IDS
from orbitstrike.input import InputState
from orbitstrike.run.encounters import ENEMY_COST
from orbitstrike.run.meta import MetaProgress
from orbitstrike.run.modules import ALL_MODULE_IDS
from orbitstrike.run.ships import SHIP_IDS
from orbitstrike.scenes import codex


@pytest.fixture(autouse=True)
def home(tmp_path, monkeypatch):
    monkeypatch.setenv("ORBITSTRIKE_HOME", str(tmp_path))


def make_meta() -> MetaProgress:
    return MetaProgress(
        ships=["starblade", "ember"],
        seen_modules=["thermal_core", "wingman", "shatter", "gibt_es_nicht"],
        seen_enemies=["drifter", "fighter", "fighter", "bogus"],
        seen_bosses=["galaxy"],
    )


class FakeApp:
    def __init__(self, meta=None) -> None:
        self.settings = st.Settings()
        self.highscores = hs.HighscoreTable()
        self.scene = None
        if meta is not None:
            self.meta = meta

    def change(self, scene) -> None:
        self.scene = scene
        scene.enter()

    def step(self, inp=None, frames=1):
        for _ in range(frames):
            self.scene.update(inp or InputState())


def test_progress_counts_only_known_ids():
    meta = make_meta()
    assert codex.progress(meta, "MODULES") == (3, len(ALL_MODULE_IDS))
    assert codex.progress_text(meta, "MODULES") == "3/43"
    assert codex.progress(meta, "ENEMIES") == (2, len(ENEMY_COST))
    assert codex.progress(meta, "BOSSES") == (1, len(BOSS_IDS))
    assert codex.progress(meta, "SHIPS") == (2, len(SHIP_IDS))


def test_empty_meta():
    meta = MetaProgress()
    assert codex.progress_text(meta, "MODULES") == "0/43"
    assert codex.progress(meta, "SHIPS") == (1, len(SHIP_IDS))  # Startschiff gehört immer dazu


def test_entries_hide_undiscovered():
    meta = make_meta()
    mods = codex.entries(meta, "MODULES")
    assert [e.id for e in mods] == list(ALL_MODULE_IDS)
    by_id = {e.id: e for e in mods}
    assert by_id["thermal_core"].seen and by_id["thermal_core"].name == "THERMAL CORE"
    assert by_id["thermal_core"].detail
    hidden = by_id["singularity"]
    assert not hidden.seen and hidden.name == "???" and hidden.detail == "???"
    bosses = {e.id: e for e in codex.entries(meta, "BOSSES")}
    assert bosses["galaxy"].name == "GALAXY CORE"
    assert bosses["phantom"].name == "???"
    enemies = {e.id: e for e in codex.entries(meta, "ENEMIES")}
    assert set(enemies) == set(ENEMY_COST)
    assert enemies["drifter"].name == "DRIFTER" and enemies["gunship"].name == "???"
    ships = {e.id: e for e in codex.entries(meta, "SHIPS")}
    assert ships["ember"].name == "EMBER" and ships["warden"].name == "???"


def test_all_texts_are_upper_case():
    meta = MetaProgress(seen_modules=list(ALL_MODULE_IDS), seen_enemies=list(ENEMY_COST),
                        seen_bosses=list(BOSS_IDS), ships=list(SHIP_IDS))
    for tab in codex.TABS:
        for e in codex.entries(meta, tab):
            assert e.seen
            assert e.name == e.name.upper() and e.detail == e.detail.upper(), (tab, e.id)
        n, total = codex.progress(meta, tab)
        assert n == total


def test_scene_switches_tabs_and_goes_back():
    from orbitstrike.scenes import TitleScene

    app = FakeApp(make_meta())
    scene = codex.CodexScene(app)
    app.change(scene)
    app.step(frames=5)
    assert scene.tab == "MODULES"
    app.step(InputState(right=True))
    assert scene.tab == "ENEMIES"
    app.step(InputState(left=True))
    app.step(InputState(left=True))
    assert scene.tab == "SHIPS"
    app.step(InputState(down=True))
    app.step(InputState(down=True))
    assert scene.index == 2
    app.step(InputState(up=True))
    assert scene.index == 1
    app.step(InputState(right=True))  # Reiterwechsel setzt die Auswahl zurück
    assert scene.tab == "MODULES" and scene.index == 0
    app.step(InputState(back=True))
    assert isinstance(app.scene, TitleScene)


def test_scene_index_wraps_and_back_to():
    back = object.__new__(codex.CodexScene)  # beliebige Szene als Ziel
    back.enter = lambda: None
    app = FakeApp(make_meta())
    scene = codex.CodexScene(app, back_to=back)
    app.change(scene)
    app.step(frames=5)
    app.step(InputState(up=True))
    assert scene.index == len(ALL_MODULE_IDS) - 1
    app.step(InputState(down=True))
    assert scene.index == 0
    app.step(InputState(back=True))
    assert app.scene is back


def test_scene_clicks_tab():
    app = FakeApp(make_meta())
    scene = codex.CodexScene(app)
    app.change(scene)
    app.step(frames=5)
    x, y, w, h = scene.tab_rect(2)
    app.step(InputState(mouse_x=x + w / 2, mouse_y=y + h / 2, click=True, confirm=True))
    assert scene.tab == "BOSSES"


def test_scene_loads_meta_without_app_meta():
    app = FakeApp()
    scene = codex.CodexScene(app)
    assert scene.meta == MetaProgress()
    assert codex.progress_text(scene.meta, "MODULES") == "0/43"
