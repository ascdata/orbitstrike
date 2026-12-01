"""DRONE: Verbündete, die um das Schiff fliegen (Drohnen, Klinge)."""
from __future__ import annotations

import math
from typing import TYPE_CHECKING, Any, Dict, Optional

import pyxel

from ... import config as C
from ...entities import Bullet, Effect, Entity
from ..items import Module
from . import define, has_module, trigger

if TYPE_CHECKING:  # pragma: no cover
    from ...world import World


class Beam(Effect):
    """Kurzer Strahl von a nach b (INTERCEPTOR)."""

    def __init__(self, x: float, y: float, x2: float, y2: float, color: int = C.CYAN) -> None:
        super().__init__(x, y, 6)
        self.x2 = x2
        self.y2 = y2
        self.color = color

    def draw(self) -> None:  # pragma: no cover
        pyxel.line(self.x, self.y, self.x2, self.y2, self.color if self.life > 2 else C.WHITE)
        pyxel.circb(self.x2, self.y2, 3, C.WHITE)


class Drone(Entity):
    """Folgt dem Schiff mit festem Versatz. Zählt für DRONE LINK."""

    radius = 3.0
    is_drone = True
    color = C.LIGHT_BLUE

    def __init__(self, world: "World", ox: float, oy: float) -> None:
        p = world.player
        super().__init__(p.x + ox, p.y + oy)
        self.ox = ox
        self.oy = oy

    def update(self, world: "World") -> None:
        super().update(world)
        p = world.player
        self.x += (p.x + self.ox - self.x) * 0.25
        self.y += (p.y + self.oy + math.sin(self.age * 0.1) * 2 - self.y) * 0.25

    def draw(self) -> None:  # pragma: no cover
        x, y = self.x, self.y
        pyxel.tri(x, y - 4, x - 4, y + 3, x + 4, y + 3, self.color)
        pyxel.pset(x, y, C.WHITE)
        if (self.age // 3) % 2:
            pyxel.pset(x, y + 4, C.ORANGE)


class Wingman(Drone):
    """Schießt bei jeder Salve des Schiffs mit 25 % Schaden mit."""

    owner = ""   # Herkunft (Modul-ID oder syn_drone), damit Synergien ihre Drohne wieder entfernen können

    def on_fire(self, world: "World", bullets: Any = (), **kw: Any) -> None:
        if not self.alive or not bullets:
            return
        base = next((b for b in bullets if getattr(b, "source", "") == "weapon"), None)
        if base is None:
            return
        dmg = base.damage * 0.25 * (1.5 if has_module(world, "drone_link") else 1.0)
        b = Bullet(self.x, self.y - 4, 0.0, -7.5, damage=dmg, radius=2.0, color=C.LIGHT_BLUE, source="drone")
        world.add_player_bullet(b, scale=False)  # Schaden stammt schon von der skalierten Waffenkugel


def wingman_slots(world: "World") -> int:
    return sum(1 for a in world.allies if isinstance(a, Wingman) and a.alive)


def add_wingman(world: "World", source: str) -> Optional[Wingman]:
    """Wingman-Drohne anbringen; abwechselnd links und rechts, weiter außen je weiterer Drohne."""
    n = wingman_slots(world)
    side = -1 if n % 2 == 0 else 1
    drone = Wingman(world, side * (18 + (n // 2) * 12), 6 + (n // 2) * 4)
    drone.owner = source
    if not world.add_ally(drone):
        return None
    world.hooks.on("fire", drone.on_fire, source)
    return drone


class Interceptor(Drone):
    """Schießt alle 2 s die nächste Gegnerkugel in Reichweite ab."""

    INTERVAL = 2 * C.FPS
    RANGE = 220.0
    color = C.CYAN

    def __init__(self, world: "World", ox: float, oy: float, module_id: str) -> None:
        super().__init__(world, ox, oy)
        self.timer = 0
        self.module_id = module_id

    def update(self, world: "World") -> None:
        super().update(world)
        if self.timer < self.INTERVAL:
            self.timer += 1
        if self.timer < self.INTERVAL:
            return
        best, best_d = None, self.RANGE ** 2
        for b in world.enemy_bullets:
            if not b.alive:
                continue
            d = (b.x - self.x) ** 2 + (b.y - self.y) ** 2
            if d <= best_d:
                best, best_d = b, d
        if best is None:
            return  # bereit bleiben, bis eine Kugel kommt
        best.alive = False
        self.timer = 0
        world.add_effect(Beam(self.x, self.y, best.x, best.y))
        trigger(world, self.module_id)


class OrbitSaw(Entity):
    """Kreisende Klinge um das Schiff. Trifft jeden Gegner höchstens alle HIT_GAP Frames."""

    radius = 5.0
    is_drone = False
    ORBIT = 30.0
    SPIN = 0.12
    DAMAGE = 1.0
    HIT_GAP = 10

    def __init__(self, world: "World") -> None:
        p = world.player
        super().__init__(p.x + self.ORBIT, p.y)
        self.angle = 0.0
        self.last_hit: Dict[int, int] = {}

    def update(self, world: "World") -> None:
        super().update(world)
        p = world.player
        self.angle += self.SPIN
        self.x = p.x + math.cos(self.angle) * self.ORBIT
        self.y = p.y + math.sin(self.angle) * self.ORBIT
        for e in list(world.enemies):
            if not e.alive or not self.collides(e):
                continue
            if self.age - self.last_hit.get(e.id, -self.HIT_GAP) < self.HIT_GAP:
                continue
            self.last_hit[e.id] = self.age
            world.damage_enemy(e, self.DAMAGE, source="saw")
        if len(self.last_hit) > 64:
            self.last_hit = {k: v for k, v in self.last_hit.items() if self.age - v < self.HIT_GAP}

    def draw(self) -> None:  # pragma: no cover
        x, y = self.x, self.y
        pyxel.circ(x, y, 3, C.GRAY)
        for i in range(4):
            a = self.angle * 3 + i * math.pi / 2
            pyxel.line(x, y, x + math.cos(a) * 5, y + math.sin(a) * 5, C.WHITE)
        pyxel.pset(x, y, C.RED)


class WingmanModule(Module):
    def attach(self, world: "World") -> None:
        add_wingman(world, self.id)


class OrbitSawModule(Module):
    def attach(self, world: "World") -> None:
        world.add_ally(OrbitSaw(world))


class InterceptorModule(Module):
    def attach(self, world: "World") -> None:
        world.add_ally(Interceptor(world, 0.0, 16.0, self.id))


class RepairBot(Module):
    def on_combat_end(self, state: Any) -> None:
        state.hp = min(state.max_hp, state.hp + 1)


class DroneLink(Module):
    """Drohnen +50 % Schaden (Wingman liest das Modul), Schiff +5 % je Drohne."""

    def attach(self, world: "World") -> None:
        world.hooks.on("bullet_hit", self._hit, self.id)

    def _hit(self, dmg: float, world: "World", bullet: Any = None, **kw: Any) -> float:
        if getattr(bullet, "source", "weapon") == "drone":
            return dmg
        drones = sum(1 for a in world.allies if a.alive and getattr(a, "is_drone", False))
        return dmg * (1 + 0.05 * drones)


define("wingman", "WINGMAN", "DRONE FIRES WITH 25% DAMAGE", "common", "drone", WingmanModule)
define("orbit_saw", "ORBIT SAW", "ORBITING BLADE CUTS ENEMIES", "rare", "drone", OrbitSawModule)
define("interceptor", "INTERCEPTOR", "DRONE SHOOTS DOWN A BULLET EVERY 2 S", "rare", "drone", InterceptorModule)
define("repair_bot", "REPAIR BOT", "+1 HP AFTER EVERY COMBAT", "rare", "drone", RepairBot)
define("drone_link", "DRONE LINK", "DRONES +50% DAMAGE, SHIP +5% PER DRONE", "epic", "drone", DroneLink)
