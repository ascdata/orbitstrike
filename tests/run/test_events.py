"""Ereignisse: 12 Stück, jede Wahl auflösbar, nie tödlich, Texte passen auf den Schirm."""
from __future__ import annotations

import pytest

from orbitstrike.run.events import EVENTS, Choice, EventDef, EventOutcome, pick_event
from orbitstrike.run.rewards import SOURCES
from orbitstrike.run.rng import rng_for
from orbitstrike.run.state import RunState

TITLES = ("DERELICT FREIGHTER", "SMUGGLER", "WORMHOLE", "ANCIENT BEACON", "REFUGEE SHIP", "ROGUE AI",
          "SOLAR FLARE", "BLACK MARKET SURGEON", "GRAVEYARD OF SHIPS", "PIRATE TOLL", "CRYSTAL NURSERY",
          "MIRROR SHIP")


def _full() -> RunState:
    return RunState(seed=1, ship_id="starblade", hp=12, max_hp=12, scrap=400, rockets=9, bombs=3,
                    modules=["heat_sink", "tungsten_tips", "glass_cannon"], weapon_level=2)


def _empty() -> RunState:
    return RunState(seed=1, ship_id="starblade", hp=1, max_hp=1, scrap=0, rockets=0, bombs=0, modules=[])


def test_twelve_events_from_spec():
    assert len(EVENTS) == 12
    assert tuple(e.title for e in EVENTS) == TITLES
    assert len({e.id for e in EVENTS}) == 12
    for ev in EVENTS:
        assert isinstance(ev, EventDef)
        assert 2 <= len(ev.choices) <= 3
        assert all(isinstance(c, Choice) for c in ev.choices)


@pytest.mark.parametrize("ev", EVENTS, ids=lambda e: e.id)
def test_every_event_resolves_every_choice_without_error(ev):
    for make in (_full, _empty):
        assert any(c.available(make()) for c in ev.choices), f"{ev.id}: keine Wahl verfügbar"
        for ci, choice in enumerate(ev.choices):
            if not choice.available(make()):
                continue
            for seed in range(25):
                s = make()
                out = choice.resolve(s, rng_for(seed, "event", ev.id, ci))
                assert isinstance(out, EventOutcome)
                assert 1 <= len(out.lines) <= 6
                assert all(len(line) <= 50 and line == line.upper() for line in out.lines)
                assert out.combat in (None, "combat", "elite")
                assert out.draft in (None,) + SOURCES
                assert 1 <= s.hp <= s.max_hp
                assert s.max_hp >= 1
                assert s.scrap >= 0 and s.rockets >= 0 and s.bombs >= 0
                assert 1 <= s.weapon_level <= 5


def test_event_text_fits_screen():
    for ev in EVENTS:
        assert len(ev.title) <= 50 and ev.title == ev.title.upper()
        assert 1 <= len(ev.lines) <= 6
        for line in ev.lines:
            assert len(line) <= 50 and line == line.upper(), line
        for c in ev.choices:
            assert len(c.label) <= 24 and c.label == c.label.upper(), c.label
            assert len(c.cost) <= 26 and c.cost == c.cost.upper(), c.cost


def test_derelict_freighter_odds():
    ev = next(e for e in EVENTS if e.id == "derelict_freighter")
    search = ev.choices[0]
    drafts = combats = 0
    for seed in range(400):
        out = search.resolve(_full(), rng_for(seed, "x"))
        drafts += out.draft == "treasure"
        combats += out.combat == "elite"
    assert drafts + combats == 400
    assert 200 < drafts < 280
    s = _full()
    ev.choices[1].resolve(s, rng_for(1, "y"))
    assert s.scrap == 430


def test_pick_event_avoids_seen_and_is_deterministic():
    s = _full()
    seen = set()
    for i in range(12):
        ev = pick_event(s, rng_for(1, "ev", i), seen)
        assert ev.id not in seen
        seen.add(ev.id)
    assert len(seen) == 12
    # alle gesehen: wieder aus allen wählen
    assert pick_event(s, rng_for(1, "ev", 99), seen).id in seen
    a = pick_event(s, rng_for(7, "ev"), set())
    b = pick_event(s, rng_for(7, "ev"), set())
    assert a is b
