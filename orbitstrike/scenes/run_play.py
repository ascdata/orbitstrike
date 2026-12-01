"""Gefecht im Run: wie PlayScene, aber ohne Highscore-Pfad und mit Rückmeldung an den Controller.

Ablauf: bei encounter_clear 60 Frames Siegesbanner (DARKNESS endet, Restkugeln verschwinden),
dann controller.combat_finished(harvest(world)); bei Game Over nach 60 Frames ebenso (verloren).
Pause-Menü: RESUME, SETTINGS, ABANDON RUN. Run-HUD (Task 11) und Saft (Task 12) werden per
Import mit Rückfall eingebunden. update() ruft Pyxel nie auf.
"""
from __future__ import annotations

import importlib
from typing import TYPE_CHECKING, Any, Callable, Optional

import pyxel

from .. import audio
from .. import config as C
from .. import gfx
from ..hud import HudState, draw_hud
from ..input import InputState
from ..run.combat import harvest, lift_darkness
from .base import Menu, Scene, big_text_center

if TYPE_CHECKING:  # pragma: no cover
    from ..app import App
    from ..world import World

CLEAR_FRAMES = 60
OVER_FRAMES = 60


def _optional(module_name: str, attr: str) -> Any:
    """Attribut aus einem Modul, das ein paralleler Task liefert; None, solange es fehlt."""
    try:
        module = importlib.import_module(module_name)
    except ImportError:
        return None
    return getattr(module, attr, None)


class RunPlayScene(Scene):
    PAUSE_ITEMS = ("RESUME", "SETTINGS", "ABANDON RUN")

    def __init__(self, app: "App", controller: Any, world: "World") -> None:
        super().__init__(app)
        self.controller = controller
        self.world = world
        settings = getattr(app, "settings", None)
        if settings is not None:
            world.screenshake = settings.screenshake
        self.hud = HudState()
        juice_cls = _optional("orbitstrike.juice", "JuiceLayer")
        self.juice = juice_cls() if juice_cls is not None else None
        self._draw_run_hud: Optional[Callable[..., None]] = _optional("orbitstrike.run_hud", "draw_run_hud")
        self.paused = False
        self.pause_menu = Menu(self.PAUSE_ITEMS, 170, spacing=18, width=180)
        self.clear_timer = 0
        self.over_timer = 0
        self.reported = False
        self._music = False

    def enter(self) -> None:
        if not self._music:
            self._music = True
            audio.play_music("stage")

    def _toggle_pause(self) -> None:
        self.paused = not self.paused
        self.pause_menu.index = 0

    # ------------------------------------------------------------------ Ablauf

    def update(self, inp: InputState) -> None:
        super().update(inp)
        if self.reported:
            return
        w = self.world
        if inp.pause and not w.game_over and not self.clear_timer:
            self._toggle_pause()
            return
        if self.paused:
            audio.handle_events([])
            self._update_pause(inp)
            return
        self._step(inp)
        if w.game_over:
            self.over_timer += 1
            if self.over_timer > OVER_FRAMES:
                self._report()
        elif self.clear_timer:
            self.clear_timer += 1
            if self.clear_timer > CLEAR_FRAMES:
                self._report()

    def _report(self) -> None:
        self.reported = True
        self.controller.combat_finished(harvest(self.world))

    def _update_pause(self, inp: InputState) -> None:
        if inp.back:
            self._toggle_pause()
            return
        action = self.pause_menu.update(inp)
        if action is None or action[0] != "select":
            return
        choice = self.PAUSE_ITEMS[action[1]]
        if choice == "RESUME":
            self._toggle_pause()
        elif choice == "SETTINGS":
            from .settings_scene import SettingsScene

            self.app.change(SettingsScene(self.app, back_to=self))
        elif choice == "ABANDON RUN":
            self.reported = True
            self.controller.abandon()

    def _step(self, inp: InputState) -> None:
        w = self.world
        w.update(inp)
        self.hud.update(w)
        if self.juice is not None:
            self.juice.update(w)
        audio.handle_events(w.events)
        self._handle_events()

    def _handle_events(self) -> None:
        w = self.world
        for name, _ in w.events:
            if name == "boss_spawn":
                audio.play_music("boss")
            elif name == "boss_defeated":
                audio.play_music("stage")
            elif name == "encounter_clear" and not self.clear_timer and not w.game_over:
                self.clear_timer = 1
                lift_darkness(w)
                # Siegesbanner ohne Restgefahr: Kugeln und Planeten verschwinden
                w.enemy_bullets.clear()
                for e in w.enemies:
                    e.alive = False

    # ------------------------------------------------------------------ Zeichnen

    def draw(self) -> None:  # pragma: no cover
        pyxel.cls(C.BLACK)
        w = self.world
        w.draw()
        if self.juice is not None:
            self.juice.draw()
        draw_hud(w, self.hud, 0)
        state = self.controller.state
        if self._draw_run_hud is not None:
            self._draw_run_hud(w, state)
        else:
            self._draw_run_extras(state)
        if self.clear_timer:
            pyxel.rect(0, C.HEIGHT / 2 - 26, C.WIDTH, 44, C.BLACK)
            col = C.YELLOW if (self.frame // 6) % 2 else C.ORANGE
            big_text_center(C.HEIGHT / 2 - 20, "COMBAT CLEAR", col, 3)
            gfx.text_center(C.HEIGHT / 2 + 6, f"SCRAP +{w.scrap}", C.LIGHT_BLUE)
        if self.paused:
            pyxel.dither(0.6)
            pyxel.rect(0, 0, C.WIDTH, C.HEIGHT, C.BLACK)
            pyxel.dither(1.0)
            pyxel.rect(C.WIDTH / 2 - 110, 110, 220, 130, C.BLACK)
            pyxel.rectb(C.WIDTH / 2 - 110, 110, 220, 130, C.LIGHT_BLUE)
            big_text_center(124, "PAUSED", C.WHITE, 3)
            self.pause_menu.draw()
            gfx.text_center(226, "P / ESC TO RESUME", C.GRAY)

    def _draw_run_extras(self, state: Any) -> None:  # pragma: no cover
        """Rückfall ohne run_hud: Schrott und Modul-Kürzel zwischen den unteren Panels."""
        from .map import module_short

        y = C.HEIGHT - 34
        x0, x1 = 162, C.WIDTH - 112
        pyxel.text(x0, y, f"SCRAP {state.scrap + self.world.scrap}", C.YELLOW)
        x, row = x0, y + 10
        for module in self.world.modules:
            short = module_short(str(getattr(module, "id", "?")))
            width = len(short) * 4 + 4
            if x + width > x1:
                row += 11
                x = x0
                if row > C.HEIGHT - 10:
                    break
            pyxel.rectb(x, row, width, 9, C.DARK_BLUE)
            pyxel.text(x + 2, row + 2, short, C.LIGHT_BLUE)
            x += width + 2
