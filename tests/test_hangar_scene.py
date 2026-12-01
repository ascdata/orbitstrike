"""Hangar headless: Schiffswahl, Bedrohung, Seed, Start, Tagesrun, Freischaltungen."""
from __future__ import annotations

import datetime
import random

import pytest

from orbitstrike import audio
from orbitstrike.input import InputState
from orbitstrike.run import meta as M
from orbitstrike.scenes.hangar import HangarScene, UnlockScene


class FakeApp:
    def __init__(self, with_start: bool = True) -> None:
        self.scene = None
        self.started = []
        if with_start:
            self.start_run = self.started.append

    def change(self, scene) -> None:
        self.scene = scene
        scene.enter()

    def step(self, inp: InputState = None, frames: int = 1) -> None:
        for _ in range(frames):
            self.scene.update(inp or InputState())


@pytest.fixture(autouse=True)
def quiet(monkeypatch, tmp_path):
    for name in ("play_music", "stop_music", "handle_events", "play"):
        if hasattr(audio, name):
            monkeypatch.setattr(audio, name, lambda *a, **k: None)
    monkeypatch.setenv("ORBITSTRIKE_HOME", str(tmp_path))


def hangar(meta=None, with_start=True, **kw) -> tuple:
    app = FakeApp(with_start)
    scene = HangarScene(app, meta=meta or M.MetaProgress(), **kw)
    app.change(scene)
    app.step(frames=10)
    return app, scene


def goto(app, scene, row: str) -> None:
    for _ in range(len(scene.ROWS)):
        if scene.ROWS[scene.menu.index] == row:
            return
        app.step(InputState(down=True))
    raise AssertionError(row)


def test_hangar_starts_run_with_selected_ship_threat_and_seed():
    meta = M.MetaProgress(ships=["starblade", "ember"], max_threat={"ember": 2})
    app, scene = hangar(meta)
    goto(app, scene, "ship")
    app.step(InputState(right=True))
    assert scene.ship.id == "ember"
    goto(app, scene, "threat")
    for _ in range(5):
        app.step(InputState(right=True))
    assert scene.threat == 2                       # nicht über die Freischaltung hinaus
    goto(app, scene, "seed")
    app.step(InputState(text="42"))
    app.step(InputState(text="7"))
    app.step(InputState(back=True))                # löscht die letzte Ziffer
    assert scene.seed_text == "42"
    goto(app, scene, "start")
    app.step(InputState(confirm=True))
    (state,) = app.started
    assert (state.seed, state.ship_id, state.threat, state.daily) == (42, "ember", 2, False)
    assert state.max_hp == 11 and state.modules == ["thermal_core"]


def test_hangar_locked_ship_cannot_start():
    app, scene = hangar(M.MetaProgress(stardust=0))
    goto(app, scene, "ship")
    app.step(InputState(right=True))
    assert scene.ship.id == "ember" and scene.locked
    goto(app, scene, "start")
    app.step(InputState(confirm=True))
    assert app.started == [] and scene.message
    assert scene.threat == 0


def test_empty_seed_draws_random_seed():
    app, scene = hangar(seed_rng=random.Random(5))
    goto(app, scene, "start")
    app.step(InputState(confirm=True))
    expected = random.Random(5).randrange(1, M_SEED_LIMIT())
    assert app.started[0].seed == expected


def M_SEED_LIMIT() -> int:
    from orbitstrike.scenes import hangar as H

    return H.SEED_LIMIT


def test_switching_ship_clamps_threat():
    meta = M.MetaProgress(ships=["starblade", "ember"], max_threat={"starblade": 3})
    app, scene = hangar(meta)
    goto(app, scene, "threat")
    app.step(InputState(right=True), frames=3)
    assert scene.threat == 3
    goto(app, scene, "ship")
    app.step(InputState(right=True))
    assert scene.threat == 0


def test_daily_run_uses_date():
    app, scene = hangar(today=lambda: datetime.date(2026, 12, 1))
    goto(app, scene, "daily")
    app.step(InputState(confirm=True))
    (state,) = app.started
    assert state.seed == 20261201 and state.daily and state.threat == 3


def test_without_start_run_hook_shows_message():
    app, scene = hangar(with_start=False)
    goto(app, scene, "start")
    app.step(InputState(confirm=True))
    assert app.scene is scene and scene.message


def test_unlocks_buy_pack_and_back():
    meta = M.MetaProgress(stardust=250)
    app, scene = hangar(meta)
    goto(app, scene, "unlocks")
    app.step(InputState(confirm=True))
    shop = app.scene
    assert isinstance(shop, UnlockScene)
    app.step(frames=10)
    keys = [entry for entry in shop.entries]
    shop.menu.index = keys.index(("pack", "pack_overload"))
    app.step(InputState(confirm=True))
    assert meta.packs == ["pack_overload"] and meta.stardust == 50
    assert M.load_meta().packs == ["pack_overload"]          # sofort gespeichert
    shop.menu.index = keys.index(("ship", "ember"))
    app.step(InputState(confirm=True))
    assert "ember" not in meta.ships
    app.step(InputState(back=True))
    assert app.scene is scene


def test_back_leaves_to_given_scene():
    target = object.__new__(HangarScene)
    target.enter = lambda: None
    app, scene = hangar(back_to=target)
    goto(app, scene, "back")
    app.step(InputState(confirm=True))
    assert app.scene is target


def test_broken_meta_file_still_opens(tmp_path):
    (tmp_path / "meta.json").write_text("{kaputt", encoding="utf-8")
    app = FakeApp()
    scene = HangarScene(app)
    app.change(scene)
    app.step(frames=10)
    assert scene.meta == M.MetaProgress()


def test_letters_on_seed_row_do_not_block_navigation():
    app, scene = hangar()
    goto(app, scene, "seed")
    app.step(InputState(down=True, text="S"))      # S ist zugleich Menütaste
    assert scene.ROWS[scene.menu.index] == "start" and scene.seed_text == ""


def test_escape_on_seed_row_leaves_hangar():
    target = object.__new__(HangarScene)
    target.enter = lambda: None
    for typed in ("", "12"):
        app, scene = hangar(back_to=target)
        goto(app, scene, "seed")
        if typed:
            app.step(InputState(text=typed))
        app.step(InputState(back=True, pause=True))  # ESC meldet back und pause
        assert app.scene is target


def test_start_asks_before_overwriting_active_run():
    from orbitstrike.run.ships import new_run
    from orbitstrike.run.state import save_run
    from orbitstrike.scenes.confirm import ConfirmScene

    save_run(new_run(1, "starblade", 0))
    app, scene = hangar()
    goto(app, scene, "start")
    app.step(InputState(confirm=True))
    assert isinstance(app.scene, ConfirmScene) and not app.started
    assert app.scene.question == "OVERWRITE CURRENT RUN?"
    app.step(frames=10)
    app.step(InputState(back=True, pause=True))      # ESC heißt NO
    assert app.scene is scene and not app.started
    app.step(frames=2)
    goto(app, scene, "daily")
    app.step(InputState(confirm=True))
    confirm = app.scene
    assert isinstance(confirm, ConfirmScene)
    app.step(frames=10)
    confirm.menu.index = confirm.ITEMS.index("YES")
    app.step(InputState(confirm=True))
    assert len(app.started) == 1 and app.started[0].daily


def test_start_without_saved_run_does_not_ask():
    app, scene = hangar()
    goto(app, scene, "start")
    app.step(InputState(confirm=True))
    assert len(app.started) == 1
