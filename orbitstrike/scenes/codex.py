"""Kodex: entdeckte Module, Gegner, Bosse und Schiffe aus MetaProgress.

Reiter MODULES, ENEMIES, BOSSES, SHIPS; Unentdecktes erscheint als "???", je Reiter ein
Fortschritt wie "23/43". Gezählt werden nur bekannte IDs: Module aus run.modules.ALL_MODULE_IDS,
Gegner aus encounters.ENEMY_COST, Bosse aus bosses.BOSS_IDS, Schiffe aus ships.SHIPS.
Entdeckt heißt: in meta.seen_modules, seen_enemies, seen_bosses bzw. als Schiff gekauft.
Die Logik (entries, progress) ruft Pyxel nie auf, nur draw() zeichnet.
"""
from __future__ import annotations

from dataclasses import dataclass
from typing import TYPE_CHECKING, List, Optional, Tuple

import pyxel

from .. import config as C
from .. import gfx
from ..bosses import BOSS_IDS
from ..input import InputState
from ..run.encounters import BIOMES, ENEMY_COST
from ..run.items import get_item
from ..run.meta import MetaProgress, load_meta
from ..run.modules import ALL_MODULE_IDS
from ..run.ships import SHIPS
from .base import Scene, _StarScene, big_text_center

if TYPE_CHECKING:  # pragma: no cover
    from ..app import App

TABS = ("MODULES", "ENEMIES", "BOSSES", "SHIPS")
HIDDEN = "???"

# Kurzbeschreibung je Gegnertyp (IDs wie in encounters.ENEMY_COST)
ENEMY_INFO = {
    "drifter": "SLOW SWARMER, DRIFTS DOWN IN WAVES",
    "fighter": "AGILE DOGFIGHTER, AIMED SHOTS",
    "diver": "DIVES STRAIGHT AT YOUR SHIP",
    "asteroid": "TUMBLING ROCK, BREAKS APART",
    "gunship": "HEAVY HULL, BULLET FANS",
    "minelayer": "DROPS MINES THAT BURST INTO RINGS",
    "shieldbearer": "SHIELDS ITSELF FROM THE FRONT",
}

RARITY_COLORS = {"common": C.WHITE, "rare": C.CYAN, "epic": C.PINK, "legendary": C.YELLOW}

ROWS = 22                 # Einträge je Spalte
LIST_Y = 92
ROW_H = 10


@dataclass(frozen=True)
class CodexEntry:
    id: str
    name: str
    detail: str
    seen: bool
    color: int = C.WHITE


def _boss_sector(boss_id: str) -> str:
    for n, biome in sorted(BIOMES.items()):
        if boss_id in biome["bosses"]:
            return f"SECTOR {n}  {biome['name']}"
    return "ARCADE ONLY"


def _entry(item_id: str, seen: bool, name: str, detail: str, color: int = C.WHITE) -> CodexEntry:
    if not seen:
        return CodexEntry(item_id, HIDDEN, HIDDEN, False, C.GRAY)
    return CodexEntry(item_id, name.upper(), detail.upper(), True, color)


def entries(meta: MetaProgress, tab: str) -> List[CodexEntry]:
    """Alle Einträge eines Reiters in fester Reihenfolge."""
    if tab == "MODULES":
        seen = set(meta.seen_modules)
        out = []
        for item_id in ALL_MODULE_IDS:
            item = get_item(item_id)
            tags = "/".join(item.tags)
            detail = f"{item.rarity}  {tags}  {item.desc}" if tags else f"{item.rarity}  {item.desc}"
            out.append(_entry(item_id, item_id in seen, item.name, detail,
                              RARITY_COLORS.get(item.rarity, C.WHITE)))
        return out
    if tab == "ENEMIES":
        seen = set(meta.seen_enemies)
        return [_entry(e, e in seen, e, ENEMY_INFO.get(e, ""), C.LIGHT_BLUE) for e in ENEMY_COST]
    if tab == "BOSSES":
        seen = set(meta.seen_bosses)
        return [_entry(b, b in seen, str(cls.title), _boss_sector(b), C.RED) for b, cls in BOSS_IDS.items()]
    if tab == "SHIPS":
        owned = set(meta.ships) | {"starblade"}
        return [_entry(s.id, s.id in owned, s.name, f"HP {s.hp}  WEAPON {s.weapon_kind}", s.color) for s in SHIPS]
    raise KeyError(tab)


