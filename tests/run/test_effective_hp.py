"""GLASS CANNON: effektive Max-HP für Anzeige und Reparaturen, state.max_hp bleibt ungekürzt."""
from __future__ import annotations

import random

from orbitstrike.run import events as E
from orbitstrike.run import shop as S
from orbitstrike.run.dock import apply_dock
from orbitstrike.run.rewards import Offer, apply_offer
from orbitstrike.run.state import RunState, effective_hp, effective_max_hp, glass_max_hp, heal


def _glass(hp: float, max_hp: float = 10) -> RunState:
    return RunState(seed=1, ship_id="starblade", hp=hp, max_hp=max_hp, modules=["glass_cannon"])


def test_effective_max_hp_with_and_without_glass():
    s = _glass(4)
    assert effective_max_hp(s) == 6
    assert s.max_hp == 10
    s.modules = []
    assert effective_max_hp(s) == 10
    assert glass_max_hp(1) == 1
    assert glass_max_hp(13) == 8


def test_effective_hp_display_never_above_limit():
    assert effective_hp(_glass(9)) == 6
    assert effective_hp(_glass(3)) == 3


def test_heal_stops_at_effective_limit_and_never_lowers():
    s = _glass(5)
    heal(s, 4)
    assert s.hp == 6
    s = _glass(9)       # GLASS CANNON gerade erst genommen: nichts wegnehmen
    heal(s, 2)
    assert s.hp == 9


def test_repairs_capped_in_dock_shop_and_event():
    s = _glass(2)
    apply_dock(s, "repair")
    assert s.hp == 6
    s = _glass(5)
    apply_offer(s, Offer("repair", "REPAIR", "", stat=("hp", 3)))
    assert s.hp == 6
    s = _glass(4)
    mirror = next(e for e in E.EVENTS if e.id == "mirror_ship")
    E.resolve_choice(s, mirror.choices[2], random.Random(1))
    assert s.hp == 6


def test_shop_repair_blocked_at_effective_full_hp():
    s = _glass(6)
    shop = S.Shop(offers=[Offer("repair", "REPAIR", "", stat=("hp", 3), price=30)], sold=[False])
    s.scrap = 100
    assert S.can_buy(s, shop, 0) == (False, "FULL HP")
