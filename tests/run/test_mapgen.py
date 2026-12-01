"""Sternenkarte: Generator, Kartenregeln, Determinismus und Serialisierung."""
from __future__ import annotations

import json
from typing import Set

import pytest

from orbitstrike.run.mapgen import COLS, NODE_KINDS, ROWS, MapNode, SectorMap, generate_map

SEEDS = range(200)


def reaches(m: SectorMap, start: str, goal: str) -> bool:
    seen: Set[str] = set()
    todo = [start]
    while todo:
        nid = todo.pop()
        if nid == goal:
            return True
        if nid in seen:
            continue
        seen.add(nid)
        todo.extend(m.nodes[nid].next)
    return False


def all_maps():
    for sector in (1, 2, 3):
        for seed in SEEDS:
            yield sector, seed, generate_map(seed, sector, 0)


def test_constants():
    assert NODE_KINDS == ("combat", "elite", "shop", "event", "dock", "treasure", "anomaly", "boss")
    assert ROWS == 7 and COLS == 4


@pytest.mark.parametrize("sector", [1, 2, 3])
def test_every_start_reaches_boss_for_200_seeds(sector):
    for seed in SEEDS:
        m = generate_map(seed, sector, 0)
        assert 3 <= len(m.starts()) <= 4, (seed, sector)
        for s in m.starts():
            assert reaches(m, s.id, "boss"), (seed, sector, s.id)


def test_every_node_reachable_from_a_start_and_reaches_boss():
    for sector, seed, m in all_maps():
        reachable: Set[str] = set()
        todo = [s.id for s in m.starts()]
        while todo:
            nid = todo.pop()
            if nid in reachable:
                continue
            reachable.add(nid)
            todo.extend(m.nodes[nid].next)
        assert reachable == set(m.nodes), (seed, sector)
        for nid in m.nodes:
            assert reaches(m, nid, "boss"), (seed, sector, nid)


def test_map_rules_hold():
    for sector, seed, m in all_maps():
        ctx = (seed, sector)
        assert m.sector == sector
        boss = m.nodes["boss"]
        assert boss.kind == "boss" and boss.row == ROWS and boss.next == []
        kinds = [n.kind for n in m.nodes.values()]
        assert all(k in NODE_KINDS for k in kinds), ctx
        assert kinds.count("boss") == 1
        assert "shop" in kinds and "event" in kinds, ctx
        for n in m.nodes.values():
            if n.kind == "boss":
                continue
            assert n.id == f"r{n.row}c{n.col}"
            assert 0 <= n.row < ROWS and 0 <= n.col < COLS
            if n.row == 0:
                assert n.kind == "combat", ctx
            if n.row in (0, 1):
                assert n.kind != "elite", ctx
            if n.row == ROWS - 1:
                assert n.kind == "dock", ctx
                assert n.next == ["boss"], ctx
            if n.kind == "treasure":
                assert n.row == 3, ctx
            assert 1 <= len(n.next) <= 3, ctx
            assert len(set(n.next)) == len(n.next), ctx
            for nid in n.next:
                succ = m.nodes[nid]
                assert succ.row == n.row + 1, ctx
                if succ.kind != "boss":
                    assert abs(succ.col - n.col) <= 1, ctx
                assert not (n.kind == "shop" and succ.kind == "shop"), ctx
        assert any(n.kind == "treasure" for n in m.nodes.values() if n.row == 3), ctx
        # keine gekreuzten Kanten: (c, c+1) und (c+1, c) nicht in derselben Reihe
        for row in range(ROWS - 1):
            edges = {(n.col, m.nodes[s].col) for n in m.nodes.values() if n.row == row for s in n.next}
            for a, b in edges:
                if b == a + 1:
                    assert (a + 1, a) not in edges, (ctx, row)


def test_sector_3_has_more_elites():
    def count(sector: int) -> int:
        return sum(n.kind == "elite" for seed in SEEDS for n in generate_map(seed, sector, 0).nodes.values())

    assert count(3) > count(1)


def test_all_kinds_appear():
    kinds = {n.kind for _, _, m in all_maps() for n in m.nodes.values()}
    assert kinds == set(NODE_KINDS)


def test_map_deterministic_and_roundtrip():
    a = generate_map(5, 2, 0)
    assert a == generate_map(5, 2, 0)
    assert SectorMap.from_dict(a.to_dict()) == a
    assert generate_map(5, 1, 0) != a
    assert any(generate_map(s, 2, 0) != a for s in range(6, 12))


def test_to_dict_is_json_safe():
    a = generate_map(9, 3, 0)
    assert SectorMap.from_dict(json.loads(json.dumps(a.to_dict()))) == a


def test_fallback_keeps_rules():
    from orbitstrike.run import mapgen
    from orbitstrike.run.rng import rng_for

    for seed in range(50):
        m = generate_map(seed, 3, 0)
        mapgen._assign_kinds(m, rng_for(seed, "x"), attempts=0)
        assert mapgen.is_valid(m)
        free = [n.kind for n in m.nodes.values() if 1 <= n.row <= 5]
        assert set(free) <= {"combat", "event", "shop", "treasure"}
        assert free.count("shop") == 1 and free.count("treasure") == 1 and free.count("event") == 1


def test_choices_and_successors():
    m = generate_map(3, 1, 0)
    assert m.choices(None) == m.starts()
    assert [n.row for n in m.starts()] == [0] * len(m.starts())
    cols = [n.col for n in m.starts()]
    assert cols == sorted(cols)
    first = m.starts()[0]
    assert m.choices(first.id) == m.successors(first.id)
    assert all(isinstance(n, MapNode) for n in m.successors(first.id))
    assert m.choices("boss") == []
