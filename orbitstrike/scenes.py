"""Szenen: Titel, Spiel (mit Pause und Attract-Demo), Einstellungen, Hilfe, Highscores, Game Over.

Schnittstelle: Scene.update(inp) / Scene.draw(). update() ruft Pyxel nie auf, damit die Szenen
headless mit einem schlanken App-Ersatz getestet werden können. Die App muss bereitstellen:
change(scene), quit(), settings, highscores, save_settings(), apply_settings().
"""
from __future__ import annotations

import math
import random
from typing import TYPE_CHECKING, Callable, List, Optional, Sequence, Tuple, Union

import pyxel

from . import audio
from . import config as C
from . import gfx
from . import highscores as hs
from . import settings as st
from .background import Starfield
from .hud import HudState, big_text, big_text_center, draw_hud
from .input import InputState
from .world import World

if TYPE_CHECKING:  # pragma: no cover
    from .app import App

ATTRACT_DELAY = 20 * C.FPS      # Inaktivität auf dem Titel bis zur Demo
DEMO_LENGTH = 40 * C.FPS        # maximale Länge der Demo


def any_input(inp: InputState) -> bool:
    """True, wenn in diesem Frame eine Taste, ein Klick oder eine Richtung kam."""
    return bool(inp.confirm or inp.back or inp.pause or inp.up or inp.down or inp.left or inp.right
                or inp.click or inp.fire or inp.rocket or inp.bomb or inp.text or inp.move_x or inp.move_y)


def format_time(frames: int) -> str:
    secs = max(0, int(frames)) // C.FPS
    return f"{secs // 60:02d}:{secs % 60:02d}"


# ---------------------------------------------------------------------- Menü


Label = Union[str, Callable[[], str]]


