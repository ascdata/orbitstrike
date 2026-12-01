"""Sternenkarte eines Sektors: Route wählen, Knoten betreten.

Die Szene spricht nur über das Controller-Protokoll mit dem Run:
controller.state (RunState), controller.map (SectorMap), controller.choose_node(node_id),
für das Kartenmenü (ESC) optional controller.save() und controller.abandon().
update() ruft Pyxel nie auf; Symbole entstehen ausschließlich aus Pyxel-Primitiven.
"""
from __future__ import annotations

import importlib
import math
from typing import TYPE_CHECKING, Any, Callable, Dict, List, Optional, Tuple

import pyxel

from .. import audio
from .. import config as C
from .. import gfx
from ..input import InputState
from ..run.mapgen import MapNode
from ..run.state import effective_hp, effective_max_hp
from .base import Menu, _StarScene, big_text_center

if TYPE_CHECKING:  # pragma: no cover
    from ..app import App

SECTOR_NAMES = {1: "OUTER RIM", 2: "MINEFIELD NEBULA", 3: "VOID EXPANSE"}

# Anzeigename und Kurzbeschreibung je Knotentyp
KIND_INFO: Dict[str, Tuple[str, str]] = {
    "combat": ("COMBAT", "3 WAVES, THEN DRAFT"),
    "elite": ("ELITE", "WAVES AND ELITE FOES, RARER DRAFT"),
    "shop": ("SHOP", "MODULES, WEAPON, REPAIR, AMMO"),
    "event": ("EVENT", "UNKNOWN SIGNAL, MAKE A CHOICE"),
    "dock": ("DOCK", "REPAIR, UPGRADE OR REMOVE"),
    "treasure": ("TREASURE", "ONE RARE+ MODULE"),
    "anomaly": ("ANOMALY", "MUTATED FIGHT, DOUBLE REWARD"),
    "boss": ("BOSS", "SECTOR BOSS, EPIC+ DRAFT"),
}
# Symbolfarben (Hauptfarbe, Akzent) je Knotentyp
KIND_COLORS: Dict[str, Tuple[int, int]] = {
    "combat": (C.WHITE, C.LIGHT_BLUE),
    "elite": (C.RED, C.BLACK),
    "shop": (C.YELLOW, C.ORANGE),
    "event": (C.CYAN, C.LIGHT_BLUE),
    "dock": (C.LIME, C.GREEN),
    "treasure": (C.ORANGE, C.YELLOW),
    "anomaly": (C.PINK, C.PURPLE),
    "boss": (C.YELLOW, C.RED),
}
DIM_COLORS = (C.GRAY, C.DARK_BLUE)

# Layout: Reihe 0 unten, Boss oben
MAP_BOTTOM = 306
ROW_STEP = 37
COL_STEP = 90
NODE_RADIUS = 9
BOSS_RADIUS = 12
HIT_RADIUS = 13
HEADER_H = 16
MODULE_BAR_Y = 334
HINT_Y = MODULE_BAR_Y - 12          # Hinweiszeile y=322, zwischen unterster Knotenreihe und Modulleiste
MENU_BOX = (C.WIDTH / 2 - 100, 120, 200, 110)


