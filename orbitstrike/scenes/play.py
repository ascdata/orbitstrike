"""Laufendes Spiel mit Pausenmenü und Attract-Demo (DemoPilot)."""
from __future__ import annotations

import math
from typing import TYPE_CHECKING, Optional

import pyxel

from .. import audio
from .. import config as C
from .. import gfx
from .. import settings as st
from ..hud import HudState, draw_hud
from ..input import InputState
from ..world import World
from .base import DEMO_LENGTH, Menu, Scene, any_input, big_text_center

if TYPE_CHECKING:  # pragma: no cover
    from ..app import App


class DemoPilot:
    """Einfacher Autopilot für die Attract-Demo."""

    def __init__(self) -> None:
        self.n = 0

    def read(self, world: World) -> InputState:
        self.n += 1
        t = self.n / 40
        tx = C.WIDTH / 2 + math.sin(t) * 170
        target = world.nearest_enemy(world.player.x, world.player.y)
        if target is not None and self.n % 200 < 120:
            tx = target.x
        p = world.player
        return InputState(
            mouse_x=tx,
            mouse_y=C.HEIGHT - 70 + math.cos(t * 1.3) * 30,
            fire=p.weapon.heat < p.weapon.max_heat * 0.85 and not p.weapon.overheated,
            rocket=self.n % 45 == 0,
            bomb=len(world.enemy_bullets) > 25 and self.n % 30 == 0,
        )


class PlayScene(Scene):
    PAUSE_ITEMS = ("RESUME", "SETTINGS", "QUIT TO TITLE")

    def __init__(self, app: "App", seed: Optional[int] = None, demo: bool = False) -> None:
        super().__init__(app)
        self.world = World(seed)
        self.demo = demo
        self.pilot = DemoPilot() if demo else None
        settings = getattr(app, "settings", None) or st.Settings()
        st.apply_to_world(settings, self.world)
        self.hud = HudState()
        # Optionale Saft-Schicht (juice.JuiceLayer): Schadenszahlen, Banner. Arcade bleibt ohne
        self.juice = None
        self.paused = False
        self.pause_menu = Menu(self.PAUSE_ITEMS, 170, spacing=18, width=180)
        self.over_timer = 0
        self._music = False

    def enter(self) -> None:
        if not self._music:
            self._music = True
            audio.play_music("stage")

    def _toggle_pause(self) -> None:
        self.paused = not self.paused
        self.pause_menu.index = 0

    def update(self, inp: InputState) -> None:
        super().update(inp)
        if self.demo:
            self._update_demo(inp)
            return
        if inp.pause and not self.world.game_over:
            self._toggle_pause()
            return
        if self.paused:
            # Audio-Uhr weiterlaufen lassen, damit nach einem Jingle die Musik auch in der Pause weitergeht
            audio.handle_events([])
            self._update_pause(inp)
            return
        self._step(inp)
        if self.world.game_over:
            self.over_timer += 1
            if self.over_timer > 60:
                from .gameover import GameOverScene

                self.app.change(GameOverScene(self.app, self.world))

    def _update_pause(self, inp: InputState) -> None:
        if inp.back:
            self._toggle_pause()
            return
        action = self.pause_menu.update(inp)
        if action is None or action[0] != "select":
            return
        choice = self.PAUSE_ITEMS[action[1]]
        from .settings_scene import SettingsScene
        from .title import TitleScene

        if choice == "RESUME":
            self._toggle_pause()
        elif choice == "SETTINGS":
            self.app.change(SettingsScene(self.app, back_to=self))
        elif choice == "QUIT TO TITLE":
            self.app.change(TitleScene(self.app))

    def _update_demo(self, inp: InputState) -> None:
        from .title import TitleScene

        if self.frame > 5 and any_input(inp):
            self.app.change(TitleScene(self.app))
            return
        assert self.pilot is not None
        self._step(self.pilot.read(self.world))
        if self.world.game_over:
            self.over_timer += 1
        if self.frame > DEMO_LENGTH or self.over_timer > 60:
            self.app.change(TitleScene(self.app))

    def _step(self, inp: InputState) -> None:
        w = self.world
        w.update(inp)
        if self.frame == 1 and not any(name == "stage_start" for name, _ in w.events):
            # Rückfall, solange der Director kein eigenes stage_start sendet
            d = w.director
            w.emit("stage_start", stage=getattr(d, "stage", 1), title=getattr(d, "stage_title", ""))
        self.hud.update(w)
        if self.juice is not None:
            self.juice.update(w)
        audio.handle_events(w.events)
        for name, _ in w.events:
            if name == "boss_spawn":
                audio.play_music("boss")
            elif name == "boss_defeated":
                audio.play_music("stage")

    def draw(self) -> None:  # pragma: no cover
        pyxel.cls(C.BLACK)
        self.world.draw()
        if self.juice is not None:
            self.juice.draw()
        if self.demo:
            draw_hud(self.world, self.hud, self.app.highscores.best)
            pyxel.rect(0, C.HEIGHT / 2 - 16, C.WIDTH, 30, C.BLACK)
            big_text_center(C.HEIGHT / 2 - 12, "DEMO", C.YELLOW if (self.frame // 15) % 2 else C.ORANGE, 2)
            gfx.text_center(C.HEIGHT / 2 + 4, "PRESS ANY KEY", C.WHITE)
            return
        draw_hud(self.world, self.hud, self.app.highscores.best)
        if self.paused:
            pyxel.dither(0.6)
            pyxel.rect(0, 0, C.WIDTH, C.HEIGHT, C.BLACK)
            pyxel.dither(1.0)
            pyxel.rect(C.WIDTH / 2 - 110, 110, 220, 130, C.BLACK)
            pyxel.rectb(C.WIDTH / 2 - 110, 110, 220, 130, C.LIGHT_BLUE)
            big_text_center(124, "PAUSED", C.WHITE, 3)
            self.pause_menu.draw()
            gfx.text_center(226, "P / ESC TO RESUME", C.GRAY)