class Menu:
    """Vertikales Menü mit Tastatur, Gamepad und Maus (Hover wählt, Klick löst aus)."""

    def __init__(self, items: Sequence[Label], y: float, spacing: int = 16, width: int = 200,
                 x: Optional[float] = None) -> None:
        self.items = list(items)
        self.y = y
        self.spacing = spacing
        self.width = width
        self.cx = C.WIDTH / 2 if x is None else x
        self.index = 0
        self.hover: Optional[int] = None
        self.frame = 0
        self.flash = 0  # kurzes Aufleuchten nach Auswahl

    def label(self, i: int) -> str:
        item = self.items[i]
        return item() if callable(item) else item

    def rect(self, i: int) -> Tuple[float, float, float, float]:
        return (self.cx - self.width / 2, self.y + i * self.spacing - 4, self.width, self.spacing - 2)

    def hit(self, mx: Optional[float], my: Optional[float]) -> Optional[int]:
        if mx is None or my is None:
            return None
        for i in range(len(self.items)):
            x, y, w, h = self.rect(i)
            if x <= mx < x + w and y <= my < y + h:
                return i
        return None

    def update(self, inp: InputState) -> Optional[Tuple[str, int]]:
        """Liefert ("select" | "left" | "right", index) oder None."""
        self.frame += 1
        if self.flash:
            self.flash -= 1
        n = len(self.items)
        self.hover = self.hit(inp.mouse_x, inp.mouse_y)
        if self.hover is not None:
            self.index = self.hover
        if inp.up:
            self.index = (self.index - 1) % n
        if inp.down:
            self.index = (self.index + 1) % n
        if inp.click:
            # Klick nur auf einem Eintrag auslösen, Klicks ins Leere ignorieren
            if self.hover is not None:
                self.flash = 6
                return ("select", self.hover)
            return None
        if inp.confirm:
            self.flash = 6
            return ("select", self.index)
        if inp.left:
            return ("left", self.index)
        if inp.right:
            return ("right", self.index)
        return None

    def draw(self) -> None:  # pragma: no cover (Grafik)
        for i in range(len(self.items)):
            text = self.label(i)
            x, y, w, h = self.rect(i)
            ty = y + 4
            if i == self.index:
                pulse = (self.frame // 4) % 2
                pyxel.dither(0.5)
                pyxel.rect(x, y, w, h, C.DARK_BLUE)
                pyxel.dither(1.0)
                pyxel.rectb(x, y, w, h, C.WHITE if self.flash and pulse else C.LIGHT_BLUE)
                col = C.YELLOW
                off = 3 + (self.frame // 6) % 2
                tw = len(text) * 4
                pyxel.tri(self.cx - tw / 2 - 8 - off, ty, self.cx - tw / 2 - 8 - off, ty + 4,
                          self.cx - tw / 2 - 5 - off, ty + 2, col)
                pyxel.tri(self.cx + tw / 2 + 7 + off, ty, self.cx + tw / 2 + 7 + off, ty + 4,
                          self.cx + tw / 2 + 4 + off, ty + 2, col)
            else:
                col = C.GRAY if i != self.hover else C.WHITE
            gfx.text_center(ty, text, col, x=self.cx)


# ---------------------------------------------------------------------- Basis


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


class _StarScene(Scene):
    """Szene mit eigenem Sternenhintergrund."""

    def __init__(self, app: "App") -> None:
        super().__init__(app)
        self.stars = Starfield(random.Random())

    def update(self, inp: InputState) -> None:
        super().update(inp)
        self.stars.update()

    def draw_back(self) -> None:  # pragma: no cover
        pyxel.cls(C.BLACK)
        self.stars.draw()


# ---------------------------------------------------------------------- Titel


def draw_logo(frame: int, cy: float = 70) -> None:  # pragma: no cover (Grafik)
    """Animiertes Logo: wellende Großbuchstaben, Farbverlauf und ein Mond auf einer Umlaufbahn."""
    word1, word2 = "ORBIT", "STRIKE"
    scale1, scale2 = 8, 6
    cx = C.WIDTH / 2
    # Umlaufbahn hinter dem Schriftzug
    rx, ry = 150, 30
    a = frame / 40
    for i in range(48):
        t = i / 48 * math.tau
        if math.sin(t) < 0:
            pyxel.pset(cx + math.cos(t) * rx, cy + 22 + math.sin(t) * ry, C.DARK_BLUE)
    moon_back = math.sin(a) < 0
    mx, my = cx + math.cos(a) * rx, cy + 22 + math.sin(a) * ry
    if moon_back:
        pyxel.circ(mx, my, 4, C.PURPLE)

    colors1 = (C.YELLOW, C.ORANGE, C.RED, C.PINK, C.PEACH)
    left = cx - len(word1) * 2 * scale1
    for i, ch in enumerate(word1):
        y = cy - 22 + math.sin(frame / 8 + i * 0.7) * 3
        x = left + i * 4 * scale1
        big_text(x + 3, y + 3, ch, C.NAVY, scale1)
        big_text(x, y, ch, colors1[(i + frame // 10) % len(colors1)], scale1)
    left = cx - len(word2) * 2 * scale2
    for i, ch in enumerate(word2):
        y = cy + 30 + math.sin(frame / 8 + i * 0.7 + 2) * 2
        x = left + i * 4 * scale2
        big_text(x + 2, y + 2, ch, C.PURPLE, scale2)
        big_text(x, y, ch, C.CYAN if (frame // 20 + i) % 6 else C.WHITE, scale2)

    for i in range(48):
        t = i / 48 * math.tau
        if math.sin(t) >= 0:
            pyxel.pset(cx + math.cos(t) * rx, cy + 22 + math.sin(t) * ry, C.LIGHT_BLUE)
    if not moon_back:
        pyxel.circ(mx, my, 5, C.LIME)
        pyxel.circ(mx - 1, my - 1, 2, C.WHITE)
    # Funkeln über dem Logo
    sx = (frame * 7) % 300 + cx - 150
    if (frame // 3) % 8 == 0:
        pyxel.pset(sx, cy - 26, C.WHITE)
        pyxel.line(sx - 2, cy - 26, sx + 2, cy - 26, C.WHITE)
        pyxel.line(sx, cy - 28, sx, cy - 24, C.WHITE)


class TitleScene(_StarScene):
    ITEMS = ("START", "HIGHSCORES", "SETTINGS", "HOW TO PLAY", "QUIT")

    def __init__(self, app: "App") -> None:
        super().__init__(app)
        self.menu = Menu(self.ITEMS, 200)
        self.idle = 0
        self._mouse: Tuple[Optional[float], Optional[float]] = (None, None)
        self._music = False

    def enter(self) -> None:
        if not self._music:
            self._music = True
            audio.play_music("title")

    def update(self, inp: InputState) -> None:
        super().update(inp)
        mouse = (inp.mouse_x, inp.mouse_y)
        if any_input(inp) or (mouse != self._mouse and self._mouse != (None, None)):
            self.idle = 0
        else:
            self.idle += 1
        self._mouse = mouse
        if self.idle > ATTRACT_DELAY:
            self.app.change(PlayScene(self.app, demo=True))
            return
        if self.frame < 8:
            return
        if inp.back:
            self.menu.index = len(self.ITEMS) - 1
            return
        action = self.menu.update(inp)
        if action is None or action[0] != "select":
            return
        choice = self.ITEMS[action[1]]
        if choice == "START":
            self.app.change(PlayScene(self.app))
        elif choice == "HIGHSCORES":
            self.app.change(HighscoreScene(self.app, back_to=self))
        elif choice == "SETTINGS":
            self.app.change(SettingsScene(self.app, back_to=self))
        elif choice == "HOW TO PLAY":
            self.app.change(HelpScene(self.app, back_to=self))
        elif choice == "QUIT":
            self.app.quit()

    def draw(self) -> None:  # pragma: no cover
        self.draw_back()
        draw_logo(self.frame)
        # Schiff fliegt unter dem Logo hin und her
        sx = C.WIDTH / 2 - 8 + math.sin(self.frame / 30) * 120
        gfx.draw_ship(sx, 160, C.YELLOW, tilt=math.cos(self.frame / 30), flame=(self.frame // 3) % 2)
        self.menu.draw()
        best = self.app.highscores.best
        if best:
            gfx.text_center(296, f"HIGH SCORE {best:07d}", C.YELLOW)
        if (self.frame // 20) % 3:
            gfx.text_center(312, "ARROWS / MOUSE / GAMEPAD   ENTER OR CLICK TO SELECT", C.GRAY)
        pyxel.text(4, C.HEIGHT - 10, "V" + _version(), C.DARK_BLUE)


def _version() -> str:
    from . import __version__

    return __version__


# ---------------------------------------------------------------------- Einstellungen


class SettingsScene(_StarScene):
    def __init__(self, app: "App", back_to: Optional[Scene] = None) -> None:
        super().__init__(app)
        self.back_to = back_to
        s = app.settings

        def onoff(flag: bool) -> str:
            return "ON" if flag else "OFF"

        self.keys = ["music", "sfx", "screenshake", "difficulty", "fullscreen", "back"]
        self.menu = Menu([
            lambda: f"MUSIC        {onoff(s.music):>6}",
            lambda: f"SOUND FX     {onoff(s.sfx):>6}",
            lambda: f"SCREENSHAKE  {onoff(s.screenshake):>6}",
            lambda: f"DIFFICULTY   {s.difficulty.upper():>6}",
            lambda: f"FULLSCREEN   {onoff(s.fullscreen):>6}",
            "BACK",
        ], 120, spacing=20, width=220)

    @property
    def in_game(self) -> bool:
        return isinstance(self.back_to, PlayScene)

    def _leave(self) -> None:
        target = self.back_to if self.back_to is not None else TitleScene(self.app)
        self.app.change(target)

    def change(self, key: str, step: int = 1) -> None:
        s = self.app.settings
        if key == "difficulty":
            s.cycle_difficulty(step)
        elif key in ("music", "sfx", "screenshake", "fullscreen"):
            setattr(s, key, not getattr(s, key))
        else:
            return
        self.app.save_settings()
        self.app.apply_settings()
        if self.in_game:
            # Wackeln sofort übernehmen, Schwierigkeit erst in der nächsten Partie
            self.back_to.world.screenshake = s.screenshake  # type: ignore[union-attr]

    def update(self, inp: InputState) -> None:
        super().update(inp)
        if self.frame < 4:
            return
        if inp.back or inp.pause:
            self._leave()
            return
        action = self.menu.update(inp)
        if action is None:
            return
        kind, i = action
        key = self.keys[i]
        if key == "back":
            if kind == "select":
                self._leave()
            return
        self.change(key, -1 if kind == "left" else 1)

    def draw(self) -> None:  # pragma: no cover
        if self.in_game:
            pyxel.cls(C.BLACK)
            self.back_to.world.draw()  # type: ignore[union-attr]
            pyxel.dither(0.75)
            pyxel.rect(0, 0, C.WIDTH, C.HEIGHT, C.BLACK)
            pyxel.dither(1.0)
        else:
            self.draw_back()
        big_text_center(60, "SETTINGS", C.YELLOW, 4)
        self.menu.draw()
        hint = "LEFT/RIGHT OR ENTER TO CHANGE   ESC TO GO BACK"
        gfx.text_center(260, hint, C.GRAY)
        if self.in_game:
            gfx.text_center(274, "DIFFICULTY APPLIES TO THE NEXT RUN", C.LIGHT_BLUE)
        else:
            gfx.text_center(274, "EASY: MORE HP   HARD: LESS HP, TOUGHER ENEMIES", C.LIGHT_BLUE)


# ---------------------------------------------------------------------- Hilfe


HELP_LINES = (
    ("MOVE", "MOUSE  /  WASD, ARROWS  /  D-PAD"),
    ("FIRE", "LEFT CLICK  /  SPACE  /  PAD A (HOLD)"),
    ("ROCKET", "RIGHT CLICK  /  E, SHIFT  /  PAD B"),
    ("BOMB", "MIDDLE CLICK  /  Q  /  PAD X"),
    ("PAUSE", "P, ESC  /  PAD START"),
)

HELP_TIPS = (
    "YOUR BLASTER OVERHEATS: RELEASE FIRE TO COOL IT DOWN.",
    "CHAIN KILLS TO BUILD A COMBO. EVERY 10 KILLS RAISE THE MULTIPLIER.",
    "ROCKETS HOME IN AND SPLASH. BOMBS CLEAR ALL ENEMY SHOTS.",
    "COLLECT POWER UPS FROM DESTROYED ENEMIES.",
)


class HelpScene(_StarScene):
    def __init__(self, app: "App", back_to: Optional[Scene] = None) -> None:
        super().__init__(app)
        self.back_to = back_to

    def update(self, inp: InputState) -> None:
        super().update(inp)
        if self.frame > 6 and (inp.back or inp.confirm or inp.click or inp.pause):
            self.app.change(self.back_to or TitleScene(self.app))

    def draw(self) -> None:  # pragma: no cover
        self.draw_back()
        big_text_center(40, "HOW TO PLAY", C.YELLOW, 4)
        y = 100
        for key, text in HELP_LINES:
            pyxel.text(110, y, key, C.CYAN)
            pyxel.text(170, y, text, C.WHITE)
            y += 16
        y += 12
        for tip in HELP_TIPS:
            gfx.text_center(y, tip, C.GRAY)
            y += 14
        if (self.frame // 15) % 2 == 0:
            gfx.text_center(320, "PRESS ENTER OR CLICK TO GO BACK", C.LIGHT_BLUE)


# ---------------------------------------------------------------------- Highscores


def draw_table(table: hs.HighscoreTable, y: float, highlight: Optional[int], frame: int) -> None:  # pragma: no cover
    x0 = C.WIDTH / 2 - 120
    pyxel.text(x0, y, "RANK", C.GRAY)
    pyxel.text(x0 + 40, y, "NAME", C.GRAY)
    pyxel.text(x0 + 86, y, "SCORE", C.GRAY)
    pyxel.text(x0 + 140, y, "STAGE", C.GRAY)
    pyxel.text(x0 + 186, y, "DATE", C.GRAY)
    pyxel.line(x0, y + 8, x0 + 240, y + 8, C.DARK_BLUE)
    rank_cols = (C.YELLOW, C.WHITE, C.ORANGE)
    for i in range(hs.MAX_ENTRIES):
        ry = y + 14 + i * 13
        if i < len(table.entries):
            e = table.entries[i]
            col = rank_cols[i] if i < 3 else C.LIGHT_BLUE
            if i == highlight:
                pyxel.rect(x0 - 4, ry - 3, 248, 11, C.NAVY if (frame // 6) % 2 else C.PURPLE)
                col = C.WHITE
            pyxel.text(x0, ry, f"{i + 1:>2}.", col)
            pyxel.text(x0 + 40, ry, e.name, col)
            pyxel.text(x0 + 86, ry, f"{e.score:07d}", col)
            pyxel.text(x0 + 150, ry, str(e.stage), col)
            pyxel.text(x0 + 186, ry, e.date[:10], col)
        else:
            pyxel.text(x0, ry, f"{i + 1:>2}.", C.NAVY)
            pyxel.text(x0 + 40, ry, "---", C.NAVY)
            pyxel.text(x0 + 86, ry, "-------", C.NAVY)


class HighscoreScene(_StarScene):
    def __init__(self, app: "App", highlight: Optional[int] = None, back_to: Optional[Scene] = None) -> None:
        super().__init__(app)
        self.highlight = highlight
        self.back_to = back_to

    def update(self, inp: InputState) -> None:
        super().update(inp)
        if self.frame > 6 and (inp.back or inp.confirm or inp.click or inp.pause):
            self.app.change(self.back_to or TitleScene(self.app))

    def draw(self) -> None:  # pragma: no cover
        self.draw_back()
        big_text_center(30, "HIGH SCORES", C.YELLOW, 4)
        draw_table(self.app.highscores, 90, self.highlight, self.frame)
        if not self.app.highscores.entries:
            gfx.text_center(160, "NO SCORES YET. GO MAKE HISTORY!", C.WHITE)
        if (self.frame // 15) % 2 == 0:
            gfx.text_center(320, "PRESS ENTER OR CLICK TO GO BACK", C.LIGHT_BLUE)


# ---------------------------------------------------------------------- Spiel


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
                self.app.change(GameOverScene(self.app, self.world))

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
            self.app.change(SettingsScene(self.app, back_to=self))
        elif choice == "QUIT TO TITLE":
            self.app.change(TitleScene(self.app))

    def _update_demo(self, inp: InputState) -> None:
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
        audio.handle_events(w.events)
        for name, _ in w.events:
            if name == "boss_spawn":
                audio.play_music("boss")
            elif name == "boss_defeated":
                audio.play_music("stage")

    def draw(self) -> None:  # pragma: no cover
        pyxel.cls(C.BLACK)
        self.world.draw()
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


# ---------------------------------------------------------------------- Game Over


class GameOverScene(_StarScene):
    def __init__(self, app: "App", world: World) -> None:
        super().__init__(app)
        self.world = world
        self.stage = int(getattr(world.director, "stage", 1))
        self.rank = app.highscores.rank_for(world.score)
        self.entry: Optional[hs.NameEntry] = hs.NameEntry(getattr(app, "last_name", "AAA")) \
            if self.rank is not None else None
        self.highlight: Optional[int] = None
        self.phase = "entry" if self.entry is not None else "result"

    def enter(self) -> None:
        audio.play_music("gameover")

    @property
    def stats(self) -> List[Tuple[str, str]]:
        w = self.world
        return [
            ("SCORE", f"{w.score:07d}"),
            ("KILLS", str(w.kills)),
            ("MAX COMBO", str(w.max_combo)),
            ("STAGE", str(self.stage)),
            ("TIME", format_time(w.frame)),
        ]

    def update(self, inp: InputState) -> None:
        super().update(inp)
        if self.frame <= 30:
            return
        if self.phase == "entry":
            assert self.entry is not None
            self.entry.update(inp)
            if self.entry.done:
                name = self.entry.name
                self.app.last_name = name
                self.highlight = self.app.highscores.insert(hs.Entry(name, self.world.score, self.stage))
                self.app.save_highscores()
                self.phase = "result"
                self.frame = 20  # kurze Sperre, damit der Bestätigungsklick nicht gleich weiterspringt
            return
        if inp.back:
            self.app.change(TitleScene(self.app))
        elif inp.confirm:
            self.app.change(PlayScene(self.app))

    def draw(self) -> None:  # pragma: no cover
        self.draw_back()
        big_text_center(24, "GAME OVER", C.RED, 5, shadow=C.PURPLE)
        stats = self.stats
        if self.phase == "entry":
            y = 80
            for label, value in stats:
                pyxel.text(C.WIDTH / 2 - 70, y, label, C.GRAY)
                pyxel.text(C.WIDTH / 2 + 70 - len(value) * 4, y, value, C.WHITE)
                y += 12
            col = (C.YELLOW, C.ORANGE, C.WHITE)[(self.frame // 4) % 3]
            assert self.rank is not None and self.entry is not None
            big_text_center(160, f"NEW HIGH SCORE  RANK {self.rank + 1}", col, 2)
            gfx.text_center(184, "ENTER YOUR NAME", C.LIGHT_BLUE)
            scale = 6
            left = C.WIDTH / 2 - (hs.NAME_LEN * 32) / 2
            for i, ch in enumerate(self.entry.chars):
                x = left + i * 32
                active = i == self.entry.cursor
                big_text(x + 4, 200, ch if ch != " " else "_", C.WHITE if active else C.GRAY, scale)
                if active and (self.frame // 8) % 2:
                    pyxel.rect(x + 2, 240, 24, 3, C.YELLOW)
                    pyxel.tri(x + 14, 194, x + 10, 198, x + 18, 198, C.YELLOW)
                    pyxel.tri(x + 14, 252, x + 10, 248, x + 18, 248, C.YELLOW)
            gfx.text_center(270, "UP/DOWN: LETTER   LEFT/RIGHT: MOVE   OR JUST TYPE", C.GRAY)
            gfx.text_center(282, "ENTER / CLICK / PAD A TO CONFIRM", C.GRAY)
            return
        # Ergebnis mit Highscore-Liste
        line = "   ".join(f"{label} {value}" for label, value in stats)
        gfx.text_center(66, line, C.WHITE)
        draw_table(self.app.highscores, 90, self.highlight, self.frame)
        if self.frame > 30 and (self.frame // 15) % 2 == 0:
            gfx.text_center(330, "ENTER: RETRY   ESC: TITLE", C.WHITE)

