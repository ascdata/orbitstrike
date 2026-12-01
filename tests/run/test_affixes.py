"""Elite-Affixe: jedes Affix wirkt, Hooks werden beim Tod wieder abgemeldet."""
from __future__ import annotations

import pytest

from orbitstrike.enemies import Drifter, Gunship
from orbitstrike.input import InputState
from orbitstrike.run.affixes import AFFIXES, ELITE_HP_MULT, make_elite
from orbitstrike.world import World


def arena(seed: int = 2) -> World:
    w = World(seed=seed)
    w.director.update = lambda world: None
    return w


def spawn(w: World, cls=Gunship, x: float = 240, y: float = 80):
    e = cls(x, y)
    e.entered = True
    w.add_enemy(e)
    return e


def step(w: World, n: int = 1) -> None:
    for _ in range(n):
        w.player.invuln = 99
        w.update(InputState())


def sources(w: World):
    return {s for entries in w.hooks._hooks.values() for s, _ in entries}


def test_make_elite_basics():
    w = arena()
    e = spawn(w)
    base = e.max_hp
    make_elite(e, ("armored", "swift"), w)
    assert e.elite and e.affixes == ("armored", "swift")
    assert e.max_hp == pytest.approx(base * ELITE_HP_MULT) and e.hp == e.max_hp
    assert f"affix_{e.id}" in sources(w)


def test_unknown_affix_rejected():
    w = arena()
    with pytest.raises(ValueError):
        make_elite(spawn(w), ("nope",), w)


@pytest.mark.parametrize("affix", AFFIXES)
def test_each_affix_has_effect(affix):
    w = arena()
    e = spawn(w)
    make_elite(e, (affix,), w)
    if affix == "armored":
        before = e.hp
        w.damage_enemy(e, 10, can_crit=False)
        assert before - e.hp == pytest.approx(6.0)
    elif affix == "swift":
        ref = spawn(w, x=100)
        assert e.tempo == pytest.approx(1.6)
        step(w, 30)
        assert e.age > ref.age
    elif affix == "splitting":
        e.hp = 1
        w.damage_enemy(e, 5, can_crit=False)
        copies = [x for x in w.enemies if x.alive and isinstance(x, Gunship)]
        assert len(copies) == 2
        for c in copies:
            assert not c.elite and c.affixes == ()
            assert c.hp == pytest.approx(e.max_hp * 0.3)
            assert c.id != e.id and c.status is not e.status
    elif affix == "warding":
        near = spawn(w, Drifter, x=270, y=90)
        far = spawn(w, Drifter, x=20, y=200)
        step(w, 1)
        assert near.ward > 0 and far.ward == 0 and e.ward == 0
    elif affix == "vengeful":
        w.enemy_bullets.clear()
        e.hp = 1
        w.damage_enemy(e, 5, can_crit=False)
        assert len(w.enemy_bullets) == 10
    elif affix == "regenerating":
        e.hp = e.max_hp / 2
        step(w, 60)  # zwei Sekunden bei C.FPS 30
        assert e.hp == pytest.approx(e.max_hp * 0.54, rel=0.02)


def test_affix_hooks_removed_on_death():
    w = arena()
    e = spawn(w)
    make_elite(e, ("splitting", "warding", "vengeful", "regenerating"), w)
    src = f"affix_{e.id}"
    assert src in sources(w)
    e.hp = 1
    w.damage_enemy(e, 5, can_crit=False)
    assert src not in sources(w)
    # Kopien sind keine Elites und hängen keine eigenen Affix-Hooks ein
    assert not [s for s in sources(w) if s.startswith("affix_")]


def test_affix_hooks_removed_when_enemy_leaves():
    w = arena()
    e = spawn(w)
    make_elite(e, ("regenerating",), w)
    e.alive = False  # z. B. aus dem Bild geflogen, ohne Abschuss
    step(w, 1)
    assert f"affix_{e.id}" not in sources(w)


def test_two_elites_do_not_share_hooks():
    w = arena()
    a, b = spawn(w, x=100), spawn(w, x=380)
    make_elite(a, ("vengeful",), w)
    make_elite(b, ("vengeful",), w)
    w.enemy_bullets.clear()
    a.hp = 1
    w.damage_enemy(a, 5, can_crit=False)
    assert len(w.enemy_bullets) == 10
    assert f"affix_{b.id}" in sources(w) and f"affix_{a.id}" not in sources(w)


def test_arcade_world_has_no_affix_hooks():
    w = World(seed=1)
    for _ in range(300):
        w.player.invuln = 99
        w.update(InputState())
    assert not [s for s in sources(w) if s.startswith("affix_")]
    assert not any(e.elite for e in w.enemies)


def test_split_copies_survive_ramming():
    w = arena()
    e = spawn(w, Drifter, x=w.player.x, y=w.player.y)
    make_elite(e, ("splitting",), w)
    step(w, 1)  # Kontakt: Elite stirbt durch Rammen
    assert not e.alive
    copies = [x for x in w.enemies if x.alive and isinstance(x, Drifter)]
    assert len(copies) == 2
    for c in copies:
        assert not c.collides(w.player)


def test_warding_skips_planets():
    from orbitstrike import config as C
    from orbitstrike.entities import Planet

    w = arena()
    e = spawn(w)
    make_elite(e, ("warding",), w)
    planet = Planet(e.x + 20, e.y, C.ORANGE, radius=8, speed=0.0)
    w.add_enemy(planet)
    step(w, 1)
    assert planet.ward == 0
