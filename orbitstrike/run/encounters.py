"""Gefechte eines Runs: Biome, Gegnerkosten und der Generator für Encounter.

Ein Encounter beschreibt ein Gefecht vollständig und ist JSON-tauglich (run.json). Wellen
nutzen das Skriptformat des Arcade-Directors, je Gruppe [startframe, typ, anzahl, muster, params].
Der Generator kauft Gruppen aus einem Budget (ENEMY_COST je Gegner), damit Gefechte variieren,
aber fair bleiben. Zufall nur über rng_for(seed, "enc", sector, node_id).
"""
from __future__ import annotations

import re
from dataclasses import dataclass, field
from typing import Any, Dict, List, Optional, Tuple

from .affixes import AFFIXES
from .mutators import MUTATOR_TITLES, MUTATORS
from . import threat as T
from .rng import rng_for

KINDS = ("combat", "elite", "anomaly", "boss")

ENEMY_COST = {"drifter": 1, "fighter": 1, "diver": 2, "asteroid": 2, "gunship": 4, "minelayer": 4, "shieldbearer": 3}

BIOMES: Dict[int, Dict[str, Any]] = {
    1: {"name": "OUTER RIM", "enemies": ("drifter", "fighter", "diver", "asteroid"),
        "bosses": ("galaxy", "pirate"), "extra_elite": 0.25},
    2: {"name": "MINEFIELD NEBULA", "enemies": ("minelayer", "shieldbearer", "gunship", "asteroid", "fighter"),
        "bosses": ("swarm", "bastion"), "extra_elite": 0.25},
    3: {"name": "VOID EXPANSE", "enemies": ("drifter", "fighter", "diver", "asteroid", "gunship", "minelayer",
                                            "shieldbearer"),
        "bosses": ("phantom",), "extra_elite": 0.5},
}

ROWS = 7                     # Reihen der Sternenkarte, der Boss gilt als letzte Reihe
WAVE_SHARES = (0.2, 0.24, 0.26, 0.3)   # Budgetanteil je Welle, steigend (Balance 2026-12-01: 4 statt 3 Wellen)
BOSS_PREWAVE_BUDGET = 4      # kurze Vorwelle vor dem Boss: 4 + Sektor
BUDGET_BASE = 14             # Gefechtsbudget: BASE + PER_SECTOR * Sektor (+ ELITE_BONUS ab Bedrohung 2)
BUDGET_PER_SECTOR = 6
BUDGET_ELITE_BONUS = 2
GROUP_SPACING = (200, 330)   # Frames zwischen zwei Gruppen einer Welle
MORE_ELITES_CHANCE = 0.35    # Zusatzchance auf ein zweites Elite ab Bedrohung 2
SECOND_AFFIX_CHANCE = 0.35   # Chance auf ein zweites Affix unter Bedrohung 7
ENEMY_HP_MULT = 1.0          # Run-eigener HP-Faktor aller Gegner, unabhängig von der Bedrohung
# Run-eigener HP-Faktor der Bosse je Sektor (Arcade-Grundwerte in bosses.py bleiben unberührt)
BOSS_HP_MULT: Dict[int, float] = {1: 3.5, 2: 7.5, 3: 7.0}
MAX_GROUP = {"drifter": 6, "fighter": 7, "diver": 5, "asteroid": 4, "gunship": 2, "minelayer": 1, "shieldbearer": 2}


@dataclass
class Encounter:
    kind: str
    sector: int
    biome: str
    level: float
    waves: List[list]
    elites: List[Tuple[int, str, Tuple[str, ...]]] = field(default_factory=list)
    mutator: Optional[str] = None
    boss_id: Optional[str] = None
    title: str = ""
    boss_extra_phase: bool = False

    def to_dict(self) -> Dict[str, Any]:
        return {
            "kind": self.kind, "sector": self.sector, "biome": self.biome, "level": self.level,
            "waves": [[list(g) for g in wave] for wave in self.waves],
            "elites": [[w, k, list(a)] for w, k, a in self.elites],
            "mutator": self.mutator, "boss_id": self.boss_id, "title": self.title,
            "boss_extra_phase": self.boss_extra_phase,
        }

    @classmethod
    def from_dict(cls, d: Dict[str, Any]) -> "Encounter":
        return cls(
            kind=str(d["kind"]), sector=int(d["sector"]), biome=str(d["biome"]), level=float(d["level"]),
            waves=[[[int(g[0]), str(g[1]), int(g[2]), str(g[3]), dict(g[4])] for g in wave] for wave in d["waves"]],
            elites=[(int(w), str(k), tuple(a)) for w, k, a in d.get("elites", [])],
            mutator=d.get("mutator"), boss_id=d.get("boss_id"), title=str(d.get("title", "")),
            boss_extra_phase=bool(d.get("boss_extra_phase", False)),
        )


def wave_cost(wave: list) -> int:
    return sum(ENEMY_COST[g[1]] * int(g[2]) for g in wave)


