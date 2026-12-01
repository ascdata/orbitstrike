"""Draft nach Gefechten: 3 bis 4 Karten, eine wählen oder für Schrott überspringen.

Enthält außerdem die gemeinsamen Bausteine der Run-Zwischenszenen (Draft, Shop, Ereignis,
Dock): RewardScene (Eingabesperre nach dem Öffnen, Statusleiste, einmaliger Abschluss),
Hotspots (Auswahl per Tasten in Zeilen, Maus-Hover, Klick) und wrap_text.

Controller-Protokoll (Task 10): controller.state (RunState), controller.meta (MetaProgress),
controller.draft_done(). Die Szene wendet die Wahl selbst an (rewards.apply_offer bzw.
rewards.skip_draft) und ruft danach genau einmal draft_done().
"""
from __future__ import annotations

from typing import TYPE_CHECKING, Any, List, Optional, Sequence, Tuple

import pyxel

from .. import audio
from .. import config as C
from .. import gfx
from .. import icons
from ..input import InputState
from ..run import rewards, synergies
from ..run.items import get_item
from ..run.rewards import Offer
from ..run.state import effective_hp, effective_max_hp
from .base import _StarScene, big_text_center

if TYPE_CHECKING:  # pragma: no cover
    from ..app import App

Rect = Tuple[float, float, float, float]

INPUT_DELAY = 12        # Frames nach dem Öffnen ohne Eingabe (kein versehentlicher Klick)
HEADER_H = 16
HINT_Y = 340

RARITY_NAMES = {"common": "COMMON", "rare": "RARE", "epic": "EPIC", "legendary": "LEGENDARY"}
KIND_NAMES = {
    "weapon_level": "WEAPON UPGRADE",
    "weapon_switch": "NEW WEAPON",
    "stat": "SHIP UPGRADE",
    "repair": "SERVICE",
    "rockets": "AMMO",
    "bomb": "AMMO",
}


# ---------------------------------------------------------------------- Helfer


def wrap_text(text: str, max_chars: int) -> List[str]:
    """Wortweise umbrechen; zu lange Wörter werden hart geteilt."""
    max_chars = max(1, int(max_chars))
    lines: List[str] = []
    line = ""
    for word in text.split():
        while len(word) > max_chars:
            if line:
                lines.append(line)
                line = ""
            lines.append(word[:max_chars])
            word = word[max_chars:]
        if not word:
            continue
        if not line:
            line = word
        elif len(line) + 1 + len(word) <= max_chars:
            line += " " + word
        else:
            lines.append(line)
            line = word
    if line:
        lines.append(line)
    return lines


def offer_color(offer: Offer) -> int:
    if offer.kind == "module":
        return icons.RARITY_COLORS.get(offer.rarity, C.WHITE)
    return C.WHITE


def offer_kind_text(offer: Offer) -> str:
    if offer.kind == "module":
        return f"{RARITY_NAMES.get(offer.rarity, offer.rarity.upper())} MODULE"
    return KIND_NAMES.get(offer.kind, offer.kind.upper())


def offer_tags(offer: Offer) -> Tuple[str, ...]:
    if offer.kind != "module" or not offer.item_id:
        return ()
    try:
        return get_item(offer.item_id).tags
    except KeyError:
        return ()


def synergy_hints(state: Any, offer: Offer) -> List[str]:
    """"HEAT SYNERGY 2/3" je Tag, der mit diesem Modul näher an die Schwelle rückt."""
    if offer.kind != "module" or offer.item_id in state.modules:
        return []
    counts = synergies.tag_counts(state.modules)
    hints = []
    for tag in offer_tags(offer):
        have = counts.get(tag, 0)
        if have < synergies.SYNERGY_THRESHOLD:
            hints.append(f"{tag.upper()} SYNERGY {have + 1}/{synergies.SYNERGY_THRESHOLD}")
    return hints


def num(v: float) -> str:
    return str(int(v)) if float(v).is_integer() else f"{v:.1f}"


def inside(rect: Rect, mx: Optional[float], my: Optional[float]) -> bool:
    if mx is None or my is None:
        return False
    x, y, w, h = rect
    return x <= mx < x + w and y <= my < y + h


