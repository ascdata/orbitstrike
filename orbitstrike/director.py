"""Spielablauf: Stages aus geskripteten Wellen, danach ein Boss. Schnittstelle: Director.update(world).

Ablauf je Stage:
  intro  -> Welle 1 -> Pause -> Welle 2 -> ... -> Bosswarnung -> Boss -> stage_clear -> nächste Stage

Ereignisse (world.emit): stage_start(stage, title), wave_start(wave, stage), boss_warning(name),
boss_spawn(name), stage_clear(stage). Nach dem letzten Skript wiederholen sich die Stages
mit steigendem Schwierigkeitsgrad endlos.
"""
from __future__ import annotations

import math
from typing import TYPE_CHECKING, Any, Dict, List, Optional, Tuple

from . import config as C
from .bosses import create_boss
from .enemies import ENEMY_TYPES, Asteroid, Diver, Drifter, FormationFighter, Gunship, MineLayer
from .entities import Enemy, Planet

if TYPE_CHECKING:  # pragma: no cover
    from .entities import Boss
    from .world import World

# Eine Spawn-Gruppe: (Startframe in der Welle, Gegnertyp, Anzahl, Muster, Parameter)
Group = Tuple[int, str, int, str, Dict[str, Any]]
Wave = List[Group]

INTRO_FRAMES = 75          # Warp-Einflug zu Beginn jeder Stage
WAVE_PAUSE = 50            # Atempause zwischen zwei Wellen
WAVE_TIMEOUT = 900         # spätestens so viele Frames nach dem letzten Spawn endet eine Welle
WARNING_FRAMES = 105       # Vorlauf der Bosswarnung (3,5 Sekunden)
CLEAR_FRAMES = 120         # Siegespause nach dem Boss
RUSH_SCORE = 200           # Punkte pro Stage, ab denen der Boss sofort kommt (Abkürzung für gute Spieler)

STAGES: List[Dict[str, Any]] = [
    {
        "title": "OUTER RIM",
        "waves": [
            [(0, "drifter", 5, "random", {"gap": 28})],
            [(0, "fighter", 5, "v", {"path_x": 170, "dir": 1}),
             (130, "fighter", 5, "v", {"path_x": 310, "dir": -1})],
            [(0, "drifter", 4, "line", {}),
             (70, "diver", 3, "random", {"gap": 45})],
            [(0, "gunship", 1, "center", {}),
             (60, "drifter", 5, "random", {"gap": 35})],
            [(0, "asteroid", 3, "random", {"gap": 60, "size": 2}),
             (120, "diver", 4, "random", {"gap": 40})],
        ],
    },
    {
        "title": "ASTEROID BELT",
        "waves": [
            [(0, "asteroid", 4, "random", {"gap": 45, "size": 3})],
            [(0, "fighter", 5, "v", {"path_x": 140, "dir": 1}),
             (0, "fighter", 5, "v", {"path_x": 340, "dir": -1})],
            [(0, "asteroid", 3, "random", {"gap": 50, "size": 3}),
             (60, "gunship", 2, "line", {})],
            [(0, "diver", 6, "random", {"gap": 30}),
             (90, "drifter", 6, "line", {})],
            [(0, "asteroid", 6, "random", {"gap": 35, "size": 2}),
             (100, "gunship", 1, "center", {}),
             (160, "diver", 3, "random", {"gap": 40})],
        ],
    },
    {
        "title": "MINEFIELD NEBULA",
        "waves": [
            [(0, "minelayer", 1, "side", {"dir": 1, "y": 70}),
             (60, "drifter", 5, "random", {"gap": 30})],
            [(0, "shieldbearer", 2, "line", {}),
             (90, "fighter", 5, "v", {"path_x": 240, "dir": 1})],
            [(0, "minelayer", 1, "side", {"dir": -1, "y": 60}),
             (40, "minelayer", 1, "side", {"dir": 1, "y": 120}),
             (120, "diver", 4, "random", {"gap": 35})],
            [(0, "gunship", 2, "line", {}),
             (30, "shieldbearer", 1, "center", {}),
             (90, "drifter", 6, "random", {"gap": 25})],
            [(0, "asteroid", 4, "random", {"gap": 40, "size": 3}),
             (60, "minelayer", 1, "side", {"dir": -1, "y": 90})],
        ],
    },
    {
        "title": "PIRATE ARMADA",
        "waves": [
            [(0, "fighter", 7, "v", {"path_x": 160, "dir": 1}),
             (90, "fighter", 7, "v", {"path_x": 320, "dir": -1})],
            [(0, "gunship", 3, "line", {}),
             (60, "diver", 5, "random", {"gap": 30})],
            [(0, "shieldbearer", 3, "line", {}),
             (100, "drifter", 6, "line", {})],
            [(0, "minelayer", 1, "side", {"dir": 1, "y": 80}),
             (30, "gunship", 2, "line", {}),
             (90, "diver", 6, "random", {"gap": 25})],
            [(0, "fighter", 7, "v", {"path_x": 240, "dir": 1}),
             (60, "shieldbearer", 2, "line", {}),
             (150, "asteroid", 4, "random", {"gap": 35, "size": 2})],
        ],
    },
    {
        "title": "CORE APPROACH",
        "waves": [
            [(0, "diver", 8, "random", {"gap": 20}),
             (60, "gunship", 2, "line", {})],
            [(0, "minelayer", 1, "side", {"dir": 1, "y": 60}),
             (0, "minelayer", 1, "side", {"dir": -1, "y": 130}),
             (90, "fighter", 7, "v", {"path_x": 240, "dir": -1})],
            [(0, "shieldbearer", 3, "line", {}),
             (60, "asteroid", 5, "random", {"gap": 30, "size": 3})],
            [(0, "gunship", 3, "line", {}),
             (40, "drifter", 8, "random", {"gap": 18}),
             (120, "diver", 5, "random", {"gap": 25})],
            [(0, "fighter", 7, "v", {"path_x": 150, "dir": 1}),
             (0, "fighter", 7, "v", {"path_x": 330, "dir": -1}),
             (120, "shieldbearer", 2, "line", {}),
             (160, "minelayer", 1, "side", {"dir": 1, "y": 100})],
        ],
    },
]


