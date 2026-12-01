from __future__ import annotations

import pytest

from orbitstrike import config as C
from orbitstrike import settings as st
from orbitstrike.world import World


@pytest.fixture(autouse=True)
def home(tmp_path, monkeypatch):
    monkeypatch.setenv("ORBITSTRIKE_HOME", str(tmp_path))
    return tmp_path


def test_defaults_without_file():
    s = st.load()
    assert s == st.Settings()
    assert s.music and s.sfx and s.screenshake and not s.fullscreen
    assert s.difficulty == "normal"
    assert s.difficulty_factor == 1.0
    assert s.player_hp == C.PLAYER_MAX_HP


def test_save_and_load_roundtrip(home):
    s = st.Settings(music=False, sfx=True, screenshake=False, difficulty="hard", fullscreen=True)
    st.save(s)
    assert (home / st.FILENAME).exists()
    assert st.load() == s


@pytest.mark.parametrize("content", ["{kaputt", "[]", "7", ""])
def test_broken_file_gives_defaults(home, content):
    (home / st.FILENAME).write_text(content, encoding="utf-8")
    assert st.load() == st.Settings()


def test_invalid_values_fall_back_individually(home):
    (home / st.FILENAME).write_text('{"music": "nein", "sfx": false, "difficulty": "INSANE"}', encoding="utf-8")
    s = st.load()
    assert s.music is True
    assert s.sfx is False
    assert s.difficulty == "normal"


def test_damage_numbers_default_on_and_roundtrip(home):
    assert st.Settings().damage_numbers is True
    st.save(st.Settings(damage_numbers=False))
    assert st.load().damage_numbers is False
    (home / st.FILENAME).write_text('{"damage_numbers": "aus"}', encoding="utf-8")
    assert st.load().damage_numbers is True


def test_cycle_difficulty_wraps():
    s = st.Settings()
    s.cycle_difficulty()
    assert s.difficulty == "hard"
    s.cycle_difficulty()
    assert s.difficulty == "easy"
    s.cycle_difficulty(-1)
    assert s.difficulty == "hard"


def test_difficulty_affects_world():
    easy, hard = World(seed=1), World(seed=1)
    st.apply_to_world(st.Settings(difficulty="easy", screenshake=False), easy)
    st.apply_to_world(st.Settings(difficulty="hard"), hard)
    assert easy.difficulty < 1.0 < hard.difficulty
    assert easy.player.max_hp > C.PLAYER_MAX_HP > hard.player.max_hp
    assert easy.player.hp == easy.player.max_hp
    assert easy.screenshake is False and hard.screenshake is True
