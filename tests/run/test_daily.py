"""Tagesrun: Seed, Schiff, Bestenliste in daily.json."""
from __future__ import annotations

import datetime

import pytest

from orbitstrike import storage
from orbitstrike.run import daily
from orbitstrike.run.ships import SHIPS


@pytest.fixture(autouse=True)
def home(monkeypatch, tmp_path):
    monkeypatch.setenv("ORBITSTRIKE_HOME", str(tmp_path))


def test_daily_seed_and_ship_stable():
    d = datetime.date(2026, 12, 1)
    assert daily.daily_seed(d) == 20261201
    assert daily.daily_ship(d) == daily.daily_ship(datetime.date(2026, 12, 1))
    ids = {s.id for s in SHIPS}
    days = [daily.daily_ship(datetime.date(2026, 1, 1) + datetime.timedelta(days=i)) for i in range(4)]
    assert set(days) == ids
    assert daily.daily_ship(datetime.date(2026, 1, 1)) == "starblade"
    assert daily.DAILY_THREAT == 3


def test_new_daily_run():
    d = datetime.date(2026, 12, 1)
    s = daily.new_daily_run(d)
    assert s.seed == 20261201 and s.daily and s.threat == 3 and s.ship_id == daily.daily_ship(d)


def test_record_and_load_daily_sorted_top10():
    rank = None
    for i in range(12):
        rank = daily.record_daily({"seed": 20261201, "score": i * 10, "ship": "ember"})
    assert rank == 0
    entries = daily.load_daily()["20261201"]
    assert len(entries) == daily.MAX_ENTRIES == 10
    assert [e["score"] for e in entries] == sorted((e["score"] for e in entries), reverse=True)
    assert entries[0]["ship"] == "ember"
    assert daily.record_daily({"seed": 20261201, "score": -5}) is None


def test_daily_keeps_only_recent_days():
    for day in range(daily.MAX_DAYS + 5):
        daily.record_daily({"seed": 20260000 + day, "score": 1})
    board = daily.load_daily()
    assert len(board) == daily.MAX_DAYS
    assert "20260000" not in board


def test_daily_garbage_is_ignored():
    storage.save_json(daily.DAILY_FILE, ["kaputt"])
    assert daily.load_daily() == {}
    storage.save_json(daily.DAILY_FILE, {"20261201": [{"score": 5}, "x", {"score": "hoch"}], "x": 3})
    assert daily.load_daily() == {"20261201": [{"score": 5}]}
    assert daily.record_daily({"score": 5}) is None
    assert daily.record_daily("x") is None
