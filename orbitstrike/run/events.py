"""Ereignis-Knoten: 12 datengetriebene Textereignisse mit sichtbarem Preis je Wahl.

Jede Wahl hat eine Verfügbarkeitsprüfung und eine Auflösung. Die Auflösung verändert den
RunState direkt und liefert ein EventOutcome: Ergebniszeilen, optional ein Gefecht
("combat" oder "elite") oder ein Draft (Quelle aus rewards.SOURCES), das der Controller
danach startet. Ereignisse töten nie: Wahlen mit HP-Preis (hp_cost) sind nur verfügbar,
wenn danach noch mindestens 1 HP bleibt, und dann wird der volle Preis abgezogen.
Jedes Ereignis hat mindestens eine Wahl ohne Voraussetzung. Szenen lösen Wahlen über
resolve_choice auf, das nicht verfügbare Wahlen ablehnt; direkt aufgerufen klemmen die
Auflösungen Ressourcen trotzdem auf 0.
"""
from __future__ import annotations

import random
from dataclasses import dataclass
from typing import Callable, List, Optional, Set

from .rewards import gain_scrap, weapon_max_level
from .state import RunState, effective_hp, heal, raise_max_hp


@dataclass
class EventOutcome:
    lines: List[str]
    combat: Optional[str] = None   # "combat" oder "elite"
    draft: Optional[str] = None    # Quelle aus rewards.SOURCES


@dataclass
class Choice:
    label: str
    cost: str
    available: Callable[[RunState], bool]
    resolve: Callable[[RunState, random.Random], EventOutcome]
    hp_cost: float = 0   # HP-Preis; available verlangt dann hp - hp_cost >= 1


@dataclass
class EventDef:
    id: str
    title: str
    lines: List[str]
    choices: List[Choice]


# ---------------------------------------------------------------------- Bausteine


def _always(state: RunState) -> bool:
    return True


def _scrap_at_least(amount: int) -> Callable[[RunState], bool]:
    return lambda s: s.scrap >= amount


def _can_pay_hp(amount: float) -> Callable[[RunState], bool]:
    return lambda s: effective_hp(s) - amount >= 1


def _pay_hp(state: RunState, amount: float) -> None:
    """HP-Preis zahlen. Die Verfügbarkeit stellt sicher, dass danach 1 HP bleibt; die Klemme
    greift nur, wenn resolve an available vorbei aufgerufen wird."""
    state.hp = max(1.0, effective_hp(state) - amount)


def _spend(state: RunState, attr: str, amount: int) -> None:
    """Ressource abziehen, nie unter 0."""
    setattr(state, attr, max(0, getattr(state, attr) - amount))


def _hp_choice(label: str, cost: float, resolve: Callable[[RunState, random.Random], EventOutcome],
               extra: Callable[[RunState], bool] = _always) -> Choice:
    """Wahl mit HP-Preis: Kostentext und Verfügbarkeit folgen aus cost."""
    pay = _can_pay_hp(cost)
    return Choice(label, f"{cost:g} HP", lambda s: pay(s) and extra(s), resolve, hp_cost=cost)


def _heal(state: RunState, amount: float) -> None:
    heal(state, amount)


def _raise_max_hp(state: RunState, amount: float) -> None:
    raise_max_hp(state, amount)


def _lower_max_hp(state: RunState, amount: float) -> None:
    state.max_hp = max(1.0, state.max_hp - amount)
    state.hp = max(1.0, min(state.hp, state.max_hp))


def _can_upgrade(state: RunState) -> bool:
    return state.weapon_level < weapon_max_level(state.weapon_kind)


def _upgrade_weapon(state: RunState) -> bool:
    if not _can_upgrade(state):
        return False
    state.weapon_level += 1
    return True


def _leave(text: str) -> Choice:
    return Choice("LEAVE", "FREE", _always, lambda s, r: EventOutcome([text]))


# ---------------------------------------------------------------------- 1 DERELICT FREIGHTER


def _freighter_search(s: RunState, rng: random.Random) -> EventOutcome:
    if rng.random() < 0.6:
        return EventOutcome(["THE HOLD IS INTACT.", "A SEALED MODULE CRATE AWAITS."], draft="treasure")
    return EventOutcome(["THE HOLD WAS A TRAP.", "AN ELITE HUNTER DECLOAKS!"], combat="elite")


def _freighter_salvage(s: RunState, rng: random.Random) -> EventOutcome:
    gain_scrap(s, 30)
    return EventOutcome(["YOU STRIP THE HULL PLATING.", "+30 SCRAP"])


# ---------------------------------------------------------------------- 2 SMUGGLER


