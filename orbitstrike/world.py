"""Die laufende Partie: Entitäten, Kollisionen, Punkte, Ereignisse. Headless testbar."""
from __future__ import annotations

import math
import random
from typing import Any, Dict, Optional

import pyxel

from . import config as C
from . import powerups
from .background import Starfield
from .director import Director
from .entities import Boss, Bullet, Enemy, Entity, Explosion, FloatingText, Particle, Planet, Player, Rocket
from .input import InputState
from .run.hooks import HookBus
from .run.stats import StatBlock

STATUS_KINDS = ("burn", "slow", "freeze")
STATUS_COLORS = {"burn": C.ORANGE, "slow": C.CYAN, "freeze": C.WHITE}
BURN_INTERVAL = 30          # Frames je Brandschaden
MAX_ALLIES = 32
GRAZE_MARGIN = 10           # Graze: Gegnerkugel näher als player.radius + GRAZE_MARGIN


class World:
    def __init__(self, seed: Optional[int] = None, director: Optional[Director] = None) -> None:
        self.rng = random.Random(seed)
        # Eigener Zufall fürs Zeichnen (Wackeln), damit Läufe mit und ohne Fenster gleich bleiben
        self.draw_rng = random.Random()
        self._buffered_rocket = False
        self._buffered_bomb = False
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
        self.hooks = HookBus()
        self.allies: list[Entity] = []          # Drohnen, Klingen; höchstens MAX_ALLIES
        self.modules: list = []                 # angebrachte Module (run/loadout.py)
        self.scrap = 0                          # in diesem Gefecht gesammelter Schrott
        self.scrap_drops = False                # Gegner lassen Schrott fallen
        self.enemy_hp_mult = 1.0                # auf hp und max_hp in add_enemy
        self.enemy_bullet_speed = 1.0           # auf vx, vy in add_enemy_bullet
        self.enemy_tempo = 1.0                  # Faktor auf Enemy.tempo (Mutator FAST FORWARD)
        self.enemy_damage_mult = 1.0            # Faktor auf jeden Gegnerschaden (Mutator GLASS)
        self.hitstop = 0                        # Frames, in denen update nur herunterzählt
        self.elite_kills = 0
        self.boss_kills = 0
        # Freie Schalter für Run und Mutatoren. Ausgewertet werden hier:
        # damage_events (Ereignis "damage", Hit-Stop bei Bosstreffer unter 10 %),
        # overheat_lock (Frames bis die Überhitzung endet, weapons.py),
        # pickup_repel (Pickups fliehen statt angezogen zu werden, powerups.py)
        self.flags: Dict[str, Any] = {}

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
        if self.enemy_bullet_speed != 1.0:
            b.vx *= self.enemy_bullet_speed
            b.vy *= self.enemy_bullet_speed
        self.enemy_bullets.append(b)

    def add_enemy(self, e: Enemy) -> None:
        if self.enemy_hp_mult != 1.0:
            e.hp *= self.enemy_hp_mult
            e.max_hp = e.max_hp * self.enemy_hp_mult
        self.enemies.append(e)

    def add_ally(self, a: Entity) -> bool:
        """Verbündeten hinzufügen (Drohne, Klinge). False, wenn schon MAX_ALLIES leben."""
        if sum(1 for x in self.allies if x.alive) >= MAX_ALLIES:
            return False
        self.allies.append(a)
        return True

    def request_hitstop(self, frames: int) -> None:
        """Spiel für einige Frames anhalten (Treffer-Feedback). Längere Anfrage gewinnt."""
        self.hitstop = max(self.hitstop, int(frames))

    def apply_status(self, enemy: Enemy, kind: str, frames: int) -> None:
        """Statuseffekt setzen oder verlängern (die längere Restdauer gewinnt).

        Bosse sind nie eingefroren: freeze wird zu slow, slow wirkt nur halb so lang.
        """
        if kind not in STATUS_KINDS:
            raise ValueError(f"unbekannter Status {kind!r}")
        if not enemy.alive:
            return
        if enemy.is_boss or getattr(enemy, "boss_part", False):
            # Bosse und ihre Teile (Türme folgen dem Boss im update) nie einfrieren
            if kind == "freeze":
                kind = "slow"
            if kind == "slow":
                frames //= 2
        if frames <= 0:
            return
        if kind == "burn" and "burn" not in enemy.status:
            enemy.burn_tick = 0  # neuer Brand beginnt mit vollem Intervall
        enemy.status[kind] = max(enemy.status.get(kind, 0), int(frames))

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

    def damage_enemy(self, enemy: Enemy, damage: float, source: str = "bullet", can_crit: bool = True) -> None:
        """Schaden an einem Gegner. source nennt die Herkunft (bullet, rocket, splash, bomb, contact,
        burn oder eine Modulquelle) und wird an den Hook enemy_killed weitergereicht.

        Krit-Wurf nur bei crit_chance > 0, sonst wird rng nicht angefasst (Arcade-Determinismus).
        """
        if not enemy.alive:
            return
        crit = False
        if can_crit:
            chance = self.stats.get("crit_chance")
            if chance > 0 and self.rng.random() < chance:
                crit = True
                damage *= self.stats.get("crit_mult")
        if enemy.ward > 0 and source != "contact":
            enemy.ward -= 1
            self.emit("ward_block", x=enemy.x, y=enemy.y)
            return
        mult = enemy.damage_mult
        if crit and mult < 1.0:
            mult = 1.0  # Krits ignorieren Panzerung
        damage *= mult * self.enemy_damage_mult
        hp_before = enemy.hp
        ratio_before = enemy.hp / enemy.max_hp if enemy.max_hp else 0.0
        enemy.hit(self, damage)
        self.emit("enemy_hit", boss=enemy.is_boss)
        if crit:
            self.emit("crit", x=enemy.x, y=enemy.y, amount=damage)
        dealt = hp_before - enemy.hp   # Festung und Türme ignorieren oder kappen Treffer
        if self.flags.get("damage_events") and dealt > 0:
            self.emit("damage", x=enemy.x, y=enemy.y, amount=dealt, crit=crit)
            if enemy.is_boss and enemy.hp > 0 and enemy.max_hp and ratio_before >= 0.1 > enemy.hp / enemy.max_hp:
                self.request_hitstop(3)
        if enemy.hp <= 0:
            enemy.alive = False
            # Im Run (scrap_drops) zählen Bossteile und Drohnen nicht als Abschuss und geben keinen
            # Schrott, sonst ließe sich beim Schwarm-Boss beliebig farmen. Planeten geben keinen Schrott.
            spawned_by_boss = self.scrap_drops and getattr(enemy, "boss_part", False)
            if not spawned_by_boss:
                self.kills += 1
            if enemy.elite:
                self.elite_kills += 1
                if crit:
                    self.request_hitstop(3)
            if enemy.is_boss:
                self.boss_kills += 1
            self.combo += 1
            self.combo_timer = C.COMBO_TIMEOUT
            self.max_combo = max(self.max_combo, self.combo)
            gained = enemy.score_value * self.multiplier
            self.score += gained
            if gained > 1:
                self.add_effect(FloatingText(enemy.x, enemy.y, f"+{gained}", C.YELLOW))
            enemy.on_death(self)
            powerups.maybe_drop(self, enemy)
            if self.scrap_drops and not spawned_by_boss and not isinstance(enemy, Planet):
                powerups.drop_scrap(self, enemy)
            self.emit("boss_defeated" if enemy.is_boss else "enemy_killed", name=enemy.name, score=gained)
            self.hooks.call("enemy_killed", self, enemy=enemy, source=source)

    def damage_player(self, damage: float, contact: bool = False) -> None:
        p = self.player
        if p.invuln or self.game_over:
            return
        damage *= self.stats.get("damage_taken")
        if contact:
            damage *= self.stats.get("contact_damage_taken")
        damage = self.hooks.filter("player_hit", damage, self, contact=contact, shielded=p.shield > 0)
        if damage <= 0:
            return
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
            saved = self.hooks.filter("player_dying", p.hp, self)
            if saved > 0:
                # PHOENIX CORE, EMERGENCY FIELD: Tod verhindert
                p.hp = min(p.max_hp, saved)
                self.emit("player_saved", hp=p.hp)
                return
            p.hp = 0
            p.alive = False
            self.game_over = True
            self.explode(p.x, p.y, 30)
            self.emit("player_dead")

    def splash(self, x: float, y: float, radius: float, damage: float, exclude: Optional[Enemy] = None) -> None:
        for e in self.enemies:
            if e is not exclude and e.alive and (e.x - x) ** 2 + (e.y - y) ** 2 <= (radius + e.radius) ** 2:
                self.damage_enemy(e, damage, source="splash", can_crit=False)

    def use_bomb(self) -> None:
        p = self.player
        if p.bombs <= 0:
            return
        p.bombs -= 1
        self.enemy_bullets.clear()
        for e in list(self.enemies):
            self.damage_enemy(e, 10 if e.is_boss else 999, source="bomb", can_crit=False)
        self.shake = max(self.shake, 15)
        self.add_effect(Explosion(p.x, p.y, 120, C.WHITE))
        self.emit("bomb")
        self.hooks.call("bomb", self)

    # ------------------------------------------------------------------ Ablauf

    def update(self, inp: InputState) -> None:
        self.events = []
        self.volley = []
        if self.hitstop > 0:
            # Hit-Stop: nur herunterzählen, nichts bewegt sich. Flanken-Eingaben merken, damit sie nicht verloren gehen
            self.hitstop -= 1
            self._buffered_rocket = self._buffered_rocket or inp.rocket
            self._buffered_bomb = self._buffered_bomb or inp.bomb
            return
        want_rocket = inp.rocket or self._buffered_rocket
        want_bomb = inp.bomb or self._buffered_bomb
        self._buffered_rocket = self._buffered_bomb = False
        self.frame += 1
        p = self.player

        if not self.game_over:
            p.move(inp, self.stats.get("move_speed"))
            p.update(self)
            weapon = p.weapon
            was_overheated = weapon.overheated
            weapon.update(self, p, inp.fire)
            if self.volley:
                self.hooks.call("fire", self, bullets=list(self.volley))
            if weapon.overheated and not was_overheated:
                self.hooks.call("overheat", self)
            elif was_overheated and not weapon.overheated:
                self.hooks.call("cooled", self)
            if want_rocket and p.rockets > 0:
                p.rockets -= 1
                rocket = Rocket(p.x, p.y - 8)
                self.add_player_bullet(rocket)
                self.emit("rocket")
                self.hooks.call("rocket", self, rocket=rocket)
            if want_bomb:
                self.use_bomb()

        self.director.update(self)

        for group in (self.player_bullets, self.enemy_bullets):
            for ent in list(group):
                if ent.alive:
                    ent.update(self)
        for e in list(self.enemies):
            if e.alive:
                self._update_enemy(e)
        for group in (self.pickups, self.effects, self.allies):
            for ent in list(group):
                if ent.alive:
                    ent.update(self)

        self._collide()
        self.hooks.call("tick", self)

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
        if self.allies:
            self.allies = [a for a in self.allies if a.alive]

    def _update_enemy(self, e: Enemy) -> None:
        """Gegner-Update mit Statuseffekten und Tempo. Ohne beides genau ein update wie bisher."""
        status = e.status
        if status:
            frozen = "freeze" in status
            slowed = "slow" in status
            if "burn" in status:
                e.burn_tick += 1
                if e.burn_tick % BURN_INTERVAL == 0:
                    self.damage_enemy(e, 1.0, source="burn", can_crit=False)
            for kind in list(status):
                status[kind] -= 1
                if status[kind] <= 0:
                    del status[kind]
            if not e.alive or frozen or (slowed and self.frame % 2):
                return
        tempo = e.tempo * self.enemy_tempo
        if tempo == 1.0:
            e.update(self)
            return
        e.tempo_acc += tempo
        steps = int(e.tempo_acc)
        e.tempo_acc -= steps
        for _ in range(steps):
            if e.alive:
                e.update(self)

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
                    dmg = self.hooks.filter("bullet_hit", b.damage, self, bullet=b, enemy=e)
                    src = "rocket" if b.source == "player" else b.source
                    self.damage_enemy(e, dmg, source=src)
                    # direkt getroffenen Gegner nicht doppelt treffen (sonst zwei Ward-Ladungen je Rakete)
                    self.splash(b.x, b.y, b.splash, b.damage / 2, exclude=e)
                    self.explode(b.x, b.y, 16, C.CYAN)
                    b.alive = False
                    break
                if e.id in b.hit_ids:
                    continue
                b.hit_ids.add(e.id)
                dmg = self.hooks.filter("bullet_hit", b.damage, self, bullet=b, enemy=e)
                self.damage_enemy(e, dmg, source="bullet" if b.source == "weapon" else b.source)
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
                    self.damage_enemy(e, 999, source="contact", can_crit=False)
        graze_r2 = (p.radius + GRAZE_MARGIN) ** 2
        for b in self.enemy_bullets:
            if not b.alive:
                continue
            if b.collides(p):
                b.alive = False
                self.damage_player(b.damage)
            elif not self.game_over and not b.grazed and (b.x - p.x) ** 2 + (b.y - p.y) ** 2 <= graze_r2:
                b.grazed = True
                self.emit("graze", x=b.x, y=b.y)
                self.hooks.call("graze", self, bullet=b)
        for pu in self.pickups:
            if pu.alive and pu.collides(p):
                pu.alive = False
                pu.apply(self, p)  # type: ignore[attr-defined]
                kind = getattr(pu, "kind", "?")
                self.emit("pickup", kind=kind)
                self.hooks.call("pickup", self, kind=kind)

    # ------------------------------------------------------------------ Zeichnen

    def draw(self) -> None:  # pragma: no cover
        shaking = self.shake and self.screenshake
        ox = self.draw_rng.uniform(-1, 1) * min(self.shake, 6) if shaking else 0
        oy = self.draw_rng.uniform(-1, 1) * min(self.shake, 6) if shaking else 0
        pyxel.camera(ox, oy)
        self.starfield.draw()
        for group in (self.pickups, self.enemies, self.player_bullets, self.enemy_bullets):
            for ent in group:
                ent.draw()
        for e in self.enemies:
            # Statusringe: Brand orange, langsam cyan, gefroren weiß
            for i, kind in enumerate(k for k in STATUS_KINDS if k in e.status):
                pyxel.circb(e.x, e.y, e.radius + 2 + i * 2, STATUS_COLORS[kind])
        for ent in self.allies:
            ent.draw()
        for module in self.modules:
            module.draw(self)
        if self.player.alive:
            self.player.draw()
        for ent in self.effects:
            ent.draw()
        draw_overlay = getattr(self.director, "draw_overlay", None)
        if draw_overlay is not None:
            draw_overlay(self)  # Elite-Umrandungen, Mutator-Overlays (EncounterDirector)
        pyxel.camera()