class Hotspots:
    """Auswählbare Flächen: Links/Rechts innerhalb einer Zeile, Hoch/Runter zwischen Zeilen,
    Maus-Hover wählt, Klick löst nur über einer Fläche aus, Bestätigen löst die Auswahl aus."""

    def __init__(self) -> None:
        self.items: List[Tuple[Any, Rect]] = []
        self.index = 0
        self.hover: Optional[int] = None

    def set(self, items: Sequence[Tuple[Any, Rect]]) -> None:
        current = self.current()
        self.items = list(items)
        keys = self.keys()
        self.index = keys.index(current) if current in keys else 0

    def keys(self) -> List[Any]:
        return [k for k, _ in self.items]

    def current(self) -> Any:
        if not self.items:
            return None
        return self.items[self.index % len(self.items)][0]

    def focus(self, key: Any) -> None:
        keys = self.keys()
        if key in keys:
            self.index = keys.index(key)

    def rect(self, key: Any) -> Rect:
        for k, r in self.items:
            if k == key:
                return r
        raise KeyError(key)

    def hit(self, mx: Optional[float], my: Optional[float]) -> Optional[int]:
        for i, (_, r) in enumerate(self.items):
            if inside(r, mx, my):
                return i
        return None

    def _rows(self) -> List[List[int]]:
        ys = sorted({round(r[1]) for _, r in self.items})
        rows = []
        for y in ys:
            row = [i for i, (_, r) in enumerate(self.items) if round(r[1]) == y]
            rows.append(sorted(row, key=lambda i: self.items[i][1][0]))
        return rows

    def _center_x(self, i: int) -> float:
        x, _, w, _ = self.items[i][1]
        return x + w / 2

    def _move(self, dx: int, dy: int) -> None:
        rows = self._rows()
        r = next(n for n, row in enumerate(rows) if self.index in row)
        row = rows[r]
        if dx:
            self.index = row[(row.index(self.index) + dx) % len(row)]
        if dy:
            target = rows[(r + dy) % len(rows)]
            cx = self._center_x(self.index)
            self.index = min(target, key=lambda i: abs(self._center_x(i) - cx))

    def update(self, inp: InputState) -> Any:
        """Ausgelöster Schlüssel oder None."""
        if not self.items:
            return None
        self.index %= len(self.items)
        self.hover = self.hit(inp.mouse_x, inp.mouse_y)
        if self.hover is not None:
            self.index = self.hover
        if inp.left:
            self._move(-1, 0)
        if inp.right:
            self._move(1, 0)
        if inp.up:
            self._move(0, -1)
        if inp.down:
            self._move(0, 1)
        if inp.click:
            # Klick nur auf einer Fläche, Klicks ins Leere ignorieren
            return self.items[self.hover][0] if self.hover is not None else None
        if inp.confirm:
            return self.current()
        return None


# ---------------------------------------------------------------------- Basis der Run-Zwischenszenen