class MapScene(_StarScene):
    # Kartenmenü per ESC/P: weiter, zum Titel (Run bleibt gespeichert) oder Run aufgeben
    MENU_ITEMS = ("RESUME", "TITLE", "ABANDON RUN")

    def __init__(self, app: "App", controller: Any) -> None:
        super().__init__(app)
        self.controller = controller
        self.index = 0
        self.hover: Optional[str] = None
        # zuletzt gesehene Position, bei Änderung startet die Auswahl wieder beim ersten Knoten
        self._seen_position: Optional[str] = controller.state.position
        self.menu_open = False
        self.menu = Menu(self.MENU_ITEMS, MENU_BOX[1] + 46, spacing=18, width=160)

    def enter(self) -> None:
        audio.play_music("map")

    # ------------------------------------------------------------------ Logik

    def choices(self) -> List[MapNode]:
        return self.controller.map.choices(self.controller.state.position)

    def selected(self) -> Optional[MapNode]:
        options = self.choices()
        if not options:
            return None
        return options[self.index % len(options)]

    def tooltip_node(self) -> Optional[MapNode]:
        """Knoten unter der Maus, sonst der ausgewählte."""
        if self.hover is not None:
            return self.controller.map.nodes.get(self.hover)
        return self.selected()

    def node_pos(self, node: MapNode) -> Tuple[float, float]:
        y = MAP_BOTTOM - node.row * ROW_STEP
        if node.kind == "boss":
            return C.WIDTH / 2, y
        return C.WIDTH / 2 + (node.col - 1.5) * COL_STEP, y

    def hit(self, mx: Optional[float], my: Optional[float]) -> Optional[str]:
        if mx is None or my is None:
            return None
        for node in self.controller.map.nodes.values():
            x, y = self.node_pos(node)
            if (mx - x) ** 2 + (my - y) ** 2 <= HIT_RADIUS ** 2:
                return node.id
        return None

    def _toggle_menu(self) -> None:
        self.menu_open = not self.menu_open
        self.menu.index = 0
        self.hover = None

    def _update_menu(self, inp: InputState) -> None:
        if inp.back or inp.pause:
            self._toggle_menu()
            return
        action = self.menu.update(inp)
        if action is None or action[0] != "select":
            return
        choice = self.MENU_ITEMS[action[1]]
        if choice == "RESUME":
            self._toggle_menu()
        elif choice == "TITLE":
            # Auf der Karte ist pending None: der gespeicherte Run lässt sich mit CONTINUE RUN fortsetzen
            save = getattr(self.controller, "save", None)
            if save is not None:
                save()
            from .title import TitleScene

            self.app.change(TitleScene(self.app))
        elif choice == "ABANDON RUN":
            self.menu_open = False
            abandon = getattr(self.controller, "abandon", None)
            if abandon is not None:
                abandon()

    def update(self, inp: InputState) -> None:
        super().update(inp)
        if self.menu_open:
            self._update_menu(inp)
            return
        if inp.back or inp.pause:
            self._toggle_menu()
            return
        position = self.controller.state.position
        if position != self._seen_position:
            self._seen_position = position
            self.index = 0
        options = self.choices()
        ids = [n.id for n in options]
        self.hover = self.hit(inp.mouse_x, inp.mouse_y)
        if not options:
            self.index = 0
            return
        if self.hover in ids:
            self.index = ids.index(self.hover)
        if inp.left:
            self.index = (self.index - 1) % len(ids)
        if inp.right:
            self.index = (self.index + 1) % len(ids)
        self.index %= len(ids)
        if inp.click:
            # Klick nur auf einem wählbaren Knoten, Klicks ins Leere oder auf andere Knoten ignorieren
            if self.hover in ids:
                self.controller.choose_node(self.hover)
            return
        if inp.confirm:
            self.controller.choose_node(ids[self.index])

    # ------------------------------------------------------------------ Zeichnen

    def draw(self) -> None:  # pragma: no cover (Grafik)
        self.draw_back()
        state = self.controller.state
        smap = self.controller.map
        visited = set(state.visited)
        options = {n.id for n in self.choices()}
        sel = self.selected()
        origin = state.position

        # Kanten
        for node in smap.nodes.values():
            x0, y0 = self.node_pos(node)
            for nid in node.next:
                succ = smap.nodes[nid]
                x1, y1 = self.node_pos(succ)
                if node.id in visited and nid in visited:
                    col = C.LIGHT_BLUE
                elif node.id == origin and nid in options:
                    col = C.YELLOW if sel is not None and nid == sel.id else C.ORANGE
                else:
                    col = C.DARK_BLUE
                pyxel.line(x0, y0, x1, y1, col)

        # Knoten
        blink = (self.frame // 8) % 2 == 0
        pulse = (self.frame // 5) % 3
        for node in smap.nodes.values():
            x, y = self.node_pos(node)
            r = BOSS_RADIUS if node.kind == "boss" else NODE_RADIUS
            dim = node.id in visited and node.id != origin
            pyxel.circ(x, y, r, C.BLACK)
            ring = C.NAVY
            if node.id in options:
                ring = C.YELLOW if sel is not None and node.id == sel.id else C.ORANGE
            elif node.id == origin:
                ring = C.WHITE if blink else C.LIGHT_BLUE
            elif dim:
                ring = C.DARK_BLUE
            pyxel.circb(x, y, r, ring)
            if node.id in options and sel is not None and node.id == sel.id:
                pyxel.circb(x, y, r + 2 + pulse, C.YELLOW)
            elif node.id in options:
                pyxel.circb(x, y, r + 2, C.BROWN)
            if node.id == origin and blink:
                pyxel.circb(x, y, r + 3, C.WHITE)
            main, accent = DIM_COLORS if dim else KIND_COLORS.get(node.kind, (C.WHITE, C.GRAY))
            draw_node_symbol(node.kind, x, y, main, accent)

        self._draw_tooltip()
        self._draw_header()
        self._draw_modules()
        gfx.text_center(HINT_Y, "LEFT/RIGHT OR MOUSE TO PICK   ENTER OR CLICK TO JUMP   ESC MENU", C.GRAY)
        if self.menu_open:
            self._draw_menu()

    def _draw_menu(self) -> None:  # pragma: no cover (Grafik)
        pyxel.dither(0.6)
        pyxel.rect(0, 0, C.WIDTH, C.HEIGHT, C.BLACK)
        pyxel.dither(1.0)
        x, y, w, h = MENU_BOX
        pyxel.rect(x, y, w, h, C.BLACK)
        pyxel.rectb(x, y, w, h, C.LIGHT_BLUE)
        big_text_center(y + 12, "STAR MAP", C.WHITE, 3)
        self.menu.draw()
        gfx.text_center(y + h - 12, "RUN STAYS SAVED ON TITLE", C.GRAY)

    def _draw_tooltip(self) -> None:  # pragma: no cover (Grafik)
        node = self.tooltip_node()
        if node is None:
            return
        name, desc = KIND_INFO.get(node.kind, (node.kind.upper(), ""))
        x, y = self.node_pos(node)
        w = max(len(name), len(desc)) * 4 + 8
        h = 20
        tx = x + 16
        if tx + w > C.WIDTH - 4:
            tx = x - 16 - w
        ty = y - h / 2
        pyxel.rect(tx, ty, w, h, C.NAVY)
        pyxel.rectb(tx, ty, w, h, KIND_COLORS.get(node.kind, (C.WHITE, C.GRAY))[0])
        pyxel.text(tx + 4, ty + 4, name, KIND_COLORS.get(node.kind, (C.WHITE, C.GRAY))[0])
        pyxel.text(tx + 4, ty + 12, desc, C.WHITE)

    def _draw_header(self) -> None:  # pragma: no cover (Grafik)
        state = self.controller.state
        sector = self.controller.map.sector
        pyxel.rect(0, 0, C.WIDTH, HEADER_H, C.NAVY)
        pyxel.line(0, HEADER_H, C.WIDTH, HEADER_H, C.DARK_BLUE)
        # GLASS CANNON: Gefechtsgrenze zeigen, state.max_hp bleibt ungekürzt
        pyxel.text(6, 5, f"HP {_num(effective_hp(state))}/{_num(effective_max_hp(state))}", C.RED)
        pyxel.text(90, 5, f"SCRAP {state.scrap}", C.YELLOW)
        title = f"SECTOR {sector}  {SECTOR_NAMES.get(sector, '')}".rstrip()
        gfx.text_center(5, title, C.CYAN)
        threat = f"THREAT {state.threat}"
        pyxel.text(C.WIDTH - 6 - len(threat) * 4, 5, threat, C.PINK if state.threat else C.GRAY)

    def _draw_modules(self) -> None:  # pragma: no cover (Grafik)
        modules = list(self.controller.state.modules)
        y = MODULE_BAR_Y
        pyxel.rect(0, y, C.WIDTH, C.HEIGHT - y, C.NAVY)
        pyxel.line(0, y, C.WIDTH, y, C.DARK_BLUE)
        pyxel.text(6, y + 10, "MODULES", C.GRAY)
        if not modules:
            pyxel.text(40, y + 10, "NONE", C.DARK_BLUE)
            return
        draw_icon = _icon_drawer()
        x = 40
        for mid in modules:
            item = _item(mid)
            if draw_icon is not None and item is not None:
                draw_icon(x, y + 7, item, self.frame)
                x += 16
            else:
                short = module_short(item.name if item is not None else mid)
                w = len(short) * 4 + 4
                pyxel.rectb(x, y + 7, w, 12, C.LIGHT_BLUE)
                pyxel.text(x + 2, y + 10, short, C.WHITE)
                x += w + 3
            if x > C.WIDTH - 20:
                break


# ---------------------------------------------------------------------- Helfer


def module_short(name: str) -> str:
    """Kürzel für die Modulleiste: Anfangsbuchstaben, bei einem Wort die ersten drei Buchstaben."""
    words = name.replace("_", " ").upper().split()
    if not words:
        return "?"
    if len(words) == 1:
        return words[0][:3]
    return "".join(w[0] for w in words)[:3]


def _num(v: float) -> str:
    return str(int(v)) if float(v).is_integer() else f"{v:.1f}"


def _item(mid: str) -> Any:
    try:
        from ..run import items
        return items.get_item(mid)
    except (KeyError, ImportError):
        return None


def _icon_drawer() -> Optional[Callable[..., None]]:
    """icons.draw_item_icon, sobald Task 11 das Modul liefert; sonst None."""
    try:
        icons = importlib.import_module("orbitstrike.icons")
    except ImportError:
        return None
    return getattr(icons, "draw_item_icon", None)


def draw_node_symbol(kind: str, x: float, y: float, col: int, accent: int) -> None:  # pragma: no cover
    """Symbol des Knotentyps, zentriert auf (x, y), etwa 13x13 Pixel."""
    fn = _SYMBOLS.get(kind)
    if fn is not None:
        fn(x, y, col, accent)
    else:
        pyxel.circ(x, y, 3, col)


def _sym_sword(x: float, y: float, col: int, accent: int) -> None:  # pragma: no cover
    # Klinge diagonal, Parierstange quer, Knauf unten links
    pyxel.line(x - 2, y + 2, x + 5, y - 5, col)
    pyxel.line(x - 1, y + 2, x + 5, y - 4, col)
    pyxel.line(x - 5, y - 1, x + 1, y + 5, accent)
    pyxel.line(x - 2, y + 3, x - 5, y + 6, accent)
    pyxel.pset(x - 6, y + 6, col)


def _sym_skull(x: float, y: float, col: int, accent: int) -> None:  # pragma: no cover
    pyxel.circ(x, y - 1, 5, col)
    pyxel.rect(x - 3, y + 3, 7, 3, col)
    pyxel.rect(x - 3, y - 2, 2, 3, C.BLACK)
    pyxel.rect(x + 2, y - 2, 2, 3, C.BLACK)
    pyxel.pset(x, y + 2, C.BLACK)
    pyxel.line(x - 1, y + 4, x - 1, y + 5, C.BLACK)
    pyxel.line(x + 1, y + 4, x + 1, y + 5, C.BLACK)


def _sym_coin(x: float, y: float, col: int, accent: int) -> None:  # pragma: no cover
    pyxel.circ(x, y, 5, col)
    pyxel.circb(x, y, 5, accent)
    pyxel.text(x - 1, y - 2, "$", accent)


def _sym_question(x: float, y: float, col: int, accent: int) -> None:  # pragma: no cover
    for dx in (0, 1):
        pyxel.line(x - 3 + dx, y - 3, x - 1 + dx, y - 5, col)
        pyxel.line(x - 1 + dx, y - 5, x + 1 + dx, y - 5, col)
        pyxel.line(x + 2 + dx, y - 4, x + 2 + dx, y - 2, col)
        pyxel.line(x + 1 + dx, y - 1, x + dx, y, col)
        pyxel.line(x + dx, y, x + dx, y + 1, col)
    pyxel.rect(x, y + 3, 2, 2, col)


def _sym_wrench(x: float, y: float, col: int, accent: int) -> None:  # pragma: no cover
    pyxel.line(x - 5, y + 5, x + 1, y - 1, col)
    pyxel.line(x - 4, y + 5, x + 1, y, col)
    pyxel.line(x - 5, y + 4, x, y - 1, col)
    pyxel.circ(x + 2, y - 2, 3, col)
    pyxel.rect(x + 3, y - 6, 3, 3, C.BLACK)  # Maulöffnung
    pyxel.pset(x - 4, y + 4, accent)


def _sym_chest(x: float, y: float, col: int, accent: int) -> None:  # pragma: no cover
    pyxel.rect(x - 5, y - 4, 11, 3, col)
    pyxel.rect(x - 5, y - 1, 11, 6, C.BROWN if col != DIM_COLORS[0] else C.DARK_BLUE)
    pyxel.rectb(x - 5, y - 1, 11, 6, col)
    pyxel.rect(x - 1, y - 2, 3, 3, accent)


def _sym_spiral(x: float, y: float, col: int, accent: int) -> None:  # pragma: no cover
    px, py = x, y
    steps = 28
    for i in range(1, steps + 1):
        t = i / steps * 3.2 * math.pi
        r = 0.6 + t * 0.55
        nx, ny = x + math.cos(t) * r, y + math.sin(t) * r
        pyxel.line(px, py, nx, ny, col if i > 6 else accent)
        px, py = nx, ny


def _sym_crown(x: float, y: float, col: int, accent: int) -> None:  # pragma: no cover
    pyxel.rect(x - 6, y + 1, 13, 4, col)
    pyxel.tri(x - 6, y + 1, x - 6, y - 5, x - 2, y + 1, col)
    pyxel.tri(x - 3, y + 1, x, y - 6, x + 3, y + 1, col)
    pyxel.tri(x + 2, y + 1, x + 6, y - 5, x + 6, y + 1, col)
    pyxel.pset(x - 3, y + 3, accent)
    pyxel.pset(x, y + 3, accent)
    pyxel.pset(x + 3, y + 3, accent)


_SYMBOLS: Dict[str, Callable[[float, float, int, int], None]] = {
    "combat": _sym_sword,
    "elite": _sym_skull,
    "shop": _sym_coin,
    "event": _sym_question,
    "dock": _sym_wrench,
    "treasure": _sym_chest,
    "anomaly": _sym_spiral,
    "boss": _sym_crown,
}
