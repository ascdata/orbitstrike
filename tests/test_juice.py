"""Saft-Schicht headless: Schadenszahlen, Krit-Blitz, Synergie-Banner, Elite-Markierung."""
from __future__ import annotations

import types

from orbitstrike import juice


def _app():
    from orbitstrike import highscores as hs
    from orbitstrike import settings as st

    return types.SimpleNamespace(settings=st.Settings(), highscores=hs.HighscoreTable())


def fake_world(events=(), hitstop=0):
    return types.SimpleNamespace(events=list(events), hitstop=hitstop, flags={})


def step(layer, world, events=()):
    world.events = list(events)
    layer.update(world)


def test_crit_creates_yellow_big_number():
    layer = juice.JuiceLayer()
    w = fake_world([("crit", {"x": 100, "y": 50, "amount": 7.6})])
    layer.update(w)
    assert len(layer.numbers) == 1
    n = layer.numbers[0]
    assert n.text == "8"
    assert n.crit and n.color == juice.CRIT_COLOR
    assert (n.x, n.y) == (100, 50)
    assert layer.flashes, "Krit erzeugt einen Blitz"


def test_damage_event_creates_plain_number():
    layer = juice.JuiceLayer()
    layer.update(fake_world([("damage", {"x": 10, "y": 20, "amount": 2.0, "crit": False})]))
    assert [(n.text, n.crit, n.color) for n in layer.numbers] == [("2", False, juice.NUMBER_COLOR)]


def test_crit_with_damage_event_gives_only_one_number():
    layer = juice.JuiceLayer()
    layer.update(fake_world([
        ("enemy_hit", {"boss": False}),
        ("crit", {"x": 10, "y": 20, "amount": 4.0}),
        ("damage", {"x": 10, "y": 20, "amount": 4.0, "crit": True}),
    ]))
    assert len(layer.numbers) == 1
    assert layer.numbers[0].crit


def test_tiny_damage_shows_at_least_one():
    layer = juice.JuiceLayer()
    layer.update(fake_world([("damage", {"x": 0, "y": 0, "amount": 0.2, "crit": False})]))
    assert layer.numbers[0].text == "1"


def test_damage_numbers_can_be_switched_off():
    layer = juice.JuiceLayer(damage_numbers=False)
    layer.update(fake_world([
        ("crit", {"x": 1, "y": 2, "amount": 3}),
        ("damage", {"x": 1, "y": 2, "amount": 3, "crit": True}),
        ("damage", {"x": 5, "y": 5, "amount": 1, "crit": False}),
    ]))
    assert layer.numbers == []
    assert layer.flashes, "Krit-Blitz bleibt auch ohne Zahlen"


def test_numbers_rise_and_expire():
    layer = juice.JuiceLayer()
    w = fake_world([("damage", {"x": 10, "y": 100, "amount": 3, "crit": False})])
    layer.update(w)
    y0 = layer.numbers[0].y
    step(layer, w)
    assert layer.numbers[0].y < y0
    for _ in range(juice.NUMBER_FRAMES + 2):
        step(layer, w)
    assert layer.numbers == []
    assert layer.flashes == []


def test_number_count_is_capped():
    layer = juice.JuiceLayer()
    events = [("damage", {"x": i, "y": 0, "amount": 1, "crit": False}) for i in range(juice.MAX_NUMBERS + 20)]
    layer.update(fake_world(events))
    assert len(layer.numbers) == juice.MAX_NUMBERS
    # die neuesten Zahlen bleiben
    assert layer.numbers[-1].x == juice.MAX_NUMBERS + 19


def test_synergy_banner_text_and_duration():
    layer = juice.JuiceLayer()
    w = fake_world([("synergy", {"tag": "heat"})])
    layer.update(w)
    b = layer.banner
    assert b is not None and b.kind == "synergy"
    assert b.title == "SYNERGY: HEAT"
    assert b.duration == juice.BANNER_FRAMES == 90
    for _ in range(juice.BANNER_FRAMES):
        step(layer, w)
    assert layer.banner is None