class RewardScene(_StarScene):
    """Gemeinsame Basis: Eingabesperre, Abschluss genau einmal, Statusleiste."""

    def __init__(self, app: "App", controller: Any) -> None:
        super().__init__(app)
        self.controller = controller
        self.hot = Hotspots()
        self.done = False
        self.message = ""
        self.message_timer = 0

    @property
    def state(self) -> Any:
        return self.controller.state

    def ready(self) -> bool:
        return not self.done and self.frame > INPUT_DELAY

    def say(self, text: str, frames: int = 60) -> None:
        self.message = text
        self.message_timer = frames

    def update(self, inp: InputState) -> None:
        super().update(inp)
        if self.message_timer:
            self.message_timer -= 1
        self.layout()
        if not self.ready():
            return
        key = self.hot.update(inp)
        self.handle(key, inp)

    def hot_rect(self, key: Any) -> Rect:
        """Fläche zu key. Fehlt sie (erster Frame vor update, oder der Zustand hat sich
        seit dem letzten layout geändert), wird das Layout neu gesetzt."""
        if key not in self.hot.keys():
            self.layout()
        return self.hot.rect(key)

    def layout(self) -> None:
        """Hotspots für den aktuellen Zustand setzen."""

    def handle(self, key: Any, inp: InputState) -> None:
        """Ausgelöste Fläche (oder None) verarbeiten."""

    def finish(self, callback_name: str, *args: Any) -> None:
        if self.done:
            return
        self.done = True
        getattr(self.controller, callback_name)(*args)

    # ------------------------------------------------------------------ Zeichnen

    def draw_status(self, title: str) -> None:  # pragma: no cover (Grafik)
        s = self.state
        pyxel.rect(0, 0, C.WIDTH, HEADER_H, C.NAVY)
        pyxel.line(0, HEADER_H, C.WIDTH, HEADER_H, C.DARK_BLUE)
        hp, top = effective_hp(s), effective_max_hp(s)   # GLASS CANNON: Gefechtsgrenze zeigen
        pyxel.text(6, 5, f"HP {num(hp)}/{num(top)}", C.RED)
        pyxel.text(80, 5, f"SCRAP {s.scrap}", C.YELLOW)
        gfx.text_center(5, title, C.CYAN)
        right = f"RKT {s.rockets}  BMB {s.bombs}  {s.weapon_kind.upper()} LV {s.weapon_level}"
        pyxel.text(C.WIDTH - 6 - len(right) * 4, 5, right, C.LIGHT_BLUE)

    def draw_button(self, key: Any, text: str, enabled: bool = True,
                    color: int = C.WHITE) -> None:  # pragma: no cover (Grafik)
        x, y, w, h = self.hot_rect(key)
        sel = self.hot.current() == key and not self.done
        pyxel.rect(x, y, w, h, C.NAVY if sel else C.BLACK)
        pyxel.rectb(x, y, w, h, (C.YELLOW if enabled else C.GRAY) if sel else C.DARK_BLUE)
        col = color if enabled else C.GRAY
        if sel and enabled and (self.frame // 6) % 2:
            col = C.YELLOW
        gfx.text_center(y + (h - 5) / 2, text, col, x=x + w / 2)

    def draw_message(self, y: float) -> None:  # pragma: no cover (Grafik)
        if self.message_timer:
            gfx.text_center(y, self.message, C.RED if (self.message_timer // 4) % 2 else C.ORANGE)

    def draw_hint(self, text: str) -> None:  # pragma: no cover (Grafik)
        gfx.text_center(HINT_Y, text, C.GRAY)


# ---------------------------------------------------------------------- Draft


CARD_GAP = 8
CARD_Y = 52
CARD_H = 200
CARD_MAX_W = 128
SKIP_W, SKIP_H, SKIP_Y = 150, 18, 270


class DraftScene(RewardScene):
    def __init__(self, app: "App", controller: Any, offers: List[Offer]) -> None:
        super().__init__(app, controller)
        self.offers = list(offers)
        self.taken: Optional[int] = None

    def enter(self) -> None:
        audio.play_sfx("draft_open")

    # ------------------------------------------------------------------ Logik

    def card_width(self) -> float:
        n = max(1, len(self.offers))
        return min(CARD_MAX_W, (C.WIDTH - 16 - (n - 1) * CARD_GAP) // n)

    def card_rect(self, i: int) -> Rect:
        n = max(1, len(self.offers))
        w = self.card_width()
        total = n * w + (n - 1) * CARD_GAP
        x0 = (C.WIDTH - total) / 2
        return (x0 + i * (w + CARD_GAP), CARD_Y, w, CARD_H)

    def skip_rect(self) -> Rect:
        return ((C.WIDTH - SKIP_W) / 2, SKIP_Y, SKIP_W, SKIP_H)

    def layout(self) -> None:
        items: List[Tuple[Any, Rect]] = [(i, self.card_rect(i)) for i in range(len(self.offers))]
        items.append(("skip", self.skip_rect()))
        self.hot.set(items)

    def handle(self, key: Any, inp: InputState) -> None:
        if key is None:
            return
        if key == "skip":
            rewards.skip_draft(self.state)
            audio.play_sfx("scrap")
        else:
            self.taken = int(key)
            rewards.apply_offer(self.state, self.offers[self.taken])
        self.finish("draft_done")

    # ------------------------------------------------------------------ Zeichnen

    def draw(self) -> None:  # pragma: no cover (Grafik)
        self.draw_back()
        self.draw_status("SALVAGE")
        big_text_center(24, "CHOOSE A REWARD", C.YELLOW)
        for i, offer in enumerate(self.offers):
            self._draw_card(i, offer)
        self.draw_button("skip", f"SKIP  +{rewards.SKIP_SCRAP} SCRAP", color=C.YELLOW)
        self.draw_hint("LEFT/RIGHT OR MOUSE TO PICK   ENTER OR CLICK TO TAKE   DOWN FOR SKIP")

    def _draw_card(self, i: int, offer: Offer) -> None:  # pragma: no cover (Grafik)
        x, y, w, h = self.card_rect(i)
        sel = self.hot.current() == i
        if sel:
            y -= 4
        col = offer_color(offer)
        pyxel.rect(x, y, w, h, C.NAVY if sel else C.BLACK)
        pyxel.rectb(x, y, w, h, col if sel else C.DARK_BLUE)
        if sel:
            pyxel.rectb(x - 1, y - 1, w + 2, h + 2, C.YELLOW if (self.frame // 6) % 2 else col)
        cx = x + w / 2
        icons.draw_offer_icon(cx - 6, y + 8, offer, self.frame)
        chars = int((w - 8) // 4)
        ty = y + 26
        for line in wrap_text(offer.label, chars)[:2]:
            gfx.text_center(ty, line, col, x=cx)
            ty += 8
        gfx.text_center(y + 44, offer_kind_text(offer), C.GRAY, x=cx)
        pyxel.line(x + 6, y + 54, x + w - 7, y + 54, C.DARK_BLUE)
        ty = y + 60
        for line in wrap_text(offer.desc, chars)[:8]:
            gfx.text_center(ty, line, C.WHITE, x=cx)
            ty += 9
        tags = offer_tags(offer)
        by = y + h - 36
        if tags:
            gfx.text_center(by, " ".join(t.upper() for t in tags), icons.TAG_COLORS.get(tags[0], C.GRAY), x=cx)
        for n, hint in enumerate(synergy_hints(self.state, offer)[:2]):
            done = hint.endswith(f"{synergies.SYNERGY_THRESHOLD}/{synergies.SYNERGY_THRESHOLD}")
            blink = done and (self.frame // 8) % 2
            gfx.text_center(by + 10 + n * 9, hint, C.WHITE if blink else (C.YELLOW if done else C.LIME), x=cx)
