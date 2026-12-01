"""Szenenübergänge headless: ein schlankes App-Ersatzobjekt statt pyxel.init."""
from __future__ import annotations

import pytest

from orbitstrike import audio, scenes
from orbitstrike import highscores as hs
from orbitstrike import settings as st
from orbitstrike.hud import HudState
from orbitstrike.input import InputState


class FakeApp:
    def __init__(self) -> None:
        self.settings = st.Settings()
        self.highscores = hs.HighscoreTable()
        self.last_name = "AAA"
        self.scene = None
        self.quitted = False
        self.applied = 0
        self.saved_settings = 0
        self.saved_scores = 0

    def change(self, scene) -> None:
        self.scene = scene
        scene.enter()

    def quit(self) -> None:
        self.quitted = True

    def apply_settings(self) -> None:
        self.applied += 1

    def save_settings(self) -> None:
        self.saved_settings += 1

    def save_highscores(self) -> None:
        self.saved_scores += 1

    def step(self, inp: InputState = None, frames: int = 1) -> None:
        for _ in range(frames):
            self.scene.update(inp or InputState())


@pytest.fixture(autouse=True)
def quiet_audio(monkeypatch, tmp_path):
    # Audio ruft Pyxel auf; ohne pyxel.init stummschalten
    for name in ("play_music", "stop_music", "handle_events"):
        monkeypatch.setattr(audio, name, lambda *a, **k: None)
    monkeypatch.setenv("ORBITSTRIKE_HOME", str(tmp_path))


@pytest.fixture
def app():
    a = FakeApp()
    a.change(scenes.TitleScene(a))
    a.step(frames=10)
    # ARCADE vorwählen: die Tests starten das Arcade-Spiel per Enter wie früher über START
    a.scene.menu.index = a.scene.items.index("ARCADE")
    return a


def select(app, label: str) -> None:
    menu = app.scene.menu
    index = app.scene.items.index(label)
    while menu.index != index:
        app.step(InputState(down=True))
    app.step(InputState(confirm=True))


def test_title_start_goes_to_play(app):
    app.step(InputState(confirm=True))
    assert isinstance(app.scene, scenes.PlayScene)
    assert not app.scene.demo


def test_title_menu_entries(app):
    title = app.scene
    select(app, "HIGHSCORES")
    assert isinstance(app.scene, scenes.HighscoreScene)
    app.step(frames=10)
    app.step(InputState(back=True))
    assert app.scene is title
    select(app, "HOW TO PLAY")
    assert isinstance(app.scene, scenes.HelpScene)
    app.step(frames=10)
    app.step(InputState(confirm=True))
    assert app.scene is title
    select(app, "QUIT")
    assert app.quitted


def test_back_on_title_jumps_to_quit(app):
    app.step(InputState(back=True))
    assert app.scene.menu.label(app.scene.menu.index) == "QUIT"
    assert not app.quitted


def test_mouse_hover_and_click(app):
    menu = app.scene.menu
    settings = app.scene.items.index("SETTINGS")
    x, y, w, h = menu.rect(settings)
    app.step(InputState(mouse_x=x + w / 2, mouse_y=y + h / 2))
    assert menu.index == settings
    # Klick ins Leere löst nichts aus
    app.step(InputState(mouse_x=2, mouse_y=2, click=True, confirm=True))
    assert isinstance(app.scene, scenes.TitleScene)
    app.step(InputState(mouse_x=x + w / 2, mouse_y=y + h / 2, click=True, confirm=True))
    assert isinstance(app.scene, scenes.SettingsScene)


def test_settings_toggle_and_back(app):
    title = app.scene
    select(app, "SETTINGS")
    sc = app.scene
    app.step(frames=5)
    app.step(InputState(confirm=True))  # MUSIC
    assert app.settings.music is False
    app.step(InputState(down=True))
    app.step(InputState(down=True))
    app.step(InputState(down=True))
    app.step(InputState(right=True))  # DIFFICULTY
    assert app.settings.difficulty == "hard"
    assert app.saved_settings == 2 and app.applied == 2
    assert "HARD" in sc.menu.label(3)
    app.step(InputState(back=True))
    assert app.scene is title


def test_attract_demo_starts_and_ends_on_input(app):
    app.step(frames=scenes.ATTRACT_DELAY + 2)
    assert isinstance(app.scene, scenes.PlayScene) and app.scene.demo
    app.step(frames=30)
    assert app.scene.world.frame >= 30
    app.step(InputState(confirm=True))
    assert isinstance(app.scene, scenes.TitleScene)


