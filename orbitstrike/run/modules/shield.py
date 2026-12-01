"""SHIELD: Schildladungen, Reflexion, Graze, Notfeld."""
from __future__ import annotations

import math
from typing import TYPE_CHECKING, Any

from ... import config as C
from ...entities import Bullet
from ...powerups import shield_cap
from ..items import Module
from ..stats import Modifier
from . import define, synergy_active, trigger
from .heat import Shockwave

if TYPE_CHECKING:  # pragma: no cover
    from ...world import World


def add_shield(world: "World", n: int = 1) -> bool:
    """Schildladung hinzufügen bis zur Obergrenze. True, wenn sich etwas geändert hat."""
    p = world.player
    cap = shield_cap(world)
    if p.shield >= cap:
        return False
    p.shield = min(cap, p.shield + n)
    return True


class Capacitor(Module):
    def attach(self, world: "World") -> None:
        world.hooks.on("combat_start", self._start, self.id)

    def _start(self, world: "World", **kw: Any) -> None:
        if world.player.shield < 1 and add_shield(world):
            trigger(world, self.id)


class Overshield(Module):
    INTERVAL = 20 * C.FPS

    def attach(self, world: "World") -> None:
        self.timer = 0
        world.stats.add(Modifier("shield_max", "add", 1, self.id))
        world.hooks.on("tick", self._tick, self.id)

    def _tick(self, world: "World", **kw: Any) -> None:
        if synergy_active(world, "shield"):
            return  # SHIELD-Synergie lädt schneller (alle 15 s) und übernimmt das Laden
        self.timer += 1
        if self.timer >= self.INTERVAL:
            self.timer = 0
            if add_shield(world):
                trigger(world, self.id)


class Reflector(Module):
    COUNT = 5

    def attach(self, world: "World") -> None:
        world.hooks.on("player_hit", self._hit, self.id)

    def _hit(self, dmg: float, world: "World", shielded: bool = False, **kw: Any) -> float:
        if not shielded or dmg <= 0:
            return dmg
        p = world.player
        for i in range(self.COUNT):
            a = -math.pi / 2 + (i - (self.COUNT - 1) / 2) * 0.35
            b = Bullet(p.x, p.y - 6, math.cos(a) * 6, math.sin(a) * 6, damage=1.0, radius=2.5,
                       color=C.CYAN, kind="reflect", source="reflect")
            world.add_player_bullet(b)
        trigger(world, self.id)
        return dmg


class GrazeCore(Module):
    def attach(self, world: "World") -> None:
        world.hooks.on("graze", self._graze, self.id)

    def _graze(self, world: "World", **kw: Any) -> None:
        w = world.player.weapon
        w.heat = max(0.0, w.heat - 2.0)
        world.scrap += 1


class EmergencyField(Module):
    """Einmal je Gefecht: beim Fall unter 30 % HP oder bei tödlichem Treffer 3 s unverwundbar, Kugeln weg."""

    INVULN = 3 * C.FPS

    def attach(self, world: "World") -> None:
        self.used = False
        self.prev_hp = world.player.hp
        world.hooks.on("combat_start", self._reset, self.id)
        world.hooks.on("tick", self._tick, self.id)
        world.hooks.on("player_dying", self._dying, self.id)

    def _reset(self, world: "World", **kw: Any) -> None:
        self.used = False
        self.prev_hp = world.player.hp

    def _activate(self, world: "World") -> None:
        self.used = True
        p = world.player
        p.invuln = max(p.invuln, self.INVULN)
        for b in world.enemy_bullets:
            b.alive = False
        world.add_effect(Shockwave(p.x, p.y, 40, C.CYAN, life=18))
        trigger(world, self.id)

    def _tick(self, world: "World", **kw: Any) -> None:
        # Nur beim Übergang unter die Schwelle: wer schon angeschlagen ins Gefecht geht,
        # behält das Feld für den tödlichen Treffer
        p = world.player
        limit = p.max_hp * 0.3
        prev, self.prev_hp = self.prev_hp, p.hp
        if self.used or not p.alive:
            return
        if prev >= limit and 0 < p.hp < limit:
            self._activate(world)

    def _dying(self, hp: float, world: "World", **kw: Any) -> float:
        if hp > 0 or self.used:
            return hp   # schon gerettet oder verbraucht
        self._activate(world)
        return 1.0


define("capacitor", "CAPACITOR", "START EVERY COMBAT WITH 1 SHIELD", "common", "shield", Capacitor)
define("overshield", "OVERSHIELD", "MAX SHIELD +1, RECHARGES EVERY 20 S", "rare", "shield", Overshield)
define("reflector", "REFLECTOR", "SHIELD HITS THROW BACK 5 BULLETS", "rare", "shield", Reflector)
define("graze_core", "GRAZE CORE", "GRAZES COOL 2 HEAT AND GIVE SCRAP", "rare", "shield", GrazeCore)
define("emergency_field", "EMERGENCY FIELD", "LOW HP OR LETHAL HIT: 3 S SAFE", "epic", "shield", EmergencyField)