def _smuggler_crate(s: RunState, rng: random.Random) -> EventOutcome:
    _spend(s, "scrap", 40)
    return EventOutcome(["THE CRATE HOLDS RARE TECH."], draft="treasure")


def _smuggler_rockets(s: RunState, rng: random.Random) -> EventOutcome:
    _spend(s, "rockets", 3)
    gain_scrap(s, 35)
    return EventOutcome(["THE SMUGGLER PAYS WELL FOR ORDNANCE.", "-3 ROCKETS, +35 SCRAP"])


# ---------------------------------------------------------------------- 3 WORMHOLE


def _wormhole_enter(s: RunState, rng: random.Random) -> EventOutcome:
    if rng.random() < 0.5:
        return EventOutcome(["YOU EXIT NEAR A LOST CACHE."], draft="elite")
    _pay_hp(s, 3)
    return EventOutcome(["THE TIDAL FORCES TEAR AT THE HULL.", "-3 HP"])


# ---------------------------------------------------------------------- 4 ANCIENT BEACON


def _beacon_touch(s: RunState, rng: random.Random) -> EventOutcome:
    _pay_hp(s, 2)
    if _upgrade_weapon(s):
        return EventOutcome(["ALIEN CODE REWRITES YOUR GUNS.", "-2 HP, WEAPON LEVEL +1"])
    _raise_max_hp(s, 2)
    return EventOutcome(["ALIEN CODE REINFORCES THE HULL.", "-2 HP, +2 MAX HP"])


def _beacon_answer(s: RunState, rng: random.Random) -> EventOutcome:
    return EventOutcome(["THE BEACON CALLS ITS GUARDIAN."], combat="elite")


# ---------------------------------------------------------------------- 5 REFUGEE SHIP


def _refugee_supplies(s: RunState, rng: random.Random) -> EventOutcome:
    _spend(s, "scrap", 25)
    _raise_max_hp(s, 2)
    return EventOutcome(["THEIR ENGINEERS RETURN THE FAVOR.", "+2 MAX HP"])


def _refugee_escort(s: RunState, rng: random.Random) -> EventOutcome:
    return EventOutcome(["RAIDERS CLOSE IN ON THE REFUGEES."], combat="combat")


# ---------------------------------------------------------------------- 6 ROGUE AI


def _rogue_ai_merge(s: RunState, rng: random.Random) -> EventOutcome:
    if not s.modules:
        return EventOutcome(["YOU HAVE NOTHING TO OFFER."])
    lost = rng.choice(s.modules)
    s.modules.remove(lost)
    return EventOutcome(["THE AI DEVOURS ONE MODULE.", "IT LEAVES SOMETHING BETTER."], draft="boss")


def _rogue_ai_purge(s: RunState, rng: random.Random) -> EventOutcome:
    return EventOutcome(["THE AI SEIZES A NEARBY DRONE.", "PURGE IT!"], combat="elite")


# ---------------------------------------------------------------------- 7 SOLAR FLARE


def _flare_ride(s: RunState, rng: random.Random) -> EventOutcome:
    _pay_hp(s, 3)
    gain_scrap(s, 50)
    return EventOutcome(["THE FLARE BURNS, BUT THE ORE GLOWS.", "-3 HP, +50 SCRAP"])


def _flare_bomb(s: RunState, rng: random.Random) -> EventOutcome:
    _spend(s, "bombs", 1)
    gain_scrap(s, 25)
    return EventOutcome(["THE BLAST SPLITS THE FLARE.", "-1 BOMB, +25 SCRAP"])


def _flare_detour(s: RunState, rng: random.Random) -> EventOutcome:
    return EventOutcome(["THE DETOUR LEADS INTO AN AMBUSH."], combat="combat")


# ---------------------------------------------------------------------- 8 BLACK MARKET SURGEON


def _surgeon_implant(s: RunState, rng: random.Random) -> EventOutcome:
    _spend(s, "scrap", 60)
    _raise_max_hp(s, 3)
    return EventOutcome(["NEW ARMOR GRAFTS SET IN.", "+3 MAX HP"])


def _surgeon_sell(s: RunState, rng: random.Random) -> EventOutcome:
    _lower_max_hp(s, 3)
    gain_scrap(s, 70)
    return EventOutcome(["THE SURGEON TAKES HULL PLATES.", "-3 MAX HP, +70 SCRAP"])


# ---------------------------------------------------------------------- 9 GRAVEYARD OF SHIPS