def test_synergy_banner_only_once_per_tag_and_combat():
    layer = juice.JuiceLayer()
    w = fake_world([("synergy", {"tag": "heat"}), ("synergy", {"tag": "heat"})])
    layer.update(w)
    step(layer, w, [("synergy", {"tag": "heat"})])
    assert [b.title for b in layer.banners] == ["SYNERGY: HEAT"]
    # zweite Synergie im selben Gefecht stellt sich hinten an
    step(layer, w, [("synergy", {"tag": "volt"})])
    assert [b.title for b in layer.banners] == ["SYNERGY: HEAT", "SYNERGY: VOLT"]


def test_synergy_banner_again_in_next_combat():
    layer = juice.JuiceLayer()
    w = fake_world([("synergy", {"tag": "heat"})])
    layer.update(w)
    step(layer, w, [("encounter_clear", {"sector": 1, "kind": "combat"})])
    step(layer, w, [("synergy", {"tag": "heat"})])
    assert [b.title for b in layer.banners] == ["SYNERGY: HEAT", "SYNERGY: HEAT"]


def test_new_world_counts_as_new_combat():
    layer = juice.JuiceLayer()
    layer.update(fake_world([("synergy", {"tag": "cryo"})]))
    layer.update(fake_world([("synergy", {"tag": "cryo"})]))
    assert len(layer.banners) == 2


def test_elite_spawn_marker():
    layer = juice.JuiceLayer()
    w = fake_world([("elite_spawn", {"name": "fighter", "affixes": ("armored", "swift"), "x": 50, "y": 30})])
    layer.update(w)
    assert len(layer.markers) == 1
    m = layer.markers[0]
    assert (m.x, m.y) == (50, 30)
    assert m.text == "ARMORED SWIFT"
    for _ in range(juice.MARKER_FRAMES + 1):
        step(layer, w)
    assert layer.markers == []


def test_graze_spark():
    layer = juice.JuiceLayer()
    layer.update(fake_world([("graze", {"x": 3, "y": 4})]))
    assert len(layer.sparks) == 1


def test_unknown_and_broken_events_are_ignored():
    layer = juice.JuiceLayer()
    layer.update(fake_world([
        ("gibt_es_nicht", {}), ("crit", {}), ("damage", None), ("synergy", {}), ("elite_spawn", {"x": "a"}),
        ("kaputt",), None,
    ]))
    assert layer.banners == []


def test_hitstop_freezes_animation():
    layer = juice.JuiceLayer()
    w = fake_world([("damage", {"x": 10, "y": 100, "amount": 3, "crit": False})])
    layer.update(w)
    n = layer.numbers[0]
    y, age = n.y, n.age
    w.events = []
    w.hitstop = 2
    layer.update(w)
    assert (n.y, n.age) == (y, age)


def test_update_does_not_touch_world():
    layer = juice.JuiceLayer()
    w = fake_world([("crit", {"x": 1, "y": 1, "amount": 1})])
    before = list(w.events)
    layer.update(w)
    assert w.events == before and w.flags == {}


def test_play_scene_without_juice_is_unchanged(monkeypatch):
    from orbitstrike import audio
    from orbitstrike.scenes import PlayScene

    monkeypatch.setattr(audio, "play_music", lambda *a, **k: None)
    monkeypatch.setattr(audio, "handle_events", lambda *a, **k: None)
    scene = PlayScene(_app(), seed=3)
    assert scene.juice is None
    from orbitstrike.input import InputState

    scene.update(InputState())


def test_play_scene_feeds_juice(monkeypatch):
    from orbitstrike import audio
    from orbitstrike.input import InputState
    from orbitstrike.scenes import PlayScene

    monkeypatch.setattr(audio, "play_music", lambda *a, **k: None)
    monkeypatch.setattr(audio, "handle_events", lambda *a, **k: None)
    scene = PlayScene(_app(), seed=3)
    seen = []

    class Spy:
        def update(self, world):
            seen.append(world)

    scene.juice = Spy()
    scene.update(InputState())
    assert seen == [scene.world]
