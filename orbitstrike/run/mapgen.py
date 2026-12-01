"""Sternenkarte je Sektor: Knoten in 7 Reihen und 4 Spalten plus Bossknoten.

Ablauf in generate_map:
1. 6 zufällige Pfade von Reihe 0 nach Reihe 6. Je Reihe wechselt die Spalte um -1, 0 oder +1;
   eine Kante (c, c+1) verbietet (c+1, c) in derselben Reihe, damit sich keine Kanten kreuzen.
   Da jeder Knoten auf einem vollständigen Pfad liegt, erreicht jeder Knoten den Boss.
2. Typen zuweisen: Reihe 0 COMBAT, Reihe 6 DOCK, ein Pflicht-TREASURE in Reihe 3, Rest gewichtet.
3. Regeln prüfen und bei Verstoß neu würfeln (höchstens 50 Versuche), danach deterministischer
   Fallback "alles COMBAT außer Pflichtknoten".

Keine Pyxel-Abhängigkeit; Zufall nur über rng_for.
"""
from __future__ import annotations

import random
from dataclasses import dataclass, field
from typing import Dict, List, Optional, Set, Tuple

from .rng import rng_for

NODE_KINDS = ("combat", "elite", "shop", "event", "dock", "treasure", "anomaly", "boss")
ROWS = 7
COLS = 4
BOSS_ID = "boss"
PATHS = 6
MAX_ATTEMPTS = 50

# Gewichte freier Knoten (Reihen 1 bis 5 ohne Pflicht-TREASURE)
_WEIGHTS = {"combat": 45, "event": 20, "elite": 12, "shop": 8, "anomaly": 7, "treasure": 0}
_ELITE_WEIGHT_SECTOR_3 = 18
_NO_ELITE_ROWS = (0, 1)
_TREASURE_ROW = 3


def node_id(row: int, col: int) -> str:
    return f"r{row}c{col}"


@dataclass
class MapNode:
    id: str
    row: int
    col: int
    kind: str
    next: List[str] = field(default_factory=list)


@dataclass
class SectorMap:
    sector: int
    nodes: Dict[str, MapNode]

    def _sorted(self, ids: List[str]) -> List[MapNode]:
        return sorted((self.nodes[i] for i in ids if i in self.nodes), key=lambda n: (n.row, n.col))

    def starts(self) -> List[MapNode]:
        return self._sorted([n.id for n in self.nodes.values() if n.row == 0 and n.kind != "boss"])

    def successors(self, node_id: str) -> List[MapNode]:
        node = self.nodes.get(node_id)
        if node is None:
            return []
        return self._sorted(node.next)

    def choices(self, position: Optional[str]) -> List[MapNode]:
        """Wählbare Knoten: ohne Position die Startknoten, sonst die Nachfolger."""
        if position is None:
            return self.starts()
        return self.successors(position)

    def to_dict(self) -> dict:
        return {
            "sector": self.sector,
            "nodes": {
                n.id: {"row": n.row, "col": n.col, "kind": n.kind, "next": list(n.next)}
                for n in self.nodes.values()
            },
        }

    @classmethod
    def from_dict(cls, data: dict) -> "SectorMap":
        nodes = {
            nid: MapNode(nid, int(d["row"]), int(d["col"]), str(d["kind"]), [str(x) for x in d["next"]])
            for nid, d in data["nodes"].items()
        }
        return cls(int(data["sector"]), nodes)


# ---------------------------------------------------------------------- Pfade


