"""Shop-Knoten: Angebote kaufen, Module und Waffe neu würfeln, mit BLOOD CONTRACT in HP zahlen.

Preise kommen nur aus shop.shop_price(state, shop, i): der Bedrohungsfaktor steckt schon in
offer.price, shop_mult (SCRAP-Synergie) rechnet shop_price dazu. Gekauft wird über shop.buy,
das unbezahlbare Käufe ablehnt. Controller-Protokoll: controller.state, controller.meta,
controller.shop_done(); optional controller.save_shop(shop) nach jedem Kauf und Reroll (damit
ein Neustart mitten im Shop nichts verliert) und controller.reroll_rng(shop) als Zufallsquelle.
"""
from __future__ import annotations

import random
from typing import TYPE_CHECKING, Any, List, Set, Tuple

import pyxel

from .. import audio
from .. import config as C
from .. import gfx
from .. import icons
from ..input import InputState
from ..run import meta as M
from ..run import rewards
from ..run import shop as S
from ..run.rng import rng_for
from ..run.state import effective_hp
from .base import big_text_center
from .draft import Rect, RewardScene, offer_color, offer_kind_text, wrap_text

if TYPE_CHECKING:  # pragma: no cover
    from ..app import App

COLS = 4
CELL_W, CELL_H, CELL_GAP = 110, 98, 6
GRID_Y = 46
BUTTON_Y, BUTTON_H = 264, 18


def unlocked_for(controller: Any) -> Set[str]:
    """Freigeschaltete Module aus controller.meta; ohne Meta alle Module."""
    meta = getattr(controller, "meta", None)
    if meta is None:
        return set(M.ALL_MODULE_IDS)
    return M.unlocked_modules(meta)