def _graveyard_scavenge(s: RunState, rng: random.Random) -> EventOutcome:
    if rng.random() < 0.7:
        amount = rng.randint(20, 40)
        gain_scrap(s, amount)
        return EventOutcome(["YOU PICK THE WRECKS CLEAN.", f"+{amount} SCRAP"])
    return EventOutcome(["THE WRECKS WAKE UP!"], combat="combat")


def _graveyard_ammo(s: RunState, rng: random.Random) -> EventOutcome:
    _pay_hp(s, 1)
    s.rockets += 3
    return EventOutcome(["A LIVE WARHEAD GRAZES YOU.", "-1 HP, +3 ROCKETS"])


# ---------------------------------------------------------------------- 10 PIRATE TOLL


def _toll_pay(s: RunState, rng: random.Random) -> EventOutcome:
    _spend(s, "scrap", 30)
    return EventOutcome(["THE PIRATES LET YOU PASS."])


def _toll_fight(s: RunState, rng: random.Random) -> EventOutcome:
    return EventOutcome(["THE PIRATE CAPTAIN SNARLS.", "WEAPONS HOT!"], combat="elite")


def _toll_run(s: RunState, rng: random.Random) -> EventOutcome:
    _pay_hp(s, 2)
    return EventOutcome(["YOU BREAK THROUGH UNDER FIRE.", "-2 HP"])


# ---------------------------------------------------------------------- 11 CRYSTAL NURSERY


def _crystal_harvest(s: RunState, rng: random.Random) -> EventOutcome:
    if rng.random() < 0.5:
        gain_scrap(s, 40)
        return EventOutcome(["THE CRYSTALS COME LOOSE.", "+40 SCRAP"])
    gain_scrap(s, 20)
    return EventOutcome(["THE GUARDIANS ARE NOT AMUSED.", "+20 SCRAP"], combat="combat")


def _crystal_attune(s: RunState, rng: random.Random) -> EventOutcome:
    _pay_hp(s, 2)
    s.bonus_stats["damage"] = s.bonus_stats.get("damage", 0.0) + 0.05
    return EventOutcome(["THE HUM RESONATES IN YOUR GUNS.", "-2 HP, +5% DAMAGE"])


# ---------------------------------------------------------------------- 12 MIRROR SHIP


def _mirror_duel(s: RunState, rng: random.Random) -> EventOutcome:
    return EventOutcome(["YOUR REFLECTION OPENS FIRE."], combat="elite")


def _mirror_copy(s: RunState, rng: random.Random) -> EventOutcome:
    _spend(s, "scrap", 40)
    if not _upgrade_weapon(s):
        return EventOutcome(["ITS WEAPON IS NO BETTER THAN YOURS."])
    return EventOutcome(["YOU SCAN ITS WEAPON DESIGN.", "WEAPON LEVEL +1"])


def _mirror_repair(s: RunState, rng: random.Random) -> EventOutcome:
    _heal(s, 2)
    return EventOutcome(["IT MIRRORS YOUR REPAIR CODE.", "+2 HP"])


# ---------------------------------------------------------------------- Liste


