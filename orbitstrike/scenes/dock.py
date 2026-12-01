"""Dock-Knoten: genau ein Dienst aus Reparieren, Waffenstufe +1 oder Modul ausbauen.

Verfügbar ist, was dock.dock_options(state) liefert; die übrigen der drei Karten sind grau.
Reparieren nutzt threat.dock_repair_ratio(state.threat). Beim Ausbau folgt eine Modulauswahl
(BACK oder Zurück-Taste kehrt zurück). Begriffe: Dock-Wahl "upgrade_weapon" entspricht dem
Angebot "weapon_level" in Draft und Shop. Danach genau einmal controller.dock_done().
"""
from __future__ import annotations

from typing import TYPE_CHECKING, Any, List, Optional, Tuple

import pyxel

from .. import config as C
from .. import gfx
from .. import icons
from ..input import InputState
from ..run import dock as D
from ..run import threat as T
from ..run.items import get_item
from ..run.rewards import weapon_max_level
from ..run.state import effective_max_hp
from .base import big_text_center
from .draft import Rect, RewardScene, num, wrap_text

if TYPE_CHECKING:  # pragma: no cover
    from ..app import App

OPTION_W, OPTION_H, OPTION_GAP, OPTION_Y = 140, 150, 12, 70
MOD_COLS, MOD_W, MOD_H, MOD_GAP, MOD_Y = 4, 110, 22, 4, 66
BACK_W = 100

TITLES = {"repair": "REPAIR", "upgrade_weapon": "UPGRADE WEAPON", "remove_module": "REMOVE MODULE"}


