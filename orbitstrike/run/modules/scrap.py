"""SCRAP: Schrott sammeln und ausgeben."""
from __future__ import annotations

from typing import TYPE_CHECKING, Any, Dict

from ... import powerups
from ..items import Module, StatModule
from . import define, trigger

if TYPE_CHECKING:  # pragma: no cover
    from ...world import World


class SalvageMagnet(StatModule):
    mods = (("pickup_radius", "mul", 1.6), ("scrap_gain", "mul", 1.2))


class BountyChip(Module):
    """Elites lassen einen zweiten, gleich großen Schrotthaufen fallen."""

    def attach(self, world: "World") -> None:
        world.hooks.on("enemy_killed", self._killed, self.id)

    def _killed(self, world: "World", enemy: Any = None, **kw: Any) -> None:
        if enemy is not None and enemy.elite and world.scrap_drops:
            powerups.drop_scrap(world, enemy)
            trigger(world, self.id)


class CompoundInterest(Module):
    """Nach jedem Gefecht 10 % Zinsen auf den Schrott, höchstens 25 (also vor dem nächsten Gefecht)."""

    CAP = 25

    def on_combat_end(self, state: Any) -> None:
        state.scrap += min(self.CAP, int(state.scrap * 0.1))


class BloodContract(Module):
    run_effects: Dict[str, float] = {"hp_payment": 1}


define("salvage_magnet", "SALVAGE MAGNET", "PICKUP RADIUS +60%, SCRAP +20%", "common", "scrap", SalvageMagnet)
define("bounty_chip", "BOUNTY CHIP", "ELITES DROP DOUBLE SCRAP", "common", "scrap", BountyChip)
define("compound_interest", "COMPOUND INTEREST", "+10% SCRAP AFTER COMBAT, MAX 25", "rare", "scrap", CompoundInterest)
define("blood_contract", "BLOOD CONTRACT", "PAY SHOPS WITH HP (1 HP = 20 SCRAP)", "epic", "scrap", BloodContract)