EVENTS: List[EventDef] = [
    EventDef("derelict_freighter", "DERELICT FREIGHTER",
             ["A FREIGHTER DRIFTS WITHOUT POWER.", "ITS CARGO BAY IS STILL SEALED."],
             [Choice("SEARCH THE HOLD", "60% MODULE, 40% ELITE", _always, _freighter_search),
              Choice("SALVAGE SCRAP", "FREE", _always, _freighter_salvage),
              _leave("YOU LEAVE THE WRECK BEHIND.")]),
    EventDef("smuggler", "SMUGGLER",
             ["A SMUGGLER HAILS YOU.", "\"RARE GOODS, NO QUESTIONS.\""],
             [Choice("BUY A CRATE", "40 SCRAP", _scrap_at_least(40), _smuggler_crate),
              Choice("SELL ROCKETS", "3 ROCKETS", lambda s: s.rockets >= 3, _smuggler_rockets),
              _leave("THE SMUGGLER SHRUGS AND JUMPS AWAY.")]),
    EventDef("wormhole", "WORMHOLE",
             ["A WORMHOLE FLICKERS AHEAD.", "SENSORS CANNOT SEE THE OTHER SIDE."],
             [Choice("FLY THROUGH", "50% CACHE, 50% 3 HP", _can_pay_hp(3), _wormhole_enter, hp_cost=3),
              _leave("YOU STEER CLEAR OF THE RIFT.")]),
    EventDef("ancient_beacon", "ANCIENT BEACON",
             ["AN ALIEN BEACON PULSES SOFTLY.", "IT SEEMS TO WANT SOMETHING."],
             [_hp_choice("TOUCH THE BEACON", 2, _beacon_touch),
              Choice("ANSWER THE CALL", "ELITE FIGHT", _always, _beacon_answer),
              _leave("THE PULSE FADES BEHIND YOU.")]),
    EventDef("refugee_ship", "REFUGEE SHIP",
             ["A CROWDED REFUGEE SHIP LIMPS PAST.", "THEY ASK FOR HELP."],
             [Choice("SHARE SUPPLIES", "25 SCRAP", _scrap_at_least(25), _refugee_supplies),
              Choice("ESCORT THEM", "FIGHT", _always, _refugee_escort),
              _leave("YOU WISH THEM LUCK.")]),
    EventDef("rogue_ai", "ROGUE AI",
             ["A ROGUE AI BREACHES YOUR COMMS.", "\"GIVE ME A PART. I GIVE MORE.\""],
             [Choice("FEED IT A MODULE", "1 RANDOM MODULE", lambda s: bool(s.modules), _rogue_ai_merge),
              Choice("PURGE IT", "ELITE FIGHT", _always, _rogue_ai_purge),
              _leave("YOU CUT THE LINK.")]),
    EventDef("solar_flare", "SOLAR FLARE",
             ["A SOLAR FLARE ERUPTS NEARBY.", "RICH ORE GLOWS IN ITS PATH."],
             [_hp_choice("RIDE THE FLARE", 3, _flare_ride),
              Choice("BOMB THE FLARE", "1 BOMB", lambda s: s.bombs >= 1, _flare_bomb),
              Choice("TAKE A DETOUR", "FIGHT", _always, _flare_detour)]),
    EventDef("black_market_surgeon", "BLACK MARKET SURGEON",
             ["A BACK ALLEY DOCK OFFERS SURGERY.", "FOR SHIPS. MOSTLY."],
             [Choice("BUY AN IMPLANT", "60 SCRAP", _scrap_at_least(60), _surgeon_implant),
              Choice("SELL HULL PLATES", "3 MAX HP", lambda s: s.max_hp > 4, _surgeon_sell),
              _leave("YOU DECLINE THE OFFER.")]),
    EventDef("graveyard_of_ships", "GRAVEYARD OF SHIPS",
             ["HUNDREDS OF WRECKS DRIFT IN SILENCE.", "SOME STILL HAVE POWER."],
             [Choice("SCAVENGE", "30% AMBUSH", _always, _graveyard_scavenge),
              _hp_choice("PULL WARHEADS", 1, _graveyard_ammo),
              _leave("YOU LET THE DEAD REST.")]),
    EventDef("pirate_toll", "PIRATE TOLL",
             ["PIRATES BLOCK THE JUMP LANE.", "\"30 SCRAP OR YOUR HULL.\""],
             [Choice("PAY THE TOLL", "30 SCRAP", _scrap_at_least(30), _toll_pay),
              Choice("FIGHT", "ELITE FIGHT", _always, _toll_fight),
              _hp_choice("RUN THE BLOCKADE", 2, _toll_run)]),
    EventDef("crystal_nursery", "CRYSTAL NURSERY",
             ["LIVING CRYSTALS GROW ON AN ASTEROID.", "THEY HUM AT YOUR APPROACH."],
             [Choice("HARVEST", "50% FIGHT", _always, _crystal_harvest),
              _hp_choice("ATTUNE WEAPONS", 2, _crystal_attune),
              _leave("YOU LEAVE THE NURSERY IN PEACE.")]),
    EventDef("mirror_ship", "MIRROR SHIP",
             ["A SHIP IDENTICAL TO YOURS APPEARS.", "IT COPIES EVERY MOVE YOU MAKE."],
             [Choice("DUEL IT", "ELITE FIGHT", _always, _mirror_duel),
              Choice("SCAN ITS WEAPON", "40 SCRAP",
                     lambda s: s.scrap >= 40 and _can_upgrade(s), _mirror_copy),
              Choice("SYNC REPAIRS", "FREE", _always, _mirror_repair)]),
]


def pick_event(state: RunState, rng: random.Random, seen: Set[str]) -> EventDef:
    """Zufälliges, noch nicht gesehenes Ereignis; sind alle gesehen, wieder aus allen."""
    fresh = [e for e in EVENTS if e.id not in seen]
    return rng.choice(fresh or EVENTS)


def resolve_choice(state: RunState, choice: Choice, rng: random.Random) -> EventOutcome:
    """Wahl auflösen; nicht verfügbare Wahlen werfen ValueError und ändern nichts."""
    if not choice.available(state):
        raise ValueError(f"Wahl {choice.label!r} ist nicht verfügbar")
    return choice.resolve(state, rng)