def build_group(kind: str, count: int, pattern: str, params: Dict[str, Any], level: float, rng) -> List[Enemy]:
    """Erzeugt die Gegner einer Spawn-Gruppe. Bei gap > 0 ruft der Director je Gegner einzeln auf (count=1)."""
    margin = 30.0
    out: List[Enemy] = []
    if kind == "fighter":
        # Die ganze Formation entsteht gleichzeitig, damit alle denselben Pfad teilen
        path_x = float(params.get("path_x", C.WIDTH / 2)) + rng.uniform(-20, 20)
        direction = int(params.get("dir", 1))
        for slot in range(count):
            out.append(FormationFighter(path_x, -30, level, slot=slot, path_x=path_x, direction=direction))
        return out
    for i in range(count):
        if pattern == "line":
            x = margin + (C.WIDTH - 2 * margin) * (i + 1) / (count + 1)
        elif pattern == "center":
            x = C.WIDTH / 2 + (i - (count - 1) / 2) * 60
        elif pattern == "left":
            x = rng.uniform(margin, C.WIDTH * 0.4)
        elif pattern == "right":
            x = rng.uniform(C.WIDTH * 0.6, C.WIDTH - margin)
        else:
            x = rng.uniform(margin + 20, C.WIDTH - margin - 20)
        y = -20.0
        cls = ENEMY_TYPES[kind]
        if cls is Drifter:
            e: Enemy = Drifter(x, y, level, amp=rng.uniform(25, 50), phase=rng.uniform(0, math.tau))
        elif cls is Diver:
            e = Diver(x, y, level, hover_y=rng.uniform(50, 110))
        elif cls is Gunship:
            e = Gunship(x, -24, level, hold_y=rng.uniform(50, 80))
        elif cls is Asteroid:
            e = Asteroid(x, -20, level, size=int(params.get("size", 3)), vx=rng.uniform(-0.5, 0.5),
                         vy=rng.uniform(0.7, 1.2), shape_seed=rng.randint(0, 9999))
        elif cls is MineLayer:
            d = int(params.get("dir", 1))
            e = MineLayer(-20 if d > 0 else C.WIDTH + 20, float(params.get("y", 80)), level, direction=d)
        else:
            e = cls(x, y, level)
        out.append(e)
    return out