def test_pause_menu_and_settings_return(app):
    app.step(InputState(confirm=True))
    play = app.scene
    app.step(frames=5)
    app.step(InputState(pause=True))
    assert play.paused
    frame = play.world.frame
    app.step(frames=5)
    assert play.world.frame == frame  # pausiert läuft nichts weiter
    app.step(InputState(down=True))
    app.step(InputState(confirm=True))
    assert isinstance(app.scene, scenes.SettingsScene)
    app.step(frames=5)
    app.step(InputState(down=True))
    app.step(InputState(down=True))
    app.step(InputState(confirm=True))  # SCREENSHAKE aus, wirkt sofort
    assert play.world.screenshake is False
    app.step(InputState(back=True))
    assert app.scene is play and play.paused
    app.step(InputState(pause=True))
    assert not play.paused
    app.step(InputState(pause=True))
    app.step(InputState(down=True))
    app.step(InputState(down=True))
    app.step(InputState(confirm=True))
    assert isinstance(app.scene, scenes.TitleScene)


def test_settings_damage_numbers_toggle_reaches_juice(app):
    from orbitstrike.juice import JuiceLayer

    app.step(InputState(confirm=True))
    play = app.scene
    play.juice = JuiceLayer(damage_numbers=app.settings.damage_numbers)
    sc = scenes.SettingsScene(app, back_to=play)
    app.change(sc)
    app.step(frames=5)
    i = sc.keys.index("damage_numbers")
    assert "DAMAGE NUMBERS" in sc.menu.label(i) and "ON" in sc.menu.label(i)
    while sc.menu.index != i:
        app.step(InputState(down=True))
    app.step(InputState(confirm=True))
    assert app.settings.damage_numbers is False
    assert play.juice.damage_numbers is False
    assert "OFF" in sc.menu.label(i)


def test_difficulty_applied_on_start(app):
    app.settings.difficulty = "easy"
    app.step(InputState(confirm=True))
    assert app.scene.world.player.max_hp == st.DIFFICULTY_HP["easy"]
    assert app.scene.world.difficulty == st.DIFFICULTY_FACTOR["easy"]


def _game_over(app, score: int):
    app.step(InputState(confirm=True))
    play = app.scene
    play.world.score = score
    play.world.director.update = lambda world: None
    play.world.player.hp = 0.5
    play.world.player.invuln = 0
    play.world.damage_player(1)
    assert play.world.game_over
    app.step(frames=62)
    assert isinstance(app.scene, scenes.GameOverScene)
    return app.scene


def test_game_over_with_new_highscore(app):
    over = _game_over(app, 777)
    assert over.phase == "entry"
    app.step(frames=31)
    app.step(InputState(text="ZED"))
    app.step(InputState(confirm=True))
    assert over.phase == "result"
    assert over.highlight == 0
    assert app.highscores.entries[0].name == "ZED"
    assert app.highscores.entries[0].score == 777
    assert app.saved_scores == 1 and app.last_name == "ZED"
    app.step(InputState(confirm=True))  # noch gesperrt
    assert app.scene is over
    app.step(frames=11)
    app.step(InputState(confirm=True))
    assert isinstance(app.scene, scenes.PlayScene)


def test_game_over_without_highscore_goes_to_title(app):
    for i in range(10):
        app.highscores.insert(hs.Entry("TOP", 10000 + i))
    over = _game_over(app, 5)
    assert over.phase == "result" and over.entry is None
    app.step(frames=31)
    app.step(InputState(back=True))
    assert isinstance(app.scene, scenes.TitleScene)
    assert app.saved_scores == 0


def test_stats_and_time_format(app):
    over = _game_over(app, 0)
    labels = dict(over.stats)
    assert labels["SCORE"] == "0000000"
    assert scenes.format_time(30 * 125) == "02:05"


def test_hud_banners_from_events():
    h = HudState()

    class W:
        score = 0
        director = None
        events = [("stage_start", {"stage": 2, "title": "Asteroid Belt"}), ("boss_warning", {"name": "Hydra"})]

    w = W()
    h.update(w)
    assert h.banner.kind == "warning" and h.banner.sub == "HYDRA"
    w.events = []
    for _ in range(h.banner.duration):
        h.update(w)
    assert h.banner.kind == "stage" and h.banner.title == "STAGE 2" and h.banner.sub == "ASTEROID BELT"
    w.events = [("stage_clear", {"stage": 2}), ("boss_phase", {"phase": 2})]
    h.update(w)
    assert [b.kind for b in h.banners][-2:] == ["clear", "phase"]
    assert h.boss_phase == 2
    w.score = 100
    for _ in range(40):
        h.update(w)
    assert h.shown_score == 100


def test_play_scene_emits_stage_intro(app):
    app.step(InputState(confirm=True))
    app.step()
    assert app.scene.hud.banner is not None
    assert app.scene.hud.banner.kind == "stage"


def test_help_pages_switch_with_left_right(app):
    from orbitstrike.scenes.help import PAGES

    select(app, "HOW TO PLAY")
    help_scene = app.scene
    app.step(frames=10)
    app.step(InputState(right=True))
    assert app.scene is help_scene and help_scene.page == 1
    assert PAGES[1][0] == "RUN BASICS"
    app.step(InputState(right=True))
    assert help_scene.page == 0
    app.step(InputState(left=True))
    assert help_scene.page == len(PAGES) - 1
