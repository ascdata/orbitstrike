"""Gefechts-Anbindung: World aus dem RunState bauen, Ergebnis ernten, in den Run zurückschreiben.

Je Gefecht entsteht eine neue World. Reihenfolge in build_world (verbindlich):
1. World mit festem Seed je (Run-Seed, Sektor, Knoten) und EncounterDirector ohne eigene
   Bedrohungsfaktoren (sonst wirkt die Bedrohung doppelt).
2. Bedrohungswerte auf die World (Gegner-HP, Kugeltempo). Elites und Boss-Zusatzphase stecken
   schon im Encounter (generate_encounter), hier nichts davon zusätzlich.
3. Spielerwerte aus dem RunState, dann phoenix_used_before.
4. apply_loadout zuletzt: GLASS CANNON kürzt die schon gesetzten Max-HP, PHOENIX CORE sieht das Flag.
Mutatoren setzt allein der Director beim Gefechtsstart.
"""
from __future__ import annotations

from dataclasses import dataclass, field
from typing import TYPE_CHECKING, Any, Iterable, List, Optional

from ..bosses import BOSS_IDS
from ..weapons import make_weapon
from ..world import World
from . import threat as T
from .encounter_director import EncounterDirector
from .encounters import ENEMY_COST, ENEMY_HP_MULT, Encounter
from .items import Module, make_module
from .loadout import apply_loadout
from .rewards import gain_scrap
from .rng import rng_for
from .ships import get_ship
from .state import RunState
from .stats import combine_base

if TYPE_CHECKING:  # pragma: no cover
    from ..entities import Enemy

CLEAR_BONUS = (15, 25)          # Schrott für den Gefechtsabschluss
SEEN_SOURCE = "run_codex"       # Hook-Quelle der Kodex-Erfassung
_FLAG_ENEMIES = "seen_enemies"
_FLAG_BOSSES = "seen_bosses"


@dataclass
class CombatResult:
    won: bool
    hp: float
    rockets: int
    bombs: int
    shield: int
    scrap: int
    weapon_kind: str
    weapon_level: int
    kills: int
    elites: int
    frames: int
    phoenix_used: bool
    enemies: List[str] = field(default_factory=list)   # gesehene Gegner-IDs (ENEMY_COST)
    bosses: List[str] = field(default_factory=list)    # gesehene Boss-IDs (BOSS_IDS)


def combat_seed(state: RunState) -> int:
    return rng_for(state.seed, "combat", state.sector, state.position).randrange(2 ** 31)


def _boss_id(enemy: "Enemy") -> Optional[str]:
    for boss_id, cls in BOSS_IDS.items():
        if isinstance(enemy, cls):
            return boss_id
    return None


def _track_seen(world: World, **kw: Any) -> None:
    """Gesehene Gegner und Bosse für den Kodex sammeln (liest nur, kein Zufall)."""
    enemies = world.flags.setdefault(_FLAG_ENEMIES, [])
    bosses = world.flags.setdefault(_FLAG_BOSSES, [])
    for e in world.enemies:
        if e.is_boss:
            boss_id = _boss_id(e)
            if boss_id is not None and boss_id not in bosses:
                bosses.append(boss_id)
        elif e.name in ENEMY_COST and e.name not in enemies:
            enemies.append(e.name)


def build_world(state: RunState, encounter: Encounter) -> World:
    world = World(seed=combat_seed(state), director=EncounterDirector(encounter))
    world.scrap_drops = True
    world.flags["damage_events"] = True   # Schadenszahlen und Hit-Stop bei Bosstreffern (nur im Run)
    world.enemy_hp_mult = ENEMY_HP_MULT * T.enemy_hp_mult(state.threat)
    world.enemy_bullet_speed = T.enemy_bullet_speed(state.threat)
    p = world.player
    p.max_hp = float(state.max_hp)
    p.hp = float(min(state.hp, state.max_hp))
    p.rockets = int(state.rockets)
    p.bombs = int(state.bombs)
    p.shield = int(state.shield)
    p.weapon = make_weapon(state.weapon_kind, state.weapon_level)
    world.flags["phoenix_used_before"] = bool(state.phoenix_used)
    world.hooks.on("tick", _track_seen, source=SEEN_SOURCE)
    base = combine_base(dict(get_ship(state.ship_id).base_stats), state.bonus_stats)
    apply_loadout(world, base, list(state.modules))
    return world


