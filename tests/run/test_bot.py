"""Simulationsbot: ganzer Run headless, deterministisch je Seed, mit Frame-Grenze."""
from __future__ import annotations

import multiprocessing
import os

os.environ.setdefault("SDL_VIDEODRIVER", "offscreen")
os.environ.setdefault("ORBITSTRIKE_MUTE", "1")

import pytest  # noqa: E402

from orbitstrike.run import bot as B  # noqa: E402
from orbitstrike.run.rewards import Offer  # noqa: E402


@pytest.fixture(autouse=True)
def home(tmp_path, monkeypatch):
    monkeypatch.setenv("ORBITSTRIKE_HOME", str(tmp_path))


def _summary(r: B.BotResult) -> tuple:
    return (r.won, r.sector, r.nodes, r.frames, r.death_node, r.death_sector, r.modules,
            [(c.node_kind, c.sector, c.frames, c.won) for c in r.combats])


def test_bot_run_is_deterministic():
    # nacheinander im selben Prozess: Gegner-IDs sind fortlaufend, nicht Speicheradressen
    a = B.run_bot(3, "warden", 0)
    b = B.run_bot(3, "warden", 0)
    assert _summary(a) == _summary(b)
    assert a.combats, "ein Run ohne Gefecht ist kein Run"
    c = B.run_bot(4, "warden", 0)
    assert _summary(c) != _summary(a)


def test_bot_run_is_deterministic_across_processes(monkeypatch):
    # je Kind eigenes ORBITSTRIKE_HOME (run_bot_isolated), anderer Hash-Seed als der Testprozess
    monkeypatch.setenv("PYTHONHASHSEED", "123")
    ctx = multiprocessing.get_context("spawn")
    with ctx.Pool(2, maxtasksperchild=1) as pool:
        a, b = pool.starmap(B.run_bot_isolated, [(3, "starblade", 0), (3, "starblade", 0)])
    assert _summary(a) == _summary(b) == _summary(B.run_bot(3, "starblade", 0))


def test_bot_completes_or_dies_within_frame_limit():
    r = B.run_bot(5, "hive", 8)
    assert r.won or r.death_node is not None or r.timeout
    assert r.frames <= B.RUN_FRAME_LIMIT + B.COMBAT_FRAME_LIMIT
    assert all(c.frames <= B.COMBAT_FRAME_LIMIT for c in r.combats)
    if r.won:
        assert r.sector == 3 and r.combats[-1].node_kind == "boss"


def test_combat_timeout_counts_as_loss(monkeypatch):
    monkeypatch.setattr(B, "COMBAT_FRAME_LIMIT", 30)
    r = B.run_bot(2, "starblade", 0)
    assert not r.won and r.timeout
    assert len(r.combats) == 1 and not r.combats[0].won


def test_draft_prefers_rarity_then_tags():
    bot = B.RunBot(1)
    bot.state.modules = ["thermal_core", "heat_sink"]     # zwei HEAT-Module
    offers = [
        Offer("weapon_level", "BLASTER LV 2", ""),
        Offer("module", "A", "", "rare", item_id="tungsten_tips"),
        Offer("module", "B", "", "rare", item_id="coolant_loop"),
        Offer("module", "C", "", "common", item_id="capacitor"),
    ]
    assert bot.pick_offer(offers) == 2       # RARE und HEAT-Treffer
    offers[0] = Offer("module", "D", "", "epic", item_id="overclock")
    assert bot.pick_offer(offers) == 0
    assert bot.pick_offer([]) is None