def _build_paths(rng: random.Random) -> Dict[str, MapNode]:
    """Knoten und Kanten aus 6 Pfaden. Typen sind noch Platzhalter (combat)."""
    n_starts = rng.choice((3, 4))
    start_cols = sorted(rng.sample(range(COLS), n_starts))
    # jede Startspalte bekommt mindestens einen Pfad, damit es genau n_starts Startknoten gibt
    path_starts = start_cols + [rng.choice(start_cols) for _ in range(PATHS - n_starts)]
    edges: Dict[int, Set[Tuple[int, int]]] = {r: set() for r in range(ROWS - 1)}
    cells: Set[Tuple[int, int]] = set()
    for col in path_starts:
        cells.add((0, col))
        for row in range(ROWS - 1):
            options = []
            for d in (-1, 0, 1):
                nc = col + d
                if not 0 <= nc < COLS:
                    continue
                if d != 0 and (nc, col) in edges[row]:
                    continue  # würde eine vorhandene Kante kreuzen
                options.append(d)
            nc = col + rng.choice(options)
            edges[row].add((col, nc))
            cells.add((row + 1, nc))
            col = nc
    nodes: Dict[str, MapNode] = {}
    for row, col in sorted(cells):
        nodes[node_id(row, col)] = MapNode(node_id(row, col), row, col, "combat", [])
    for row, pairs in edges.items():
        for a, b in sorted(pairs):
            nodes[node_id(row, a)].next.append(node_id(row + 1, b))
    for n in nodes.values():
        n.next.sort(key=lambda i: nodes[i].col)
        if n.row == ROWS - 1:
            n.next = [BOSS_ID]
            n.kind = "dock"
    nodes[BOSS_ID] = MapNode(BOSS_ID, ROWS, (COLS - 1) // 2, "boss", [])
    return nodes


# ---------------------------------------------------------------------- Typen


def _free_nodes(nodes: Dict[str, MapNode]) -> List[MapNode]:
    return sorted((n for n in nodes.values() if 1 <= n.row <= ROWS - 2), key=lambda n: (n.row, n.col))


def _row(nodes: Dict[str, MapNode], row: int) -> List[MapNode]:
    return sorted((n for n in nodes.values() if n.row == row), key=lambda n: n.col)


def _roll_kinds(nodes: Dict[str, MapNode], rng: random.Random, sector: int) -> None:
    weights = dict(_WEIGHTS)
    if sector >= 3:
        weights["elite"] = _ELITE_WEIGHT_SECTOR_3
    treasure = rng.choice(_row(nodes, _TREASURE_ROW))
    for n in _free_nodes(nodes):
        if n is treasure:
            n.kind = "treasure"
            continue
        kinds = [k for k, w in weights.items() if w > 0 and not (k == "elite" and n.row in _NO_ELITE_ROWS)]
        n.kind = rng.choices(kinds, weights=[weights[k] for k in kinds])[0]


def is_valid(m: SectorMap) -> bool:
    """Typregeln der Spec (Pfadregeln gelten durch die Konstruktion)."""
    kinds = [n.kind for n in m.nodes.values()]
    if "shop" not in kinds or "event" not in kinds:
        return False
    if not any(n.kind == "treasure" for n in _row(m.nodes, _TREASURE_ROW)):
        return False
    for n in m.nodes.values():
        if n.row == 0 and n.kind != "combat":
            return False
        if n.row in _NO_ELITE_ROWS and n.kind == "elite":
            return False
        if n.row == ROWS - 1 and n.kind != "dock":
            return False
        if n.kind == "shop" and any(m.nodes[s].kind == "shop" for s in n.next):
            return False
    return True


def _fallback_kinds(nodes: Dict[str, MapNode]) -> None:
    """Alles COMBAT außer Pflichtknoten: TREASURE, SHOP und EVENT jeweils links in Reihe 3, 2, 4."""
    for n in _free_nodes(nodes):
        n.kind = "combat"
    _row(nodes, _TREASURE_ROW)[0].kind = "treasure"
    _row(nodes, 2)[0].kind = "shop"
    _row(nodes, 4)[0].kind = "event"


def _assign_kinds(m: SectorMap, rng: random.Random, attempts: int = MAX_ATTEMPTS) -> None:
    for _ in range(attempts):
        _roll_kinds(m.nodes, rng, m.sector)
        if is_valid(m):
            return
    _fallback_kinds(m.nodes)


def generate_map(seed: int, sector: int, threat: int) -> SectorMap:
    """Karte für einen Sektor, deterministisch je (seed, sector).

    threat beeinflusst die Karte derzeit nicht (Bedrohungseffekte wirken in Gefechten, Shop und
    Dock); der Parameter hält die Schnittstelle für spätere Kartenregeln stabil.
    """
    rng = rng_for(seed, "map", sector)
    m = SectorMap(sector, _build_paths(rng))
    _assign_kinds(m, rng)
    return m
