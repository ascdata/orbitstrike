"""Szenen: Titel, Spiel (mit Pause), Game Over. Schnittstelle: Scene.update(inp) / Scene.draw()."""
from __future__ import annotations

from typing import TYPE_CHECKING, Optional

import pyxel

from . import audio
from . import config as C
from . import gfx
from .background import Starfield
from .hud import draw_hud
from .input import InputState
from .world import World

if TYPE_CHECKING:  # pragma: no cover
    from .app import App


class Scene:
    def __init__(self, app: "App") -> None:
        self.app = app
        self.frame = 0

    def enter(self) -> None:
        pass

    def update(self, inp: InputState) -> None:
        self.frame += 1

    def draw(self) -> None:  # pragma: no cover
        pass


class TitleScene(Scene):
    def __init__(self, app: "App") -> None:
        super().__init__(app)
        import random

        self.stars = Starfield(random.Random())

    def enter(self) -> None:
        audio.play_music("title")

    def update(self, inp: InputState) -> None:
        super().update(inp)
        self.stars.update()
        if inp.confirm and self.frame > 10:
            self.app.change(PlayScene(self.app))
        elif inp.back:
            self.app.quit()

    def draw(self) -> None:  # pragma: no cover
        pyxel.cls(C.BLACK)
        self.stars.draw()
        gfx.text_center(110, "O R B I T S T R I K E", C.YELLOW)
        gfx.draw_ship(C.WIDTH / 2 - 8, 140, C.YELLOW, flame=(self.frame // 3) % 2)
        if (self.frame // 15) % 2 == 0:
            gfx.text_center(190, "PRESS SPACE OR CLICK TO START", C.WHITE)
        gfx.text_center(230, "MOUSE / WASD MOVE   LMB / SPACE FIRE", C.GRAY)
        gfx.text_center(240, "RMB / E ROCKET   MMB / Q BOMB   P PAUSE", C.GRAY)


class PlayScene(Scene):
    def __init__(self, app: "App", seed: Optional[int] = None) -> None:
        super().__init__(app)
        self.world = World(seed)
        self.paused = False
        self.over_timer = 0

    def enter(self) -> None:
        audio.play_music("stage")

    def update(self, inp: InputState) -> None:
        super().update(inp)
        if inp.pause and not self.world.game_over:
            self.paused = not self.paused
            return
        if self.paused:
            if inp.back:
                self.app.change(TitleScene(self.app))
            return
        self.world.update(inp)
        audio.handle_events(self.world.events)
        for name, _ in self.world.events:
            if name == "boss_spawn":
                audio.play_music("boss")
            elif name == "boss_defeated":
                audio.play_music("stage")
        if self.world.game_over:
            self.over_timer += 1
            if self.over_timer > 60:
                self.app.change(GameOverScene(self.app, self.world))

    def draw(self) -> None:  # pragma: no cover
        pyxel.cls(C.BLACK)
        self.world.draw()
        draw_hud(self.world)
        if self.paused:
            pyxel.dither(0.5)
            pyxel.rect(0, 0, C.WIDTH, C.HEIGHT, C.BLACK)
            pyxel.dither(1.0)
            gfx.text_center(160, "PAUSED", C.WHITE)
            gfx.text_center(176, "P TO RESUME   ESC FOR TITLE", C.GRAY)


class GameOverScene(Scene):
    def __init__(self, app: "App", world: World) -> None:
        super().__init__(app)
        self.world = world

    def enter(self) -> None:
        audio.play_music("gameover")

    def update(self, inp: InputState) -> None:
        super().update(inp)
        self.world.starfield.update()
        if self.frame > 30 and inp.confirm:
            self.app.change(PlayScene(self.app))
        elif self.frame > 30 and inp.back:
            self.app.change(TitleScene(self.app))

    def draw(self) -> None:  # pragma: no cover
        pyxel.cls(C.BLACK)
        self.world.starfield.draw()
        gfx.text_center(120, "GAME OVER", C.RED)
        gfx.text_center(140, f"SCORE {self.world.score}", C.WHITE)
        gfx.text_center(150, f"KILLS {self.world.kills}   MAX COMBO {self.world.max_combo}", C.GRAY)
        gfx.text_center(160, self.world.director.stage_name, C.LIGHT_BLUE)
        if self.frame > 30:
            gfx.text_center(200, "SPACE: RETRY   ESC: TITLE", C.WHITE)