class DockScene(RewardScene):
    def __init__(self, app: "App", controller: Any) -> None:
        super().__init__(app, controller)
        self.removing = False

    # ------------------------------------------------------------------ Abfragen

    def options(self) -> List[str]:
        return D.dock_options(self.state)

    def repair_ratio(self) -> float:
        return T.dock_repair_ratio(self.state.threat)

    def repair_amount(self) -> float:
        s = self.state
        return max(0.0, min(effective_max_hp(s), s.hp + s.max_hp * self.repair_ratio()) - s.hp)

    def describe(self, choice: str) -> Tuple[List[str], str]:
        """(Beschreibungszeilen, Grund falls nicht verfügbar)."""
        s = self.state
        if choice == "repair":
            pct = int(round(self.repair_ratio() * 100))
            reason = "" if s.hp < effective_max_hp(s) else "HULL IS INTACT"
            return [f"RESTORE {pct}% OF MAX HP", f"+{num(self.repair_amount())} HP NOW"], reason
        if choice == "upgrade_weapon":
            top = weapon_max_level(s.weapon_kind)
            name = s.weapon_kind.upper()
            if s.weapon_level >= top:
                return [f"{name} LV {s.weapon_level}"], "MAX LEVEL"
            return [f"{name} LV {s.weapon_level} TO {s.weapon_level + 1}", f"MAX LV {top}"], ""
        n = len(s.modules)
        if not n:
            return ["NO MODULES FITTED"], "NOTHING TO REMOVE"
        return ["TAKE OUT ONE MODULE", f"{n} FITTED"], ""

    def option_rect(self, choice: str) -> Rect:
        i = D.DOCK_CHOICES.index(choice)
        total = 3 * OPTION_W + 2 * OPTION_GAP
        x0 = (C.WIDTH - total) / 2
        return (x0 + i * (OPTION_W + OPTION_GAP), OPTION_Y, OPTION_W, OPTION_H)

    def module_rect(self, i: int) -> Rect:
        row, col = divmod(i, MOD_COLS)
        total = MOD_COLS * MOD_W + (MOD_COLS - 1) * MOD_GAP
        x0 = (C.WIDTH - total) / 2
        return (x0 + col * (MOD_W + MOD_GAP), MOD_Y + row * (MOD_H + MOD_GAP), MOD_W, MOD_H)

    def back_rect(self) -> Rect:
        rows = (len(self.state.modules) + MOD_COLS - 1) // MOD_COLS
        y = max(MOD_Y + rows * (MOD_H + MOD_GAP) + 10, 280)
        return ((C.WIDTH - BACK_W) / 2, min(y, 316), BACK_W, 18)

    def layout(self) -> None:
        if self.removing:
            items: List[Tuple[Any, Rect]] = [(("mod", i), self.module_rect(i))
                                              for i in range(len(self.state.modules))]
            items.append(("back", self.back_rect()))
        else:
            items = [(c, self.option_rect(c)) for c in D.DOCK_CHOICES]
        self.hot.set(items)

    # ------------------------------------------------------------------ Eingabe

    def handle(self, key: Any, inp: InputState) -> None:
        if self.removing and inp.back:
            self._leave_remove()
            return
        if key is None:
            return
        if key == "back":
            self._leave_remove()
            return
        if isinstance(key, tuple):
            module_id = self.state.modules[key[1]]
            D.apply_dock(self.state, "remove_module", module_id=module_id)
            self.finish("dock_done")
            return
        if key not in self.options():
            self.say(self.describe(key)[1] or "NOT AVAILABLE")
            return
        if key == "remove_module":
            self.removing = True
            self.layout()
            self.hot.index = 0
            return
        D.apply_dock(self.state, key, repair_ratio=self.repair_ratio())
        self.finish("dock_done")

    def _leave_remove(self) -> None:
        self.removing = False
        self.layout()
        self.hot.focus("remove_module")

    # ------------------------------------------------------------------ Zeichnen

    def draw(self) -> None:  # pragma: no cover (Grafik)
        self.draw_back()
        self.draw_status("DOCK")
        if self.removing:
            big_text_center(26, "REMOVE WHICH MODULE?", C.ORANGE)
            for i, mid in enumerate(self.state.modules):
                self._draw_module(i, mid)
            self.draw_button("back", "BACK", color=C.WHITE)
            self.draw_message(330)
            self.draw_hint("ARROWS OR MOUSE TO PICK   ENTER OR CLICK TO REMOVE   ESC BACK")
            return
        big_text_center(26, "REPAIR DOCK", C.LIME)
        gfx.text_center(50, "CHOOSE ONE SERVICE", C.GRAY)
        available = self.options()
        for choice in D.DOCK_CHOICES:
            self._draw_option(choice, choice in available)
        self.draw_message(240)
        self.draw_hint("LEFT/RIGHT OR MOUSE TO PICK   ENTER OR CLICK TO CHOOSE")

    def _draw_option(self, choice: str, ok: bool) -> None:  # pragma: no cover (Grafik)
        x, y, w, h = self.option_rect(choice)
        sel = self.hot.current() == choice and not self.done
        if sel:
            y -= 4
        pyxel.rect(x, y, w, h, C.NAVY if sel else C.BLACK)
        pyxel.rectb(x, y, w, h, (C.YELLOW if ok else C.GRAY) if sel else C.DARK_BLUE)
        cx = x + w / 2
        col = C.LIME if ok else C.GRAY
        _SYMBOLS[choice](cx, y + 30, col)
        gfx.text_center(y + 56, TITLES[choice], C.WHITE if ok else C.GRAY, x=cx)
        lines, reason = self.describe(choice)
        ty = y + 72
        for line in lines:
            for part in wrap_text(line, (w - 10) // 4):
                gfx.text_center(ty, part, C.LIGHT_BLUE if ok else C.GRAY, x=cx)
                ty += 9
        if reason:
            gfx.text_center(y + h - 16, reason, C.RED if not ok else C.ORANGE, x=cx)

    def _draw_module(self, i: int, mid: str) -> None:  # pragma: no cover (Grafik)
        x, y, w, h = self.module_rect(i)
        sel = self.hot.current() == ("mod", i) and not self.done
        pyxel.rect(x, y, w, h, C.NAVY if sel else C.BLACK)
        pyxel.rectb(x, y, w, h, C.YELLOW if sel else C.DARK_BLUE)
        item = _item(mid)
        if item is not None:
            icons.draw_item_icon(x + 5, y + 5, item, self.frame)
            name = item.name
        else:
            name = mid.upper()
        pyxel.text(x + 21, y + 9, name[:21], C.YELLOW if sel else C.WHITE)


def _item(mid: str) -> Optional[Any]:
    try:
        return get_item(mid)
    except KeyError:
        return None


def _sym_repair(cx: float, cy: float, col: int) -> None:  # pragma: no cover
    pyxel.rect(cx - 9, cy - 9, 19, 19, col)
    pyxel.rect(cx - 2, cy - 6, 5, 13, C.BLACK)
    pyxel.rect(cx - 6, cy - 2, 13, 5, C.BLACK)


def _sym_upgrade(cx: float, cy: float, col: int) -> None:  # pragma: no cover
    pyxel.tri(cx, cy - 11, cx - 10, cy, cx + 10, cy, col)
    pyxel.rect(cx - 4, cy, 9, 10, col)


def _sym_remove(cx: float, cy: float, col: int) -> None:  # pragma: no cover
    pyxel.rectb(cx - 9, cy - 9, 19, 19, col)
    pyxel.line(cx - 6, cy - 6, cx + 6, cy + 6, C.RED if col != C.GRAY else col)
    pyxel.line(cx - 6, cy + 6, cx + 6, cy - 6, C.RED if col != C.GRAY else col)


_SYMBOLS = {"repair": _sym_repair, "upgrade_weapon": _sym_upgrade, "remove_module": _sym_remove}
