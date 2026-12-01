"""Hangar des Roguelike-Modus: Schiff, Bedrohung und Seed wählen, Run oder Tagesrun starten.

Dazu die Freischaltungs-Szene, in der Sternenstaub gegen Schiffe und Modul-Pakete getauscht wird.
update() ruft Pyxel nie auf. Gestartet wird über app.start_run(state); fehlt der Haken noch
(vor Task 10), zeigt der Hangar nur einen Hinweis.
"""
from __future__ import annotations

import datetime
import random
from typing import TYPE_CHECKING, Callable, List, Optional, Tuple

import pyxel

from .. import config as C
from .. import gfx
from ..input import InputState
from ..run import meta as M
from ..run import threat as T
from ..run.daily import DAILY_THREAT, daily_ship, new_daily_run
from ..run.ships import SHIPS, UNLOCK_RULE_TEXT, ShipDef, draw_ship_preview, get_ship, new_run
from ..run.state import RunState
from .base import Menu, Scene, _StarScene, big_text_center

if TYPE_CHECKING:  # pragma: no cover
    from ..app import App

SEED_DIGITS = 9
SEED_LIMIT = 10 ** SEED_DIGITS      # Zufallsseeds liegen ab 1 und unter SEED_LIMIT
MESSAGE_FRAMES = 3 * C.FPS
WEAPON_NAMES = {"blaster": "BLASTER", "spread": "SPREAD", "laser": "LASER", "swarm": "SWARM"}

# Bildaufbau: links Vorschau und Werte, rechts das Menü
PREVIEW_X = 120
MENU_X = 340


