"""Ablauf eines Run-Gefechts. Gleiche öffentliche Schnittstelle wie director.Director.

Ablauf: combat_start, Intro, Wellen nacheinander, bei BOSS Warnung und Boss, danach einmalig
encounter_clear, combat_end und finished = True. Die nächste Welle kommt, wenn die vorige ganz
gespawnt ist und höchstens WAVE_LEFT Gegner übrig sind oder WAVE_TIMEOUT Frames vergangen sind.

Ereignisse (world.emit): stage_start, wave_start, elite_spawn, boss_warning, boss_spawn,
encounter_clear. update ruft Pyxel nie auf, nur draw_overlay zeichnet.
"""
from __future__ import annotations

from typing import TYPE_CHECKING, Any, Dict, List, Optional, Tuple

from .. import bosses
from .. import config as C
from ..bosses import BOSS_IDS, create_boss_by_id
from ..director import build_group
from ..entities import Planet
from .affixes import draw_elite_overlay, make_elite
from .encounters import BOSS_HP_MULT, Encounter
from .mutators import HOOK_SOURCE as MUTATOR_SOURCE
from .mutators import apply_mutator, draw_mutator_overlay

if TYPE_CHECKING:  # pragma: no cover
    from ..entities import Boss, Enemy
    from ..world import World

INTRO_FRAMES = 45
WAVE_TIMEOUT = 600           # spätestens so viele Frames nach Wellenbeginn kommt die nächste
WAVE_LEFT = 2                # höchstens so viele Gegner der Welle dürfen noch leben
WARNING_FRAMES = 105         # Vorlauf der Bosswarnung wie im Arcade-Modus
ELITE_DELAY = 40             # Elites erscheinen kurz nach Wellenbeginn, mehrere versetzt

# Eintrag der Spawn-Warteschlange: (Frame, Gegnertyp, Anzahl, Muster, Parameter, Affixe oder None)
Pending = Tuple[int, str, int, str, Dict[str, Any], Optional[Tuple[str, ...]]]