def lift_darkness(world: World) -> None:
    """DARKNESS endet mit dem Gefecht: Siegesbanner und Schrott sollen sichtbar sein."""
    world.flags.pop("darkness", None)
    encounter = getattr(world.director, "encounter", None)
    if encounter is not None and encounter.mutator == "darkness":
        encounter.mutator = None


def clear_battlefield(world: World) -> None:
    """Nach encounter_clear: DARKNESS endet, Restkugeln und Planeten verschwinden.

    Gemeinsam genutzt von RunPlayScene (Siegesbanner ohne Restgefahr) und dem Simulationsbot.
    """
    lift_darkness(world)
    world.enemy_bullets.clear()
    for e in world.enemies:
        e.alive = False


def harvest(world: World) -> CombatResult:
    """Ergebnis eines Gefechts. Gewonnen, wenn der Director fertig ist und der Spieler lebt."""
    _track_seen(world)
    p = world.player
    won = bool(getattr(world.director, "finished", False)) and not world.game_over
    return CombatResult(
        won=won,
        hp=max(0.0, float(p.hp)),
        rockets=int(p.rockets),
        bombs=int(p.bombs),
        shield=int(p.shield),
        scrap=int(world.scrap),
        weapon_kind=p.weapon.kind,
        weapon_level=int(p.weapon.level),
        kills=int(world.kills),
        elites=int(world.elite_kills),
        frames=int(world.frame),
        phoenix_used=bool(world.flags.get("phoenix_used") or world.flags.get("phoenix_used_before")),
        enemies=list(world.flags.get(_FLAG_ENEMIES, [])),
        bosses=list(world.flags.get(_FLAG_BOSSES, [])),
    )


def clear_bonus(state: RunState) -> int:
    """Abschlussbonus 15 bis 25 Schrott, fest je Knoten."""
    return rng_for(state.seed, "clear", state.sector, state.position).randint(*CLEAR_BONUS)


def _add_unique(target: List[str], values: Iterable[str], known: Iterable[str]) -> None:
    allowed = set(known)
    for v in values:
        if v in allowed and v not in target:
            target.append(v)


def apply_result(state: RunState, result: CombatResult, modules: Optional[Iterable[Module]] = None) -> None:
    """Gefechtsergebnis in den Run schreiben.

    Reihenfolge nach Sieg: Gefechtsschrott, Abschlussbonus, dann on_combat_end je Modul
    (REPAIR BOT, COMPOUND INTEREST verzinst also den neuen Stand). Schrott, den Module direkt
    gutschreiben, zählt ebenfalls in scrap_earned. modules None: frisch aus state.modules.
    """
    state.hp = max(0.0, min(float(result.hp), state.max_hp))   # GLASS CANNON: state.max_hp bleibt ungekürzt
    state.rockets = result.rockets
    state.bombs = result.bombs
    state.shield = result.shield
    state.weapon_kind = result.weapon_kind
    state.weapon_level = result.weapon_level
    state.phoenix_used = state.phoenix_used or result.phoenix_used
    c = state.counters
    c["kills"] = c.get("kills", 0) + result.kills
    c["elites"] = c.get("elites", 0) + result.elites
    c["frames"] = c.get("frames", 0) + result.frames
    _add_unique(state.seen_enemies, result.enemies, ENEMY_COST)
    _add_unique(state.seen_bosses, result.bosses, BOSS_IDS)
    gain_scrap(state, result.scrap)
    if not result.won:
        return
    c["combats"] = c.get("combats", 0) + 1
    gain_scrap(state, clear_bonus(state))
    if modules is None:
        modules = []
        for item_id in state.modules:
            try:
                modules.append(make_module(item_id))
            except KeyError:
                continue
    for module in modules:
        before = state.scrap
        module.on_combat_end(state)
        if state.scrap > before:
            c["scrap_earned"] = c.get("scrap_earned", 0) + state.scrap - before