class Director:
    def __init__(self) -> None:
        self.stage = 1             # angezeigte Stufe (1-basiert)
        self.boss_index = 0
        self.timer = 0             # Frames seit Beginn der aktuellen Stage
        self.boss_active = False   # True ab Bosswarnung bis zum Sieg (keine Wellen, keine Planeten)
        self.phase = "start"
        self.phase_timer = 0
        self.wave = 0              # 1-basiert, 0 = noch keine Welle
        self.wave_timer = 0
        self.pending: List[Tuple[int, str, int, str, Dict[str, Any]]] = []
        self.wave_enemies: List[Enemy] = []
        self.wave_last_spawn = 0
        self.next_boss: Optional["Boss"] = None
        self.boss_spawned = False
        self.score_for_boss = RUSH_SCORE
        # Nur für Tests und Rauchtest: Boss sofort bei Erreichen von score_for_boss.
        # Im echten Spiel aus, sonst würde z. B. ein Boss-Kristall die nächste Stage überspringen.
        self.rush = False

    # ------------------------------------------------------------------ Eigenschaften

    @property
    def stage_name(self) -> str:
        return f"STAGE {self.stage}"

    @property
    def loop(self) -> int:
        """Wie oft das komplette Skript schon durchlaufen wurde."""
        return (self.stage - 1) // len(STAGES)

    @property
    def script(self) -> Dict[str, Any]:
        return STAGES[(self.stage - 1) % len(STAGES)]

    @property
    def stage_title(self) -> str:
        title = self.script["title"]
        return title if self.loop == 0 else f"{title} MK{self.loop + 1}"

    @property
    def level(self) -> float:
        """Schwierigkeitsgrad für die Gegner. Stage 1 = 0."""
        return float(self.stage - 1)

    @property
    def wave_count(self) -> int:
        return len(self.script["waves"])

    # ------------------------------------------------------------------ Ablauf

    def update(self, world: "World") -> None:
        self.timer += 1
        self.phase_timer += 1
        if self.phase == "start":
            self._start_stage(world)

        if self.rush and self.phase in ("intro", "wave", "pause") and world.score >= self.score_for_boss:
            self._begin_warning(world)
            self._spawn_boss(world)  # Abkürzung: ohne Vorlauf direkt zum Boss
            return

        if self.phase == "intro":
            self._planets(world)
            if self.phase_timer >= INTRO_FRAMES:
                self._start_wave(world, 1)
        elif self.phase == "wave":
            self._planets(world)
            self._run_wave(world)
        elif self.phase == "pause":
            self._planets(world)
            if self.phase_timer >= WAVE_PAUSE:
                self._start_wave(world, self.wave + 1)
        elif self.phase == "warning":
            if self.phase_timer >= WARNING_FRAMES:
                self._spawn_boss(world)
        elif self.phase == "boss":
            if world.boss is None:
                world.emit("stage_clear", stage=self.stage)
                self.boss_active = False
                self._set_phase("clear")
        elif self.phase == "clear":
            if self.phase_timer >= CLEAR_FRAMES:
                self.stage += 1
                self.boss_index += 1
                self._start_stage(world)

    def _set_phase(self, phase: str) -> None:
        self.phase = phase
        self.phase_timer = 0

    def _start_stage(self, world: "World") -> None:
        self.timer = 0
        self.wave = 0
        self.pending = []
        self.wave_enemies = []
        self.boss_spawned = False
        self.next_boss = None
        self.boss_active = False
        self.score_for_boss = (world.score if self.stage > 1 else 0) + RUSH_SCORE * self.stage
        self._set_phase("intro")
        starfield = getattr(world, "starfield", None)
        if starfield is not None and hasattr(starfield, "set_theme"):
            starfield.set_theme(self.stage)
        world.emit("stage_start", stage=self.stage, title=self.stage_title)

    def _start_wave(self, world: "World", number: int) -> None:
        if number > self.wave_count:
            self._begin_warning(world)
            return
        self.wave = number
        self.wave_timer = 0
        self.wave_enemies = []
        extra = 0.3 * self.loop
        self.pending = []
        last = 0
        for start, kind, count, pattern, params in self.script["waves"][number - 1]:
            n = count + int(math.ceil(count * extra)) if extra else count
            gap = int(params.get("gap", 0))
            if gap and kind != "fighter":
                gap = max(10, int(gap / (1 + 0.1 * self.loop)))
                for i in range(n):
                    self.pending.append((start + i * gap, kind, 1, pattern, params))
                    last = max(last, start + i * gap)
            else:
                self.pending.append((start, kind, n, pattern, params))
                last = max(last, start)
        self.pending.sort(key=lambda g: g[0])
        self.wave_last_spawn = last
        self._set_phase("wave")
        world.emit("wave_start", wave=number, stage=self.stage)

    def _run_wave(self, world: "World") -> None:
        self.wave_timer += 1
        while self.pending and self.pending[0][0] <= self.wave_timer:
            _, kind, count, pattern, params = self.pending.pop(0)
            for e in build_group(kind, count, pattern, params, self.level, world.rng):
                world.add_enemy(e)
                self.wave_enemies.append(e)
        self.wave_enemies = [e for e in self.wave_enemies if e.alive]
        if self.pending:
            return
        if not self.wave_enemies or self.wave_timer > self.wave_last_spawn + WAVE_TIMEOUT:
            self._set_phase("pause")

    def _begin_warning(self, world: "World") -> None:
        self.pending = []
        self.boss_active = True
        self.next_boss = create_boss(self.boss_index)
        self._set_phase("warning")
        world.emit("boss_warning", name=self.next_boss.title)

    def _spawn_boss(self, world: "World") -> None:
        boss = self.next_boss or create_boss(self.boss_index)
        self.next_boss = None
        world.add_enemy(boss)
        self.boss_spawned = True
        self.boss_active = True
        self._set_phase("boss")
        world.emit("boss_spawn", name=boss.title)

    def _planets(self, world: "World") -> None:
        """Planeten aus Version 1 als leichtes Hintergrundrauschen zwischen den Wellen."""
        interval = max(45, 120 - int(self.level) * 10)
        if self.timer % interval:
            return
        r = world.rng.choice([6, 8, 8, 10, 12])
        x = world.rng.uniform(r, C.WIDTH - r)
        col = world.rng.choice([C.ORANGE, C.YELLOW, C.LIME, C.CYAN, C.GRAY, C.PINK])
        speed = world.rng.uniform(0.8, 1.2 + 0.15 * min(self.stage, 6))
        world.add_enemy(Planet(x, -r, col, radius=r, speed=speed))
