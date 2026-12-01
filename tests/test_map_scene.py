"""Kartenszene headless: Auswahl per Tasten, Maus und Weitergabe an den Controller."""
from __future__ import annotations

import pytest

from orbitstrike import audio
from orbitstrike.input import InputState
from orbitstrike.run.mapgen import generate_map
from orbitstrike.run.state import RunState
from orbitstrike.scenes.map import MapScene


class FakeApp:
    def __init__(self) -> None:
        self.scene = None

    def change(self, scene) -> None:
        self.scene = scene


class FakeController:
    def __init__(self, sector_map) -> None:
        self.map = sector_map
        self.state = RunState(seed=1, ship_id="starblade")
        self.chosen = None
        self.calls = 0

    def choose_node(self, node_id: str) -> None:
        self.chosen = node_id
        self.calls += 1


@pytest.fixture(autouse=True)
def quiet_audio(monkeypatch, tmp_path):
    for name in ("play_music", "stop_music", "handle_events"):
        monkeypatch.setattr(audio, name, lambda *a, **k: None)
    monkeypatch.setenv("ORBITSTRIKE_HOME", str(tmp_path))


def test_map_scene_selects_with_keys():
    ctrl = FakeController(generate_map(1, 1, 0))
    sc = MapScene(FakeApp(), ctrl)
    sc.update(InputState(right=True))
    sc.update(InputState(confirm=True))
    assert ctrl.chosen in [n.id for n in ctrl.map.starts()]


def test_left_right_cycle_through_choices():
    ctrl = FakeController(generate_map(1, 1, 0))
    sc = MapScene(FakeApp(), ctrl)
    starts = [n.id for n in ctrl.map.starts()]
    sc.update(InputState())
    assert sc.selected().id == starts[0]
    sc.update(InputState(right=True))
    assert sc.selected().id == starts[1]
    sc.update(InputState(left=True))
    sc.update(InputState(left=True))
    assert sc.selected().id == starts[-1]
    sc.update(InputState(confirm=True))
    assert ctrl.chosen == starts[-1] and ctrl.calls == 1


def test_choices_follow_position():
    m = generate_map(4, 2, 0)
    ctrl = FakeController(m)
    first = m.starts()[0]
    ctrl.state.position = first.id
    ctrl.state.visited = [first.id]
    sc = MapScene(FakeApp(), ctrl)
    sc.update(InputState(confirm=True))
    assert ctrl.chosen in first.next


def test_mouse_hover_and_click():
    ctrl = FakeController(generate_map(2, 1, 0))
    sc = MapScene(FakeApp(), ctrl)
    target = ctrl.map.starts()[-1]
    x, y = sc.node_pos(target)
    sc.update(InputState(mouse_x=x, mouse_y=y))
    assert sc.selected().id == target.id
    assert ctrl.chosen is None
    sc.update(InputState(mouse_x=x, mouse_y=y, click=True, confirm=True))
    assert ctrl.chosen == target.id


def test_click_into_empty_space_does_nothing():
    ctrl = FakeController(generate_map(2, 1, 0))
    sc = MapScene(FakeApp(), ctrl)
    sc.update(InputState(mouse_x=2, mouse_y=2, click=True, confirm=True))
    assert ctrl.chosen is None


def test_hover_on_non_choice_shows_tooltip_but_cannot_choose():
    m = generate_map(2, 1, 0)
    ctrl = FakeController(m)
    sc = MapScene(FakeApp(), ctrl)
    x, y = sc.node_pos(m.nodes["boss"])
    sc.update(InputState(mouse_x=x, mouse_y=y))
    assert sc.tooltip_node().id == "boss"
    sc.update(InputState(mouse_x=x, mouse_y=y, click=True, confirm=True))
    assert ctrl.chosen is None


def test_no_choices_is_harmless():
    m = generate_map(2, 1, 0)
    ctrl = FakeController(m)
    ctrl.state.position = "boss"
    sc = MapScene(FakeApp(), ctrl)
    sc.update(InputState(right=True))
    sc.update(InputState(confirm=True))
    assert ctrl.chosen is None and sc.selected() is None



def test_index_resets_when_position_changes():
    # Szene bleibt nach choose_node bestehen, die Auswahl in der neuen Reihe startet beim ersten Knoten
    for seed in range(200):
        m = generate_map(seed, 1, 0)
        last = len(m.starts()) - 1
        succ = m.successors(m.starts()[-1].id)
        if last % len(succ) != 0:
            break
    ctrl = FakeController(m)
    sc = MapScene(FakeApp(), ctrl)
    for _ in range(last):
        sc.update(InputState(right=True))
    sc.update(InputState(confirm=True))
    assert ctrl.chosen == m.starts()[-1].id
    ctrl.state.position = ctrl.chosen
    ctrl.state.visited.append(ctrl.chosen)
    sc.update(InputState())
    assert sc.selected().id == succ[0].id


# ---------------------------------------------------------------------- Kartenmenü (ESC)


class MenuController(FakeController):
    def __init__(self, sector_map) -> None:
        super().__init__(sector_map)
        self.saved = 0
        self.abandoned = 0

    def save(self) -> None:
        self.saved += 1

    def abandon(self, result=None) -> None:
        self.abandoned += 1


def open_menu(ctrl):
    app = FakeApp()
    sc = MapScene(app, ctrl)
    sc.update(InputState())
    sc.update(InputState(back=True, pause=True))     # ESC meldet back und pause
    assert sc.menu_open
    return app, sc


def test_escape_opens_menu_and_blocks_map_input():
    ctrl = MenuController(generate_map(1, 1, 0))
    app, sc = open_menu(ctrl)
    assert sc.MENU_ITEMS == ("RESUME", "TITLE", "ABANDON RUN")
    target = ctrl.map.starts()[0]
    x, y = sc.node_pos(target)
    sc.update(InputState(mouse_x=x, mouse_y=y, click=True))
    assert ctrl.chosen is None
    sc.update(InputState(pause=True))                 # P schließt wieder
    assert not sc.menu_open
    sc.update(InputState(back=True))                  # Backspace öffnet auch
    assert sc.menu_open
    sc.update(InputState(confirm=True))               # RESUME
    assert not sc.menu_open and ctrl.chosen is None and app.scene is None


def test_menu_title_keeps_run_saved():
    from orbitstrike.scenes.title import TitleScene

    ctrl = MenuController(generate_map(1, 1, 0))
    app, sc = open_menu(ctrl)
    sc.menu.index = sc.MENU_ITEMS.index("TITLE")
    sc.update(InputState(confirm=True))
    assert isinstance(app.scene, TitleScene)
    assert ctrl.saved == 1 and ctrl.abandoned == 0


def test_menu_abandon_run():
    ctrl = MenuController(generate_map(1, 1, 0))
    app, sc = open_menu(ctrl)
    sc.menu.index = sc.MENU_ITEMS.index("ABANDON RUN")
    sc.update(InputState(confirm=True))
    assert ctrl.abandoned == 1 and ctrl.chosen is None


def test_map_enter_plays_map_music(monkeypatch):
    played = []
    monkeypatch.setattr(audio, "play_music", played.append)
    sc = MapScene(FakeApp(), FakeController(generate_map(1, 1, 0)))
    sc.enter()
    assert played == ["map"]


def test_combat_tooltip_matches_wave_count():
    from orbitstrike.run.encounters import WAVE_SHARES
    from orbitstrike.scenes.map import KIND_INFO

    assert KIND_INFO["combat"][1].startswith(f"{len(WAVE_SHARES)} WAVES")