class HangarScene(_StarScene):
    ROWS = ("ship", "threat", "seed", "start", "daily", "unlocks", "back")

    def __init__(self, app: "App", meta: Optional[M.MetaProgress] = None, back_to: Optional[Scene] = None,
                 seed_rng: Optional[random.Random] = None,
                 today: Optional[Callable[[], datetime.date]] = None) -> None:
        super().__init__(app)
        self.meta = meta if meta is not None else M.load_meta()
        self.back_to = back_to
        self.seed_rng = seed_rng if seed_rng is not None else random.SystemRandom()
        self.today = today if today is not None else datetime.date.today
        self.ship_index = 0
        self.threat = 0
        self.seed_text = ""
        self.message = ""
        self.message_timer = 0
        self.menu = Menu([
            lambda: f"SHIP    < {self.ship.name:^9} >",
            lambda: f"THREAT  < {self.threat} / {self.max_threat} >",
            lambda: f"SEED    {self.seed_text or 'RANDOM':<{SEED_DIGITS}}",
            "START",
            "DAILY RUN",
            "UNLOCKS",
            "BACK",
        ], 150, spacing=18, width=190, x=MENU_X)

    # ------------------------------------------------------------------ Zustand

    @property
    def ship(self) -> ShipDef:
        return SHIPS[self.ship_index]

    @property
    def locked(self) -> bool:
        return self.ship.id not in self.meta.ships

    @property
    def max_threat(self) -> int:
        return M.max_threat_for(self.meta, self.ship.id)

    def say(self, text: str) -> None:
        self.message = text
        self.message_timer = MESSAGE_FRAMES

    def lock_text(self, ship: ShipDef) -> str:
        if ship.unlock_rule is not None:
            return "LOCKED: " + UNLOCK_RULE_TEXT.get(ship.unlock_rule, ship.unlock_rule.upper())
        return f"LOCKED: {ship.unlock_cost} STARDUST"

    def change_ship(self, step: int) -> None:
        self.ship_index = (self.ship_index + step) % len(SHIPS)
        self.threat = min(self.threat, self.max_threat)

    def change_threat(self, step: int) -> None:
        self.threat = max(0, min(self.max_threat, self.threat + step))

    def seed(self) -> int:
        if self.seed_text:
            return int(self.seed_text)
        return self.seed_rng.randrange(1, SEED_LIMIT)

    # ------------------------------------------------------------------ Aktionen

    def _launch(self, state: RunState) -> None:
        start_run = getattr(self.app, "start_run", None)
        if start_run is None:
            self.say("RUN MODE NOT AVAILABLE YET")
            return
        from .confirm import start_or_confirm

        start_or_confirm(self.app, self, lambda: start_run(state))

    def start(self) -> None:
        if self.locked:
            self.say(self.lock_text(self.ship))
            return
        self._launch(new_run(self.seed(), self.ship.id, self.threat))

    def start_daily(self) -> None:
        # Tagesrun auch mit gesperrtem Schiff, damit alle denselben Run spielen
        self._launch(new_daily_run(self.today()))

    def leave(self) -> None:
        from .title import TitleScene

        self.app.change(self.back_to if self.back_to is not None else TitleScene(self.app))

    # ------------------------------------------------------------------ Ablauf

    def update(self, inp: InputState) -> None:
        super().update(inp)
        if self.message_timer:
            self.message_timer -= 1
            if not self.message_timer:
                self.message = ""
        if self.frame < 4:
            return
        row = self.ROWS[self.menu.index]
        # Seed-Zeile: nur Ziffern zählen (Buchstaben wie WASD bleiben Navigation),
        # Backspace löscht; ESC (meldet auch pause) und Backspace bei leerem Seed verlassen den Hangar
        digits = "".join(ch for ch in inp.text if ch.isdigit())
        if row == "seed" and (digits or (inp.back and not inp.pause and self.seed_text)):
            if inp.back:
                self.seed_text = self.seed_text[:-1]
            self.seed_text = (self.seed_text + digits)[:SEED_DIGITS].lstrip("0")
            return
        if inp.back or inp.pause:
            self.leave()
            return
        action = self.menu.update(inp)
        if action is None:
            return
        kind, i = action
        row = self.ROWS[i]
        step = -1 if kind == "left" else 1
        if row == "ship":
            self.change_ship(step)
        elif row == "threat":
            self.change_threat(step)
        elif kind != "select":
            return
        elif row == "seed":
            self.seed_text = ""
        elif row == "start":
            self.start()
        elif row == "daily":
            self.start_daily()
        elif row == "unlocks":
            self.app.change(UnlockScene(self.app, self.meta, back_to=self))
        elif row == "back":
            self.leave()

    # ------------------------------------------------------------------ Grafik

    def draw(self) -> None:  # pragma: no cover
        self.draw_back()
        big_text_center(24, "HANGAR", C.YELLOW, 4)
        gfx.text_center(60, f"STARDUST {self.meta.stardust}", C.LIGHT_BLUE)
        ship = self.ship
        locked = self.locked
        # Vorschau in einem Rahmen
        pyxel.rectb(PREVIEW_X - 70, 80, 140, 80, C.DARK_BLUE)
        draw_ship_preview(ship, PREVIEW_X, 118, self.frame, color=C.GRAY if locked else None)
        gfx.text_center(166, ship.name, C.GRAY if locked else ship.color, x=PREVIEW_X)
        lines: List[Tuple[str, int]] = [
            (f"HP {ship.hp + T.start_hp_delta(self.threat)}", C.WHITE),
            (f"WEAPON {WEAPON_NAMES.get(ship.weapon_kind, ship.weapon_kind.upper())}", C.WHITE),
            (f"SPEED {ship.speed:.2f}", C.WHITE),
            ("MODULES " + (", ".join(m.upper().replace("_", " ") for m in ship.start_modules) or "NONE"),
             C.WHITE),
        ]
        best = self.meta.best.get(ship.id)
        if best:
            lines.append((f"BEST SECTOR {best.get('sector', 0)}  KILLS {best.get('kills', 0)}", C.LIGHT_BLUE))
        if locked:
            lines.append((self.lock_text(ship), C.RED))
        for n, (text, col) in enumerate(lines):
            gfx.text_center(180 + n * 10, text, C.GRAY if locked and col == C.WHITE else col, x=PREVIEW_X)
        # Bedrohung: aktive Modifikatoren
        gfx.text_center(250, f"THREAT {self.threat}", C.ORANGE if self.threat else C.GRAY, x=PREVIEW_X)
        for n, text in enumerate(T.describe(self.threat)):
            gfx.text_center(262 + n * 8, text, C.PEACH if self.threat else C.GRAY, x=PREVIEW_X)
        self.menu.draw()
        if self.ROWS[self.menu.index] == "seed" and (self.frame // 15) % 2:
            gfx.text_center(150 + 2 * 18 + 14, "TYPE DIGITS, ENTER = RANDOM", C.GRAY, x=MENU_X)
        day = self.today()
        gfx.text_center(290, f"DAILY: {daily_ship(day).upper()}  THREAT {DAILY_THREAT}", C.GRAY, x=MENU_X)
        if self.message:
            gfx.text_center(328, self.message, C.YELLOW if (self.frame // 6) % 2 else C.ORANGE)
        gfx.text_center(342, "UP/DOWN SELECT   LEFT/RIGHT CHANGE   ESC BACK", C.GRAY)


class UnlockScene(_StarScene):
    """Sternenstaub ausgeben: Schiffe und Modul-Pakete. Kauf wird sofort gespeichert."""

    def __init__(self, app: "App", meta: M.MetaProgress, back_to: Optional[Scene] = None) -> None:
        super().__init__(app)
        self.meta = meta
        self.back_to = back_to
        self.message = ""
        self.message_timer = 0
        self.entries: List[Tuple[str, str]] = [("ship", s.id) for s in SHIPS if s.id != "starblade"]
        self.entries += [("pack", p) for p in M.MODULE_PACKS]
        self.entries.append(("back", ""))
        self.menu = Menu([self._label_for(e) for e in self.entries], 110, spacing=18, width=300)

    def _label_for(self, entry: Tuple[str, str]) -> Callable[[], str]:
        return lambda: self.label(entry)

    def owned(self, entry: Tuple[str, str]) -> bool:
        kind, item_id = entry
        return item_id in (self.meta.ships if kind == "ship" else self.meta.packs)

    def label(self, entry: Tuple[str, str]) -> str:
        kind, item_id = entry
        if kind == "back":
            return "BACK"
        if kind == "ship":
            ship = get_ship(item_id)
            name = "SHIP " + ship.name
            price = UNLOCK_RULE_TEXT.get(ship.unlock_rule or "", "") if ship.unlock_rule else str(ship.unlock_cost)
        else:
            name = M.PACK_NAMES[item_id]
            price = str(M.PACK_COSTS[item_id])
        return f"{name:<16} {'OWNED' if self.owned(entry) else price:>14}"

    def say(self, text: str) -> None:
        self.message = text
        self.message_timer = MESSAGE_FRAMES

    def leave(self) -> None:
        from .title import TitleScene

        self.app.change(self.back_to if self.back_to is not None else TitleScene(self.app))

    def buy(self, entry: Tuple[str, str]) -> None:
        kind, item_id = entry
        if self.owned(entry):
            self.say("ALREADY UNLOCKED")
        elif M.unlock(self.meta, kind, item_id):
            M.save_meta(self.meta)
            self.say("UNLOCKED!")
        elif kind == "ship" and get_ship(item_id).unlock_rule is not None:
            self.say("UNLOCKED BY PLAYING")
        else:
            self.say("NOT ENOUGH STARDUST")

    def update(self, inp: InputState) -> None:
        super().update(inp)
        if self.message_timer:
            self.message_timer -= 1
            if not self.message_timer:
                self.message = ""
        if self.frame < 4:
            return
        if inp.back or inp.pause:
            self.leave()
            return
        action = self.menu.update(inp)
        if action is None or action[0] != "select":
            return
        entry = self.entries[action[1]]
        if entry[0] == "back":
            self.leave()
        else:
            self.buy(entry)

    def draw(self) -> None:  # pragma: no cover
        self.draw_back()
        big_text_center(30, "UNLOCKS", C.YELLOW, 4)
        gfx.text_center(74, f"STARDUST {self.meta.stardust}", C.LIGHT_BLUE)
        self.menu.draw()
        entry = self.entries[self.menu.index]
        if entry[0] == "pack":
            names = ", ".join(m.upper().replace("_", " ") for m in M.MODULE_PACKS[entry[1]])
            gfx.text_center(250, "ADDS MODULES: " + names, C.PEACH)
        gfx.text_center(266, f"MODULES IN POOL {len(M.unlocked_modules(self.meta))} / {len(M.ALL_MODULE_IDS)}",
                        C.GRAY)
        if self.message:
            gfx.text_center(300, self.message, C.YELLOW if (self.frame // 6) % 2 else C.ORANGE)
        gfx.text_center(342, "ENTER BUY   ESC BACK", C.GRAY)
