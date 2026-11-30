"""Die laufende Partie: Entitäten, Kollisionen, Punkte, Ereignisse. Headless testbar."""
from __future__ import annotations

import math
import random
from typing import Optional

import pyxel

from . import config as C
from . import powerups
from .background import Starfield
from .director import Director
from .entities import Boss, Bullet, Enemy, Entity, Explosion, FloatingText, Particle, Player, Rocket
from .input import InputState
from .run.stats import StatBlock


class World:
    def __init__(self, seed: Optional[int] = None, director: Optional[Director] = None) -> None:
        self.rng = random.Random(seed)
        self.frame = 0
        self.player = Player(C.WIDTH / 2, C.HEIGHT - 60)
        self.player_bullets: list[Entity] = []   # Bullet und Rocket
        self.enemy_bullets: list[Bullet] = []
        self.enemies: list[Enemy] = []
        self.pickups: list[Entity] = []
        self.effects: list[Entity] = []
        self.score = 0
        self.kills = 0
        self.combo = 0
        self.combo_timer = 0
        self.max_combo = 0
        self.shake = 0
        self.screenshake = True    # Einstellung: Wackeln beim Zeichnen anwenden
        self.difficulty = 1.0      # Einstellung: Schwierigkeitsfaktor (Easy < 1 < Hard)
        self.events: list[tuple[str, dict]] = []
        self.director = director or Director()
        self.starfield = Starfield(self.rng)
        self.game_over = False
        # Roguelike-Einhängepunkte, Standardwerte neutral (Arcade unverändert)
        self.stats = StatBlock()
        self.volley: list[Entity] = []          # in diesem Frame abgefeuerte Spielerprojektile

    # ------------------------------------------------------------------ Hilfen

    def emit(self, event: str, **data) -> None:
        """Ereignis für Audio, HUD, Statistik. Wird jeden Frame geleert."""
        self.events.append((event, data))

    def add_player_bullet(self, b: Entity, scale: bool = True) -> None:
        """Spielerprojektil hinzufügen. scale=True wendet die Werte aus stats an.

        Kugeln: Schaden x damage, Durchschlag + pierce, Tempo x projectile_speed.
        Raketen: Schaden x rocket_damage, Explosionsradius x rocket_radius.
        Abgeleitete Projektile (Splitter, Kopien) mit bereits fertigen Werten nutzen scale=False.
        """
        if scale:
            s = self.stats
            if isinstance(b, Rocket):
                b.damage *= s.get("rocket_damage")
                b.splash *= s.get("rocket_radius")
            elif isinstance(b, Bullet):
                b.damage *= s.get("damage")
                b.pierce += int(s.get("pierce"))
                speed = s.get("projectile_speed")
                if speed != 1.0:
                    b.vx *= speed
                    b.vy *= speed
                    if hasattr(b, "speed"):
                        b.speed *= speed  # type: ignore[attr-defined]
        self.player_bullets.append(b)
        self.volley.append(b)

    def add_enemy_bullet(self, b: Bullet) -> None:
        self.enemy_bullets.append(b)

    def add_enemy(self, e: Enemy) -> None:
        self.enemies.append(e)

    def add_pickup(self, p: Entity) -> None:
        self.pickups.append(p)

    def add_effect(self, e: Entity) -> None:
        if len(self.effects) < 600:
            self.effects.append(e)

    @property
    def boss(self) -> Optional[Boss]:
        for e in self.enemies:
            if e.is_boss and e.alive:
                return e  # type: ignore[return-value]
        return None

    @property
    def multiplier(self) -> int:
        return 1 + min(self.combo // 10, 7)

    def nearest_enemy(self, x: float, y: float) -> Optional[Enemy]:
        best, best_d = None, float("inf")
        for e in self.enemies:
            if not e.alive or e.y < -10:
                continue
            d = (e.x - x) ** 2 + (e.y - y) ** 2
            if d < best_d:
                best, best_d = e, d
        return best

    def explode(self, x: float, y: float, size: float = 12, color: int = C.YELLOW) -> None:
        self.add_effect(Explosion(x, y, size, color))
        for _ in range(int(size // 2) + 4):
            a = self.rng.uniform(0, math.tau)
            s = self.rng.uniform(0.5, 2.5)
            self.add_effect(Particle(x, y, math.cos(a) * s, math.sin(a) * s, self.rng.randint(8, 20),
                                     self.rng.choice([C.YELLOW, C.ORANGE, C.RED, C.WHITE])))
        self.emit("explosion", size=size)

    # ------------------------------------------------------------------ Schaden

    def damage_enemy(self, enemy: Enemy, damage: float) -> None:
        if not enemy.alive:
            return
        enemy.hit(self, damage)
        self.emit("enemy_hit", boss=enemy.is_boss)
        if enemy.hp <= 0:
            enemy.alive = False
            self.kills += 1
            self.combo += 1
            self.combo_timer = C.COMBO_TIMEOUT
            self.max_combo = max(self.max_combo, self.combo)
            gained = enemy.score_value * self.multiplier
            self.score += gained
            if gained > 1:
                self.add_effect(FloatingText(enemy.x, enemy.y, f"+{gained}", C.YELLOW))
            enemy.on_death(self)
            powerups.maybe_drop(self, enemy)
            self.emit("boss_defeated" if enemy.is_boss else "enemy_killed", name=enemy.name, score=gained)

    def damage_player(self, damage: float, contact: bool = False) -> None:
        p = self.player
        if p.invuln or self.game_over:
            return
        damage *= self.stats.get("damage_taken")
        if contact:
            damage *= self.stats.get("contact_damage_taken")
        if p.shield > 0:
            p.shield -= 1
            p.invuln = C.PLAYER_INVULN_FRAMES // 2
            self.emit("shield_hit")
            return
        p.hp -= damage
        p.invuln = C.PLAYER_INVULN_FRAMES
        self.combo = 0
        self.shake = max(self.shake, 8)
        self.explode(p.x, p.y, 10, C.RED)
        self.emit("player_hit", hp=p.hp)
        if p.hp <= 0:
            p.hp = 0
            p.alive = False
            self.game_over = True
            self.explode(p.x, p.y, 30)
            self.emit("player_dead")

    def splash(self, x: float, y: float, radius: float, damage: float) -> None:
        for e in self.enemies:
            if e.alive and (e.x - x) ** 2 + (e.y - y) ** 2 <= (radius + e.radius) ** 2:
                self.damage_enemy(e, damage)

    def use_bomb(self) -> None:
        p = self.player
        if p.bombs <= 0:
            return
        p.bombs -= 1
        self.enemy_bullets.clear()
        for e in list(self.enemies):
            self.damage_enemy(e, 10 if e.is_boss else 999)
        self.shake = max(self.shake, 15)
        self.add_effect(Explosion(p.x, p.y, 120, C.WHITE))
        self.emit("bomb")

    # ------------------------------------------------------------------ Ablauf

    def update(self, inp: InputState) -> None:
        self.events = []
        self.volley = []
        self.frame += 1
        p = self.player

        if not self.game_over:
            p.move(inp, self.stats.get("move_speed"))
            p.update(self)
            p.weapon.update(self, p, inp.fire)
            if inp.rocket and p.rockets > 0:
                p.rockets -= 1
                self.add_player_bullet(Rocket(p.x, p.y - 8))
                self.emit("rocket")
            if inp.bomb:
                self.use_bomb()

        self.director.update(self)

        for group in (self.player_bullets, self.enemy_bullets, self.enemies, self.pickups, self.effects):
            for ent in list(group):
                if ent.alive:
                    ent.update(self)

        self._collide()

        if self.combo_timer:
            self.combo_timer -= 1
            if self.combo_timer == 0:
                self.combo = 0
        if self.shake:
            self.shake -= 1
        self.starfield.speed = 2.5 if getattr(self.director, "phase", "") == "intro" else 1.0
        self.starfield.update()

        self.player_bullets = [b for b in self.player_bullets if b.alive]
        self.enemy_bullets = [b for b in self.enemy_bullets if b.alive]
        self.enemies = [e for e in self.enemies if e.alive]
        self.pickups = [p_ for p_ in self.pickups if p_.alive]
        self.effects = [e for e in self.effects if e.alive]

    def _collide(self) -> None:
        p = self.player
        # Spielerprojektile gegen Gegner
        for b in self.player_bullets:
            if not b.alive:
                continue
            for e in self.enemies:
                if not e.alive or not b.collides(e):
                    continue
                if isinstance(b, Rocket):
                    self.damage_enemy(e, b.damage)
                    self.splash(b.x, b.y, b.splash, b.damage / 2)
                    self.explode(b.x, b.y, 16, C.CYAN)
                    b.alive = False
                    break
                if e.id in b.hit_ids:
                    continue
                b.hit_ids.add(e.id)
                self.damage_enemy(e, b.damage)
                self.add_effect(Particle(b.x, b.y, 0, 1, 6, C.WHITE))
                if b.pierce > 0:
                    b.pierce -= 1
                else:
                    b.alive = False
                    break
        if self.game_over:
            return
        # Gegner und Gegnerprojektile gegen Spieler
        for e in self.enemies:
            if e.alive and e.collides(p):
                self.damage_player(e.contact_damage, contact=True)
                if not e.is_boss:
                    self.damage_enemy(e, 999)
        for b in self.enemy_bullets:
            if b.alive and b.collides(p):
                b.alive = False
                self.damage_player(b.damage)
        for pu in self.pickups:
            if pu.alive and pu.collides(p):
                pu.alive = False
                pu.apply(self, p)  # type: ignore[attr-defined]
                self.emit("pickup", kind=getattr(pu, "kind", "?"))

    # ------------------------------------------------------------------ Zeichnen

    def draw(self) -> None:  # pragma: no cover
        shaking = self.shake and self.screenshake
        ox = self.rng.uniform(-1, 1) * min(self.shake, 6) if shaking else 0
        oy = self.rng.uniform(-1, 1) * min(self.shake, 6) if shaking else 0
        pyxel.camera(ox, oy)
        self.starfield.draw()
        for group in (self.pickups, self.enemies, self.player_bullets, self.enemy_bullets):
            for ent in group:
                ent.draw()
        if self.player.alive:
            self.player.draw()
        for ent in self.effects:
            ent.draw()
        pyxel.camera()