def progress(meta: MetaProgress, tab: str) -> Tuple[int, int]:
    items = entries(meta, tab)
    return sum(1 for e in items if e.seen), len(items)


def progress_text(meta: MetaProgress, tab: str) -> str:
    n, total = progress(meta, tab)
    return f"{n}/{total}"


class CodexScene(_StarScene):
    def __init__(self, app: "App", back_to: Optional[Scene] = None) -> None:
        super().__init__(app)
        self.back_to = back_to
        meta = getattr(app, "meta", None)
        self.meta: MetaProgress = meta if isinstance(meta, MetaProgress) else load_meta()
        self.tab_index = 0
        self.index = 0
        self._cache = {t: entries(self.meta, t) for t in TABS}

    @property
    def tab(self) -> str:
        return TABS[self.tab_index]

    @property
    def items(self) -> List[CodexEntry]:
        return self._cache[self.tab]

    def tab_rect(self, i: int) -> Tuple[float, float, float, float]:
        w = 100
        left = C.WIDTH / 2 - len(TABS) * w / 2
        return (left + i * w + 4, 56, w - 8, 18)

    def _switch(self, i: int) -> None:
        self.tab_index = i % len(TABS)
        self.index = 0

    def _leave(self) -> None:
        from .title import TitleScene

        self.app.change(self.back_to if self.back_to is not None else TitleScene(self.app))

    def update(self, inp: InputState) -> None:
        super().update(inp)
        if self.frame < 4:
            return
        if inp.back or inp.pause:
            self._leave()
            return
        if inp.click and inp.mouse_x is not None and inp.mouse_y is not None:
            for i in range(len(TABS)):
                x, y, w, h = self.tab_rect(i)
                if x <= inp.mouse_x < x + w and y <= inp.mouse_y < y + h:
                    self._switch(i)
                    return
        if inp.left:
            self._switch(self.tab_index - 1)
        elif inp.right:
            self._switch(self.tab_index + 1)
        n = len(self.items)
        if inp.up:
            self.index = (self.index - 1) % n
        if inp.down:
            self.index = (self.index + 1) % n

    def draw(self) -> None:  # pragma: no cover (Grafik)
        self.draw_back()
        big_text_center(18, "CODEX", C.YELLOW, 4)
        for i, name in enumerate(TABS):
            x, y, w, h = self.tab_rect(i)
            active = i == self.tab_index
            if active:
                pyxel.rect(x, y, w, h, C.DARK_BLUE)
            pyxel.rectb(x, y, w, h, C.WHITE if active else C.NAVY)
            label = f"{name} {progress_text(self.meta, name)}"
            pyxel.text(x + w / 2 - len(label) * 2, y + 6, label, C.YELLOW if active else C.GRAY)
        items = self.items
        cols = 2 if len(items) > ROWS else 1
        col_w = 210 if cols == 2 else 260
        left = C.WIDTH / 2 - cols * col_w / 2
        for i, e in enumerate(items):
            col, row = divmod(i, ROWS)
            x = left + col * col_w + 12
            y = LIST_Y + row * ROW_H
            if i == self.index:
                pyxel.dither(0.5)
                pyxel.rect(x - 6, y - 2, col_w - 12, ROW_H - 1, C.DARK_BLUE)
                pyxel.dither(1.0)
                pyxel.rectb(x - 6, y - 2, col_w - 12, ROW_H - 1, C.LIGHT_BLUE)
            pyxel.rect(x - 3, y + 1, 3, 3, e.color if e.seen else C.NAVY)
            pyxel.text(x + 4, y, e.name, e.color if e.seen else C.GRAY)
        # Details des gewählten Eintrags
        sel = items[self.index] if items else None
        py = LIST_Y + ROWS * ROW_H + 6
        pyxel.dither(0.6)
        pyxel.rect(16, py - 4, C.WIDTH - 32, 30, C.BLACK)
        pyxel.dither(1.0)
        pyxel.rectb(16, py - 4, C.WIDTH - 32, 30, C.DARK_BLUE)
        if sel is not None:
            pyxel.text(24, py, sel.name, sel.color if sel.seen else C.GRAY)
            text = sel.detail
            line1, line2 = text[:108], text[108:216]
            pyxel.text(24, py + 9, line1, C.WHITE if sel.seen else C.GRAY)
            if line2:
                pyxel.text(24, py + 16, line2, C.WHITE)
        gfx.text_center(C.HEIGHT - 10, "LEFT/RIGHT TAB   UP/DOWN SELECT   ESC BACK", C.GRAY)