class EncounterDirector:
    def __init__(self, encounter: Encounter, hp_mult: float = 1.0, bullet_speed: float = 1.0) -> None:
        self.encounter = encounter
        self.hp_mult = hp_mult
        self.bullet_speed = bullet_speed
        self.stage = encounter.sector
        self.boss_index = (bosses.BOSSES.index(BOSS_IDS[encounter.boss_id])
                           if encounter.boss_id in BOSS_IDS else 0)
        self.timer = 0
        self.boss_active = False
        self.phase = "start"
        self.phase_timer = 0
        self.wave = 0
        self.wave_timer = 0
        self.pending: List[Pending] = []
        self.wave_enemies: List["Enemy"] = []
        self.next_boss: Optional["Boss"] = None
        self.boss_spawned = False
        self.rush = False          # nur aus Kompatibilität zum Director, wird nicht ausgewertet
        self.finished = False

    # ------------------------------------------------------------------ Eigenschaften

    @property
    def stage_name(self) -> str:
        return f"SECTOR {self.stage}"

    @property
    def stage_title(self) -> str:
        return self.encounter.title

    @property
    def level(self) -> float:
        return self.encounter.level

    @property
    def wave_count(self) -> int:
        return len(self.encounter.waves)

    # ------------------------------------------------------------------ Ablauf

    def update(self, world: "World") -> None:
        if self.finished:
            return
        self.timer += 1
        self.phase_timer += 1
        if self.phase == "start":
            self._start(world)

        if self.phase == "intro":
            self._planets(world)
            if self.phase_timer >= INTRO_FRAMES:
                self._start_wave(world, 1)
        elif self.phase == "wave":
            self._planets(world)
            self._run_wave(world)
        elif self.phase == "warning":
            if self.phase_timer >= WARNING_FRAMES:
                self._spawn_boss(world)
        elif self.phase == "boss":
            if world.boss is None and not self._fighters_left(world):
                self.boss_active = False
                self._finish(world)
        elif self.phase == "cleanup":
            if not self._fighters_left(world):
                self._finish(world)

    def _set_phase(self, phase: str) -> None:
        self.phase = phase
        self.phase_timer = 0

    def _start(self, world: "World") -> None:
        # multiplizieren: Bedrohungswerte, die schon auf der World stehen, bleiben erhalten
        world.enemy_hp_mult *= self.hp_mult
        world.enemy_bullet_speed *= self.bullet_speed
        apply_mutator(world, self.encounter.mutator)
        starfield = getattr(world, "starfield", None)
        if starfield is not None and hasattr(starfield, "set_theme"):
            starfield.set_theme(self.stage)
        self._set_phase("intro")
        world.emit("stage_start", stage=self.stage, title=self.stage_title)
        world.hooks.call("combat_start", world)

    def _start_wave(self, world: "World", number: int) -> None:
        if number > self.wave_count:
            if self.encounter.kind == "boss" and self.encounter.boss_id:
                self._begin_warning(world)
            else:
                self._set_phase("cleanup")
            return
        self.wave = number
        self.wave_timer = 0
        self.wave_enemies = []
        pending: List[Pending] = []
        for start, kind, count, pattern, params in self.encounter.waves[number - 1]:
            gap = int(params.get("gap", 0))
            if gap and kind != "fighter":
                for i in range(int(count)):
                    pending.append((int(start) + i * gap, kind, 1, pattern, params, None))
            else:
                pending.append((int(start), kind, int(count), pattern, params, None))
        delay = ELITE_DELAY
        for wave_index, kind, affixes in self.encounter.elites:
            if wave_index == number - 1:
                pending.append((delay, kind, 1, "random", {}, tuple(affixes)))
                delay += ELITE_DELAY
        pending.sort(key=lambda g: g[0])
        self.pending = pending
        self._set_phase("wave")
        world.emit("wave_start", wave=number, stage=self.stage)

    def _spawn_due(self, world: "World", until: int) -> None:
        """Alle Gruppen der Warteschlange spawnen, deren Frame höchstens until ist."""
        while self.pending and self.pending[0][0] <= until:
            _, kind, count, pattern, params, affixes = self.pending.pop(0)
            for e in build_group(kind, count, pattern, params, self.level, world.rng):
                world.add_enemy(e)
                self.wave_enemies.append(e)
                if affixes:
                    make_elite(e, affixes, world)
                    world.emit("elite_spawn", name=e.name, affixes=affixes, x=e.x, y=e.y)

    def _run_wave(self, world: "World") -> None:
        self.wave_timer += 1
        self._spawn_due(world, self.wave_timer)
        self.wave_enemies = [e for e in self.wave_enemies if e.alive]
        if self.wave_timer >= WAVE_TIMEOUT or (not self.pending and len(self.wave_enemies) <= WAVE_LEFT):
            if self.pending:
                # Zeitgrenze: Rest der Welle sofort nachschieben, damit nichts verloren geht.
                # Ohne Rekursion, sonst startet die nächste Welle doppelt
                self._spawn_due(world, self.pending[-1][0])
            self._start_wave(world, self.wave + 1)

    def _begin_warning(self, world: "World") -> None:
        self.pending = []
        self.boss_active = True
        self.next_boss = self._make_boss()
        self._set_phase("warning")
        world.emit("boss_warning", name=self.next_boss.title)

    def _make_boss(self) -> "Boss":
        return create_boss_by_id(self.encounter.boss_id or "galaxy",
                                 hp_mult=BOSS_HP_MULT.get(self.encounter.sector, 1.0),
                                 extra_phase=self.encounter.boss_extra_phase)

    def _spawn_boss(self, world: "World") -> None:
        boss = self.next_boss or self._make_boss()
        self.next_boss = None
        world.add_enemy(boss)
        self.boss_spawned = True
        self._set_phase("boss")
        world.emit("boss_spawn", name=boss.title)

    def _fighters_left(self, world: "World") -> bool:
        return any(e.alive and not isinstance(e, Planet) for e in world.enemies)

    def _finish(self, world: "World") -> None:
        self.finished = True
        self._set_phase("done")
        world.hooks.off_source(MUTATOR_SOURCE)  # Kugelregen und Co. enden mit dem Gefecht
        world.emit("encounter_clear", sector=self.stage, kind=self.encounter.kind)
        world.hooks.call("combat_end", world)

    def _planets(self, world: "World") -> None:
        """Planeten als Hintergrundrauschen wie im Arcade-Modus. Zählen nicht fürs Gefechtsende."""
        interval = max(45, 120 - int(self.level) * 10)
        if self.timer % interval:
            return
        r = world.rng.choice([6, 8, 8, 10, 12])
        x = world.rng.uniform(r, C.WIDTH - r)
        col = world.rng.choice([C.ORANGE, C.YELLOW, C.LIME, C.CYAN, C.GRAY, C.PINK])
        speed = world.rng.uniform(0.8, 1.2 + 0.15 * min(self.stage, 6))
        world.add_enemy(Planet(x, -r, col, radius=r, speed=speed))

    # ------------------------------------------------------------------ Zeichnen

    def draw_overlay(self, world: "World") -> None:  # pragma: no cover
        for e in world.enemies:
            if e.elite:
                draw_elite_overlay(e)
        draw_mutator_overlay(world, self.encounter.mutator)
