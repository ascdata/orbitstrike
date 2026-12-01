"""Module ohne Tag: GLASS CANNON, LUCKY STAR, PHOENIX CORE, SINGULARITY."""
from __future__ import annotations

import math
from typing import TYPE_CHECKING, Any, Dict

import pyxel

from ... import config as C
from ...entities import Entity
from ..items import Module
from ..state import glass_max_hp
from ..stats import Modifier
from . import define, trigger
from .heat import Shockwave

if TYPE_CHECKING:  # pragma: no cover
    from ...world import World


class GlassCannon(Module):
    """Schaden +50 %, Max-HP -40 % (gerundet, mindestens 1). Die Kürzung gilt je World nur einmal
    (Flag glass_cannon); RunState.max_hp bleibt ungekürzt, HP werden auf player.max_hp begrenzt."""

    def attach(self, world: "World") -> None:
        world.stats.add(Modifier("damage", "mul", 1.5, self.id))
        if not world.flags.get("glass_cannon"):
            p = world.player
            p.max_hp = glass_max_hp(p.max_hp)
            p.hp = min(p.hp, p.max_hp)
            world.flags["glass_cannon"] = True


class LuckyStar(Module):
    run_effects: Dict[str, float] = {"draft_size": 1}


class PhoenixCore(Module):
    """Einmal je Run: tödlicher Treffer lässt das Schiff mit 50 % HP weiterfliegen.

    world.flags["phoenix_used_before"] (vom Run gesetzt) verhindert das Anbringen,
    world.flags["phoenix_used"] meldet die Nutzung an den Run zurück.
    """

    def attach(self, world: "World") -> None:
        if world.flags.get("phoenix_used_before") or world.flags.get("phoenix_used"):
            return
        world.hooks.on("player_dying", self._dying, self.id)

    def _dying(self, hp: float, world: "World", **kw: Any) -> float:
        if hp > 0:
            return hp   # schon von einem anderen Modul gerettet
        if any(m.id == "emergency_field" and not getattr(m, "used", True) for m in world.modules):
            return hp   # EMERGENCY FIELD rettet zuerst (einmal je Gefecht), Phoenix bleibt für später
        p = world.player
        world.flags["phoenix_used"] = True
        world.hooks.off_source(self.id)
        for b in world.enemy_bullets:
            b.alive = False
        world.add_effect(Shockwave(p.x, p.y, 60, C.ORANGE, life=24))
        trigger(world, self.id)
        return p.max_hp * 0.5


# Ankerwerte, aus denen Gegner ihre Position jeden Frame neu berechnen (enemies.py)
_X_ANCHORS = ("x0", "home_x")
_Y_ANCHORS = ("base_y", "hold_y")


def nudge(enemy: Any, dx: float, dy: float) -> None:
    """Gegner verschieben, samt Ankerwerten, damit sein eigenes update den Zug nicht überschreibt."""
    enemy.x += dx
    enemy.y += dy
    for name in _X_ANCHORS:
        if hasattr(enemy, name):
            setattr(enemy, name, getattr(enemy, name) + dx)
    for name in _Y_ANCHORS:
        if hasattr(enemy, name):
            setattr(enemy, name, getattr(enemy, name) + dy)


class BlackHole(Entity):
    """Saugt 4 s lang Gegner (keine Bosse) und Gegnerkugeln an; Kugeln im Kern verschwinden."""

    radius = 10.0
    LIFE = 4 * C.FPS
    PULL_RADIUS = 150.0
    ENEMY_PULL = 1.2
    BULLET_PULL = 4.0
    CORE = 14.0
    DAMAGE = 1.0
    DAMAGE_GAP = 15

    def update(self, world: "World") -> None:
        super().update(world)
        if self.age >= self.LIFE:
            self.alive = False
            return
        r2 = self.PULL_RADIUS ** 2
        for b in world.enemy_bullets:
            if not b.alive:
                continue
            dx, dy = self.x - b.x, self.y - b.y
            d2 = dx * dx + dy * dy
            if d2 > r2:
                continue
            d = math.sqrt(d2)
            if d <= self.BULLET_PULL + 4:
                b.alive = False
                continue
            b.x += dx / d * self.BULLET_PULL
            b.y += dy / d * self.BULLET_PULL
        for e in list(world.enemies):
            if not e.alive or e.is_boss or getattr(e, "boss_part", False):
                continue
            dx, dy = self.x - e.x, self.y - e.y
            d2 = dx * dx + dy * dy
            if d2 > r2:
                continue
            d = math.sqrt(d2)
            if d > 1:
                step = min(d, self.ENEMY_PULL)
                nudge(e, dx / d * step, dy / d * step)
            if d <= self.CORE + e.radius and self.age % self.DAMAGE_GAP == 0:
                world.damage_enemy(e, self.DAMAGE, source="singularity", can_crit=False)

    def draw(self) -> None:  # pragma: no cover
        x, y = self.x, self.y
        r = 6 + (self.age // 3) % 3
        for i in range(3):
            a = self.age * 0.2 + i * math.tau / 3
            pyxel.line(x + math.cos(a) * 22, y + math.sin(a) * 22, x + math.cos(a + 1.2) * 10,
                       y + math.sin(a + 1.2) * 10, C.PURPLE)
        pyxel.circ(x, y, r, C.BLACK)
        pyxel.circb(x, y, r + 1, C.PURPLE)
        pyxel.circb(x, y, r + 3 + (self.age // 2) % 2, C.PINK)


class Singularity(Module):
    """Ergänzt die normale Bombe um ein schwarzes Loch über dem Schiff."""

    def attach(self, world: "World") -> None:
        world.hooks.on("bomb", self._bomb, self.id)

    def _bomb(self, world: "World", **kw: Any) -> None:
        p = world.player
        if world.add_ally(BlackHole(p.x, max(60.0, p.y - 120))):
            trigger(world, self.id)


define("glass_cannon", "GLASS CANNON", "DAMAGE +50%, MAX HP -40%", "rare", None, GlassCannon)
define("lucky_star", "LUCKY STAR", "DRAFTS SHOW 4 OPTIONS", "epic", None, LuckyStar)
define("phoenix_core", "PHOENIX CORE", "ONCE PER RUN: REVIVE WITH 50% HP", "legendary", None, PhoenixCore)
define("singularity", "SINGULARITY", "BOMB ALSO SPAWNS A BLACK HOLE", "legendary", None, Singularity)
