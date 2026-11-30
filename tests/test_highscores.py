from __future__ import annotations

import json

import pytest

from orbitstrike import highscores as hs
from orbitstrike.input import InputState


@pytest.fixture(autouse=True)
def home(tmp_path, monkeypatch):
    monkeypatch.setenv("ORBITSTRIKE_HOME", str(tmp_path))
    return tmp_path


def test_insert_sorts_descending_and_returns_rank():
    t = hs.HighscoreTable()
    assert t.insert(hs.Entry("AAA", 100)) == 0
    assert t.insert(hs.Entry("BBB", 300)) == 0
    assert t.insert(hs.Entry("CCC", 200)) == 1
    assert [e.score for e in t.entries] == [300, 200, 100]
    assert t.best == 300


def test_tie_keeps_older_entry_first():
    t = hs.HighscoreTable()
    t.insert(hs.Entry("OLD", 100))
    assert t.insert(hs.Entry("NEW", 100)) == 1
    assert [e.name for e in t.entries] == ["OLD", "NEW"]


def test_top_ten_limit():
    t = hs.HighscoreTable()
    for i in range(1, 15):
        t.insert(hs.Entry("P%02d" % i, i * 10))
    assert len(t.entries) == hs.MAX_ENTRIES
    assert t.entries[-1].score == 50
    assert not t.qualifies(50)
    assert t.qualifies(51)
    assert t.insert(hs.Entry("LOW", 20)) is None
    assert t.rank_for(1000) == 0
    assert t.rank_for(55) == 9


def test_zero_score_never_qualifies():
    assert not hs.HighscoreTable().qualifies(0)


def test_names_are_cleaned():
    assert hs.clean_name("ab") == "AB "
    assert hs.clean_name("x!yz") == "X Y"
    assert hs.clean_name("") == "???"
    assert hs.clean_name(None) == "???"


def test_save_and_load_roundtrip(home):
    t = hs.HighscoreTable()
    t.insert(hs.Entry("ACE", 1234, stage=3, date="2026-11-30"))
    hs.save(t)
    assert (home / hs.FILENAME).exists()
    loaded = hs.load()
    assert len(loaded.entries) == 1
    e = loaded.entries[0]
    assert (e.name, e.score, e.stage, e.date) == ("ACE", 1234, 3, "2026-11-30")


@pytest.mark.parametrize("content", ["{kaputt", "", "42", '"text"', '{"x": 1}', "null"])
def test_broken_file_gives_empty_table(home, content):
    (home / hs.FILENAME).write_text(content, encoding="utf-8")
    assert hs.load().entries == []


def test_invalid_entries_are_skipped_and_resorted(home):
    data = [
        {"name": "LOW", "score": 5, "stage": 1, "date": "2026-01-01"},
        {"name": "BAD", "score": "viel"},
        "unsinn",
        {"name": "NEG", "score": -3},
        {"name": "hi", "score": 99.0, "stage": "x"},
        {"name": "TRU", "score": True},
    ] + [{"name": "Z%d" % i, "score": i} for i in range(20)]
    (home / hs.FILENAME).write_text(json.dumps(data), encoding="utf-8")
    t = hs.load()
    assert len(t.entries) == hs.MAX_ENTRIES
    assert t.entries[0].name == "HI "
    assert t.entries[0].stage == 1
    scores = [e.score for e in t.entries]
    assert scores == sorted(scores, reverse=True)


def test_name_entry_arcade_controls():
    n = hs.NameEntry("AAA")
    n.update(InputState(up=True))
    assert n.chars[0] == "B"
    n.update(InputState(down=True))
    n.update(InputState(down=True))
    assert n.chars[0] == " "  # rückwärts über den Anfang des Alphabets
    n.update(InputState(right=True))
    n.update(InputState(up=True))
    assert n.cursor == 1 and n.chars[1] == "B"
    n.update(InputState(left=True))
    assert n.cursor == 0
    n.update(InputState(confirm=True))
    assert n.done


def test_name_entry_typing_and_backspace():
    n = hs.NameEntry("AAA")
    n.update(InputState(text="WS", up=True, down=True))  # WASD zählt beim Tippen nicht als Richtung
    assert n.chars[:2] == ["W", "S"] and n.cursor == 2
    n.update(InputState(text="Z"))
    n.update(InputState(text="Q"))  # Cursor bleibt am Ende
    assert n.name == "WSQ"
    n.update(InputState(back=True))
    assert n.name == "WS "
    n.update(InputState(back=True))
    assert n.name == "W  " and n.cursor == 1
    n.update(InputState(confirm=True))
    assert n.done and n.name == "W  "
