"""Run-Zusatz zum Gefechts-HUD: Schrott, Modul-Icons, aktive Synergien, Aufblitzen bei Auslösung.

draw_run_hud(world, state) zeichnet zusätzlich zu hud.draw_hud und belegt nur freie Flächen:
Schrott oben rechts unter der Wellenanzeige, Module und Synergien unten in der Mitte zwischen
den beiden Panels des Standard-HUD. Die Logik (Layout, Aufblitzen) ist ohne Pyxel testbar.
Aufblitzen: jedes Ereignis "module_trigger" (id) lässt das Icon FLASH_FRAMES Frames leuchten.
"""
from __future__ import annotations

from typing import Any, Dict, List, Optional, Sequence, Tuple

import pyxel

from . import config as C
from . import gfx
from . import icons

MAX_ICONS = 16
ICON_STEP = 13
FLASH_FRAMES = 12
ROW_Y = C.HEIGHT - 17               # Modulzeile, auf Höhe der unteren HUD-Panels
SYNERGY_Y = C.HEIGHT - 28
SCRAP_Y = 30
# Freie Mitte zwischen linkem Panel (bis x=154) und rechtem Panel (ab x=376) des Standard-HUD
CENTER_X = (156 + C.WIDTH - 106) / 2


def module_layout(module_ids: Sequence[str]) -> Tuple[List[str], int]:
    """(sichtbare IDs, Anzahl versteckter) bei höchstens MAX_ICONS Icons."""
    ids = list(module_ids)
    return ids[:MAX_ICONS], max(0, len(ids) - MAX_ICONS)


def active_synergies(world: Any) -> List[str]:
    return list(world.flags.get("synergies", ()) or ())


class TriggerFlash:
    """Merkt sich je Modul die verbleibenden Leucht-Frames. Jeder World-Frame zählt einmal."""

    def __init__(self) -> None:
        self.left: Dict[str, int] = {}
        self._world: Optional[int] = None
        self._frame: Optional[int] = None

    def update(self, world: Any) -> None:
        if id(world) != self._world:
            self._world = id(world)
            self._frame = None
            self.left = {}
        frame = getattr(world, "frame", 0)
        if frame == self._frame:
            return
        self._frame = frame
        self.left = {k: v - 1 for k, v in self.left.items() if v > 1}
        for name, data in getattr(world, "events", ()):
            if name == "module_trigger" and data.get("id"):
                self.left[str(data["id"])] = FLASH_FRAMES

    def level(self, module_id: str) -> int:
        return self.left.get(module_id, 0)


_FLASH = TriggerFlash()


def draw_run_hud(world: Any, state: Any) -> None:  # pragma: no cover (Grafik)
    _FLASH.update(world)
    # Schrott: Bestand plus in diesem Gefecht gesammelt
    scrap = int(getattr(state, "scrap", 0)) + int(getattr(world, "scrap", 0))
    text = f"SCRAP {scrap}"
    gfx.text_shadow(C.WIDTH - 8 - len(text) * 4, SCRAP_Y, text, C.YELLOW)

    visible, extra = module_layout(getattr(state, "modules", ()))
    n = len(visible)
    x0 = CENTER_X - (n * ICON_STEP - 1) / 2
    from .run.items import get_item
    for i, mid in enumerate(visible):
        x = x0 + i * ICON_STEP
        try:
            item = get_item(mid)
        except KeyError:
            continue
        icons.draw_item_icon(x, ROW_Y, item, world.frame)
        glow = _FLASH.level(mid)
        if glow:
            col = C.WHITE if (glow // 2) % 2 else C.YELLOW
            pyxel.rectb(x - 1, ROW_Y - 1, 14, 14, col)
            if glow > FLASH_FRAMES - 4:
                pyxel.rectb(x - 2, ROW_Y - 2, 16, 16, col)

    # Synergien und Überlauf in der Zeile darüber
    syn = active_synergies(world)
    parts = [(t.upper(), icons.TAG_COLORS.get(t, C.WHITE)) for t in syn]
    if extra:
        parts.append((f"+{extra}", C.WHITE))
    total = sum(len(p) * 4 for p, _ in parts) + 6 * max(0, len(parts) - 1)
    x = CENTER_X - total / 2
    for label, col in parts:
        gfx.text_shadow(x, SYNERGY_Y, label, col)
        x += len(label) * 4 + 6