class ShopScene(RewardScene):
    def __init__(self, app: "App", controller: Any, shop: S.Shop) -> None:
        super().__init__(app, controller)
        self.shop = shop
        self.pay_hp = False
        self.unlocked = unlocked_for(controller)

    def enter(self) -> None:
        audio.play_music("shop")

    # ------------------------------------------------------------------ Abfragen

    def can_pay_hp(self) -> bool:
        return rewards.run_value(self.state, "hp_payment", 0) > 0

    def price(self, i: int) -> int:
        return S.shop_price(self.state, self.shop, i)

    def status(self, i: int) -> Tuple[bool, str]:
        """(kaufbar, Grund) für die aktuelle Zahlungsart."""
        ok, why = S.can_buy(self.state, self.shop, i)
        if not ok:
            return False, why
        if self.pay_hp:
            if effective_hp(self.state) - S.hp_cost(self.price(i)) >= 1:
                return True, ""
            return False, "NO HP"
        if why == "HP":
            return False, "NO SCRAP"
        return True, ""

    def reroll_cost(self) -> int:
        return S.reroll_cost(self.shop)

    def reroll_ready(self) -> bool:
        return self.state.scrap >= self.reroll_cost() and S.can_reroll(self.state, self.unlocked)

    def reroll_rng(self) -> random.Random:
        """Zufall für den nächsten Reroll vom Controller; eigener Schlüssel nur ohne Controller-Methode."""
        source = getattr(self.controller, "reroll_rng", None)
        if source is not None:
            return source(self.shop)
        s = self.state
        return rng_for(s.seed, "shop_reroll", s.sector, s.position, self.shop.rerolls)

    def _save(self) -> None:
        save = getattr(self.controller, "save_shop", None)
        if save is not None:
            save(self.shop)

    # ------------------------------------------------------------------ Layout

    def offer_rect(self, i: int) -> Rect:
        row, col = divmod(i, COLS)
        in_row = min(COLS, len(self.shop.offers) - row * COLS)
        total = in_row * CELL_W + (in_row - 1) * CELL_GAP
        x0 = (C.WIDTH - total) / 2
        return (x0 + col * (CELL_W + CELL_GAP), GRID_Y + row * (CELL_H + CELL_GAP), CELL_W, CELL_H)

    def buttons(self) -> List[Tuple[str, float]]:
        result = [("reroll", 120.0)]
        if self.can_pay_hp():
            result.append(("pay_hp", 140.0))
        result.append(("leave", 100.0))
        return result

    def button_rect(self, key: str) -> Rect:
        return self.hot.rect(key)

    def layout(self) -> None:
        items: List[Tuple[Any, Rect]] = [(i, self.offer_rect(i)) for i in range(len(self.shop.offers))]
        buttons = self.buttons()
        total = sum(w for _, w in buttons) + 10 * (len(buttons) - 1)
        x = (C.WIDTH - total) / 2
        for key, w in buttons:
            items.append((key, (x, BUTTON_Y, w, BUTTON_H)))
            x += w + 10
        self.hot.set(items)
        if not self.can_pay_hp():
            self.pay_hp = False

    # ------------------------------------------------------------------ Eingabe

    def handle(self, key: Any, inp: InputState) -> None:
        if inp.back and key is None:
            self.hot.focus("leave")
            return
        if key is None:
            return
        if key == "leave":
            self.finish("shop_done")
        elif key == "pay_hp":
            self.pay_hp = not self.pay_hp
        elif key == "reroll":
            self._reroll()
        else:
            self._buy(int(key))

    def _reroll(self) -> None:
        if not S.can_reroll(self.state, self.unlocked):
            self.say("NOTHING LEFT TO REROLL")
            return
        if self.state.scrap < self.reroll_cost():
            self.say("NOT ENOUGH SCRAP")
            return
        if S.reroll(self.state, self.shop, self.reroll_rng(), self.unlocked):
            audio.play_sfx("buy")
            self._save()
            self.layout()

    def _buy(self, i: int) -> None:
        ok, why = self.status(i)
        if not ok:
            self.say(_REASONS.get(why, why or "NOT AVAILABLE"))
            return
        if S.buy(self.state, self.shop, i, pay_hp=self.pay_hp):
            audio.play_sfx("buy")
            self._save()
        else:
            self.say("NOT AVAILABLE")

    # ------------------------------------------------------------------ Zeichnen

    def draw(self) -> None:  # pragma: no cover (Grafik)
        self.draw_back()
        self.draw_status("SHOP")
        big_text_center(22, "TRADING POST", C.YELLOW)
        for i, offer in enumerate(self.shop.offers):
            self._draw_offer(i, offer)
        ready = self.reroll_ready()
        self.draw_button("reroll", f"REROLL  {self.reroll_cost()} SCRAP", ready, C.CYAN)
        if self.can_pay_hp():
            self.draw_button("pay_hp", f"PAY WITH HP: {'ON' if self.pay_hp else 'OFF'}",
                             color=C.RED if self.pay_hp else C.WHITE)
        self.draw_button("leave", "LEAVE", color=C.WHITE)
        self.draw_message(292)
        if self.pay_hp:
            gfx.text_center(306, f"BLOOD CONTRACT: 1 HP PER {S.HP_PER_SCRAP} SCRAP, NEVER FATAL", C.RED)
        self.draw_hint("ARROWS OR MOUSE TO PICK   ENTER OR CLICK TO BUY")

    def _draw_offer(self, i: int, offer: Any) -> None:  # pragma: no cover (Grafik)
        x, y, w, h = self.offer_rect(i)
        sel = self.hot.current() == i
        sold = self.shop.sold[i]
        ok, why = self.status(i)
        col = offer_color(offer) if ok else C.GRAY
        if sold:
            col = C.DARK_BLUE
        pyxel.rect(x, y, w, h, C.NAVY if sel else C.BLACK)
        pyxel.rectb(x, y, w, h, (C.YELLOW if ok else C.GRAY) if sel else C.DARK_BLUE)
        if sold:
            # verkauft: nur Name und Hinweis, gedimmt
            pyxel.rectb(x + 5, y + 5, 12, 12, C.DARK_BLUE)
        else:
            icons.draw_offer_icon(x + 5, y + 5, offer, self.frame)
        name = wrap_text(offer.label, 20)
        pyxel.text(x + 21, y + 5, name[0], col)
        if len(name) > 1:
            pyxel.text(x + 21, y + 12, name[1], col)
            kind_y = y + 21
        else:
            kind_y = y + 13
        pyxel.text(x + 21, kind_y, offer_kind_text(offer), C.GRAY)
        ty = y + 32
        for line in wrap_text(offer.desc, 25)[:4]:
            pyxel.text(x + 5, ty, line, C.DARK_BLUE if sold else (C.WHITE if ok else C.GRAY))
            ty += 8
        py = y + h - 12
        pyxel.line(x + 4, py - 4, x + w - 5, py - 4, C.DARK_BLUE)
        if sold:
            gfx.text_center(py, "SOLD", C.GRAY, x=x + w / 2)
            return
        cost = self.price(i)
        if self.pay_hp:
            text, pcol = f"{S.hp_cost(cost)} HP", C.RED
        else:
            text, pcol = f"{cost} SCRAP", C.YELLOW
        pyxel.text(x + 5, py, text, pcol if ok else C.GRAY)
        if not ok and why:
            label = _REASONS.get(why, why)
            pyxel.text(x + w - 5 - len(label) * 4, py, label, C.RED if why.startswith("NO") else C.GRAY)


_REASONS = {
    "NO SCRAP": "NO SCRAP",
    "NO HP": "NOT ENOUGH HP",
    "SOLD": "SOLD",
    "OWNED": "OWNED",
    "MAX LEVEL": "MAX LEVEL",
    "FULL HP": "FULL HP",
}