def node_row(node_id: str) -> int:
    """Reihe aus der Knoten-ID ("r3c1" -> 3). Boss und Unbekanntes gelten als letzte Reihe."""
    m = re.match(r"r(\d+)", node_id)
    return min(int(m.group(1)), ROWS - 1) if m else ROWS - 1


def _params(kind: str, rng) -> Tuple[str, Dict[str, Any]]:
    """Muster und Parameter einer Gruppe passend zum Gegnertyp."""
    if kind == "fighter":
        return "v", {"path_x": rng.choice([150, 200, 240, 280, 330]), "dir": rng.choice([-1, 1])}
    if kind == "minelayer":
        return "side", {"dir": rng.choice([-1, 1]), "y": rng.randint(60, 130)}
    if kind in ("gunship", "shieldbearer"):
        return rng.choice(["line", "center"]), {}
    if kind == "asteroid":
        return "random", {"gap": rng.randint(35, 60), "size": rng.choice([2, 3, 3])}
    return rng.choice(["random", "random", "line"]), {"gap": rng.randint(20, 45)}


def _build_wave(budget: int, pool: Tuple[str, ...], rng) -> list:
    """Gruppen kaufen, bis das Budget verbraucht ist. Mindestens eine Gruppe, wenn irgendwas bezahlbar ist."""
    wave: list = []
    left = budget
    start = 0
    while left > 0 and len(wave) < 4:
        affordable = [k for k in pool if ENEMY_COST[k] <= left]
        if not affordable:
            break
        kind = rng.choice(affordable)
        cost = ENEMY_COST[kind]
        most = min(MAX_GROUP[kind], left // cost)
        count = rng.randint(max(1, most // 2), most)
        pattern, params = _params(kind, rng)
        if pattern == "line":
            params.pop("gap", None)  # Linie entsteht gleichzeitig, sonst landen alle in der Mitte
        wave.append([start, kind, count, pattern, params])
        left -= cost * count
        start += rng.randint(*GROUP_SPACING)
    return wave


def generate_encounter(seed: int, sector: int, node_id: str, kind: str, threat: int) -> Encounter:
    """Gefecht für einen Kartenknoten, deterministisch aus Seed, Sektor und Knoten."""
    if kind not in KINDS:
        raise ValueError(f"unbekannte Gefechtsart {kind!r}")
    sector = max(1, min(3, int(sector)))
    rng = rng_for(seed, "enc", sector, node_id)
    biome = BIOMES[sector]
    pool: Tuple[str, ...] = tuple(biome["enemies"])
    row = node_row(node_id)
    level = sector - 1 + 0.5 * (row / (ROWS - 1))
    elite_bonus = 1 if T.more_elites(threat) else 0
    budget = BUDGET_BASE + BUDGET_PER_SECTOR * sector + BUDGET_ELITE_BONUS * elite_bonus

    elites: List[Tuple[int, str, Tuple[str, ...]]] = []
    mutator: Optional[str] = None
    boss_id: Optional[str] = None
    extra_phase = False
    title = biome["name"]

    if kind == "boss":
        boss_id = rng.choice(list(biome["bosses"]))
        extra_phase = sector == 3 or T.boss_extra_phase(threat)
        waves = [_build_wave(BOSS_PREWAVE_BUDGET + sector, pool, rng)]
        title = f"{biome['name']}: BOSS"
    else:
        if kind == "elite":
            count = 1
            chance = biome["extra_elite"] + (MORE_ELITES_CHANCE if elite_bonus else 0.0)
            if rng.random() < chance:
                count = 2
            candidates = [k for k in pool if k != "fighter"] or list(pool)
            for _ in range(count):
                n_aff = 2 if T.elites_two_affixes(threat) or rng.random() < SECOND_AFFIX_CHANCE else 1
                elites.append((rng.randrange(3), rng.choice(candidates), tuple(rng.sample(AFFIXES, n_aff))))
            # Reihenfolge der Spawns: nach Welle sortiert
            elites.sort(key=lambda e: e[0])
            title = f"{biome['name']}: ELITE"
        elif kind == "anomaly":
            mutator = rng.choice(MUTATORS)
            title = f"{biome['name']}: {MUTATOR_TITLES[mutator]}"
        # Elites zahlen aus dem Budget, die Wellen behalten aber mindestens ein Drittel
        wave_budget = max(budget // 3, budget - sum(ENEMY_COST[k] for _, k, _ in elites))
        waves = [_build_wave(max(1, int(wave_budget * share)), pool, rng) for share in WAVE_SHARES]
        # Rundungsrest in die letzte Welle, ohne das Budget zu überschreiten
        rest = wave_budget - sum(wave_cost(w) for w in waves)
        cheap = [k for k in pool if ENEMY_COST[k] <= rest]
        if rest > 0 and cheap:
            waves[-1].extend(_build_wave(rest, tuple(cheap), rng))
        for w in waves:
            w.sort(key=lambda g: g[0])

    return Encounter(kind=kind, sector=sector, biome=biome["name"], level=level, waves=waves, elites=elites,
                     mutator=mutator, boss_id=boss_id, title=title, boss_extra_phase=extra_phase)
