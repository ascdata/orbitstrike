"""Anzeige während des Spiels: HUD, Banner (Stage-Intro, Warning, Stage Clear, Synergie) und große Schrift.

HudState enthält nur Logik (headless testbar), alle draw-Funktionen nutzen Pyxel.
"""
from __future__ import annotations

import math
from typing import Dict, List, Optional, Tuple

import pyxel

from . import config as C
from . import gfx

OVERDRIVE_FRAMES = 300  # Dauer des Overdrive-Powerups, nur für die Balkenlänge

# ---------------------------------------------------------------------- Logik


class Banner:
    """Ein einblendendes Schriftband. t läuft von 0 bis duration."""

    def __init__(self, kind: str, title: str, sub: str = "", duration: int = 90) -> None:
        self.kind = kind
        self.title = title
        self.sub = sub
        self.duration = duration
        self.t = 0

    @property
    def done(self) -> bool:
        return self.t >= self.duration

    def slide(self, edge: int = 15) -> float:
        """Versatz -1..0..1 für Einfahren (Anfang) und Ausfahren (Ende)."""
        if self.t < edge:
            return -(1 - self.t / edge) ** 2
        rest = self.duration - self.t
        if rest < edge:
            return (1 - rest / edge) ** 2
        return 0.0


class HudState:
    """Wertet World-Ereignisse aus und hält Banner sowie geglättete Anzeigewerte."""

    def __init__(self) -> None:
        self.banners: List[Banner] = []
        self.shown_score = 0
        self.boss_phase = 1
        self.flash = 0  # kurzes Aufblitzen der Lebensleiste bei Treffer

    @property
    def banner(self) -> Optional[Banner]:
        return self.banners[0] if self.banners else None

    def push(self, banner: Banner) -> None:
        # Warnungen haben Vorrang, sonst hinten anstellen
        if banner.kind == "warning":
            self.banners = [b for b in self.banners if b.kind != "warning"]
            self.banners.insert(0, banner)
        else:
            self.banners.append(banner)
        del self.banners[4:]

    def handle_events(self, events: List[Tuple[str, Dict]], director=None) -> None:
        for name, data in events:
            if name == "stage_start":
                stage = data.get("stage", getattr(director, "stage", 1))
                title = data.get("title") or getattr(director, "stage_title", "") or ""
                self.push(Banner("stage", f"STAGE {stage}", str(title).upper(), 90))
            elif name == "boss_warning":
                self.push(Banner("warning", "WARNING", str(data.get("name", "")).upper(), 100))
            elif name == "stage_clear":
                stage = data.get("stage")
                self.push(Banner("clear", "STAGE CLEAR", f"STAGE {stage} COMPLETE" if stage else "", 75))
            elif name == "boss_phase":
                self.boss_phase = int(data.get("phase", self.boss_phase + 1))
                self.push(Banner("phase", f"PHASE {self.boss_phase}", "", 40))
            elif name == "boss_spawn":
                self.boss_phase = 1
            elif name == "player_hit":
                self.flash = 10

    def update(self, world) -> None:
        self.handle_events(world.events, getattr(world, "director", None))
        b = self.banner
        if b is not None:
            b.t += 1
            if b.done:
                self.banners.pop(0)
        diff = world.score - self.shown_score
        if diff > 0:
            self.shown_score += max(1, int(math.ceil(diff * 0.25)))
        else:
            self.shown_score = world.score
        if self.flash:
            self.flash -= 1


# ---------------------------------------------------------------------- Große Schrift

_text_cache: Dict[str, "pyxel.Image"] = {}


def _text_image(text: str):  # pragma: no cover (Grafik)
    img = _text_cache.get(text)
    if img is None:
        img = pyxel.Image(max(1, len(text) * 4), 6)
        img.cls(0)
        img.text(0, 0, text, 7)
        if len(_text_cache) > 64:
            _text_cache.clear()
        _text_cache[text] = img
    return img


def big_text(x: float, y: float, text: str, col: int, scale: int = 2) -> None:  # pragma: no cover
    """Pyxel-Schrift vergrößert zeichnen, (x, y) ist die linke obere Ecke."""
    if not text:
        return
    img = _text_image(text)
    w, h = img.width, img.height
    pyxel.pal(7, col)
    pyxel.blt(x + w * (scale - 1) / 2, y + h * (scale - 1) / 2, img, 0, 0, w, h, 0, scale=scale)
    pyxel.pal()


def big_text_center(y: float, text: str, col: int, scale: int = 2, shadow: Optional[int] = C.NAVY,
                    x: Optional[float] = None) -> None:  # pragma: no cover
    cx = C.WIDTH / 2 if x is None else x
    left = cx - len(text) * 2 * scale
    if shadow is not None:
        big_text(left + scale // 2 + 1, y + scale // 2 + 1, text, shadow, scale)
    big_text(left, y, text, col, scale)


def big_text_width(text: str, scale: int = 2) -> int:
    return len(text) * 4 * scale


# ---------------------------------------------------------------------- Icons


def icon_rocket(x: float, y: float, col: int = C.CYAN) -> None:  # pragma: no cover
    pyxel.tri(x + 2, y, x, y + 3, x + 4, y + 3, col)
    pyxel.rect(x + 1, y + 3, 3, 4, C.WHITE)
    pyxel.pset(x, y + 7, col)
    pyxel.pset(x + 4, y + 7, col)
    pyxel.pset(x + 2, y + 8, C.ORANGE)


def icon_bomb(x: float, y: float, col: int = C.PINK) -> None:  # pragma: no cover
    pyxel.circ(x + 3, y + 5, 3, col)
    pyxel.pset(x + 2, y + 4, C.WHITE)
    pyxel.line(x + 4, y + 1, x + 5, y, C.BROWN)
    pyxel.pset(x + 6, y, C.YELLOW if (pyxel.frame_count // 4) % 2 else C.ORANGE)


def icon_heart(x: float, y: float, col: int = C.RED) -> None:  # pragma: no cover
    pyxel.rect(x + 1, y, 2, 1, col)
    pyxel.rect(x + 4, y, 2, 1, col)
    pyxel.rect(x, y + 1, 7, 2, col)
    pyxel.rect(x + 1, y + 3, 5, 1, col)
    pyxel.rect(x + 2, y + 4, 3, 1, col)
    pyxel.pset(x + 3, y + 5, col)


def icon_shield(x: float, y: float, col: int = C.CYAN) -> None:  # pragma: no cover
    pyxel.rect(x, y, 7, 4, col)
    pyxel.tri(x, y + 4, x + 6, y + 4, x + 3, y + 7, col)
    pyxel.line(x + 3, y + 1, x + 3, y + 5, C.WHITE)


def _icon_row(x: float, y: float, count: int, icon, step: int, max_icons: int = 6) -> None:  # pragma: no cover
    for i in range(min(count, max_icons)):
        icon(x + i * step, y)
    if count > max_icons:
        pyxel.text(x + max_icons * step + 1, y + 2, f"+{count - max_icons}", C.WHITE)


def _panel(x: float, y: float, w: float, h: float) -> None:  # pragma: no cover
    pyxel.dither(0.6)
    pyxel.rect(x, y, w, h, C.BLACK)
    pyxel.dither(1.0)
    pyxel.rectb(x, y, w, h, C.DARK_BLUE)


# ---------------------------------------------------------------------- HUD


def draw_hud(world, state: Optional[HudState] = None, best: int = 0,
             show_score: bool = True) -> None:  # pragma: no cover (Grafik)
    """Gefechts-HUD. show_score=False blendet SCORE, HI und Combo aus (Run-Gefecht)."""
    p = world.player
    score = state.shown_score if state is not None else world.score

    # Oben links: Punkte, Bestwert, Combo (nur Arcade)
    if show_score:
        _draw_score(world, score, best)

    # Oben rechts: Stage und Welle
    boss = world.boss
    d = world.director
    stage_name = getattr(d, "stage_name", "")
    stage_title = str(getattr(d, "stage_title", "") or "").upper()
    gfx.text_shadow(C.WIDTH - 8 - len(stage_name) * 4, 6, stage_name, C.LIGHT_BLUE)
    if stage_title:
        gfx.text_shadow(C.WIDTH - 8 - len(stage_title) * 4, 14, stage_title, C.GRAY)
    wave, waves = getattr(d, "wave", 0), getattr(d, "wave_count", 0)
    if wave and waves and boss is None:
        text = f"WAVE {wave}/{waves}"
        gfx.text_shadow(C.WIDTH - 8 - len(text) * 4, 22, text, C.WHITE)

    # Boss-Leiste
    if boss is not None:
        bw, bx, by = 200, C.WIDTH / 2 - 100, 24
        gfx.text_center(by - 10, str(boss.title).upper(), C.RED)
        gfx.bar(bx, by, bw, 5, boss.hp / max(1, boss.max_hp), C.RED if (world.frame // 6) % 4 else C.ORANGE)
        marks = getattr(boss, "phase_thresholds", None) or ()
        for m in marks:
            mx = bx + bw * float(m)
            pyxel.line(mx, by - 2, mx, by + 6, C.WHITE)

    # Unten links: Lebenspunkte und Waffe
    y = C.HEIGHT - 34
    _panel(4, y - 4, 150, 34)
    hp_low = p.hp <= max(2, p.max_hp * 0.3)
    flash = state is not None and state.flash and (state.flash // 2) % 2
    icon_heart(9, y, C.WHITE if flash else C.RED)
    gfx.bar(20, y, 90, 5, p.hp / max(1, p.max_hp),
            C.RED if hp_low and (world.frame // 8) % 2 else (C.ORANGE if hp_low else C.LIME))
    pyxel.text(116, y, f"{int(math.ceil(p.hp))}/{int(p.max_hp)}", C.WHITE)
    w = p.weapon
    pyxel.text(8, y + 10, "HT", C.ORANGE)
    heat_col = C.RED if w.overheated and (world.frame // 4) % 2 else C.ORANGE
    gfx.bar(20, y + 10, 90, 5, w.heat / max(1e-6, w.max_heat), heat_col)
    if w.overheated:
        pyxel.text(116, y + 10, "HOT!", C.RED if (world.frame // 4) % 2 else C.YELLOW)
    # Waffen-Icon: farbiges Kästchen mit Kennbuchstaben (falls die Waffe sie liefert)
    wcol = int(getattr(w, "color", C.LIGHT_BLUE))
    letter = str(getattr(w, "letter", "") or "")[:1].upper()
    tx = 8
    if letter:
        pyxel.rect(8, y + 19, 9, 9, wcol)
        pyxel.rectb(8, y + 19, 9, 9, C.WHITE)
        pyxel.text(11, y + 21, letter, C.BLACK)
        tx = 21
    name = str(getattr(w, "name", "")).upper()
    pyxel.text(tx, y + 21, name, wcol if letter else C.LIGHT_BLUE)
    level = int(getattr(w, "level", 1))
    for i in range(max(level, 1)):
        pyxel.rect(tx + len(name) * 4 + 4 + i * 5, y + 22, 3, 3, C.YELLOW)
    # Overdrive: Restzeit als Balken über der Hitzeleiste, Hitze ruht solange
    overdrive = int(getattr(p, "overdrive", 0) or 0)
    if overdrive > 0:
        col = (C.YELLOW, C.WHITE, C.ORANGE)[(world.frame // 3) % 3]
        pyxel.rect(20, y + 10, max(1, int(90 * min(1.0, overdrive / OVERDRIVE_FRAMES))), 5, col)
        pyxel.text(116, y + 10, "OVR", col)

    # Unten rechts: Raketen, Bomben, Schild
    rx = C.WIDTH - 98
    _panel(rx - 6, y - 4, 100, 34)
    _icon_row(rx, y - 1, p.rockets, icon_rocket, 7, 8)
    _icon_row(rx, y + 10, p.bombs, icon_bomb, 9, 6)
    if p.shield:
        _icon_row(rx, y + 21, p.shield, icon_shield, 9, 6)
    elif not p.rockets and not p.bombs:
        pyxel.text(rx, y + 10, "EMPTY", C.GRAY)

    if state is not None:
        draw_banner(state.banner, world.frame)


def _draw_score(world, score: int, best: int) -> None:  # pragma: no cover (Grafik)
    pyxel.text(8, 6, "SCORE", C.GRAY)
    big_text(8 + 1, 13 + 1, f"{score:07d}", C.NAVY, 2)
    big_text(8, 13, f"{score:07d}", C.WHITE, 2)
    hi = max(best, world.score)
    pyxel.text(70, 6, f"HI {hi:07d}", C.YELLOW if world.score >= best > 0 else C.GRAY)
    if world.combo >= 2:
        col = C.YELLOW if world.multiplier > 1 else C.WHITE
        gfx.text_shadow(8, 28, f"x{world.multiplier}  COMBO {world.combo}", col)
        ratio = world.combo_timer / max(1, C.COMBO_TIMEOUT)
        pyxel.rect(8, 36, 60, 2, C.NAVY)
        pyxel.rect(8, 36, max(1, int(60 * ratio)), 2, C.RED if ratio < 0.3 else col)


def draw_banner(b: Optional[Banner], frame: int) -> None:  # pragma: no cover (Grafik)
    if b is None:
        return
    if b.kind == "stage":
        off = b.slide() * C.WIDTH
        cy = 130
        pyxel.dither(0.7)
        pyxel.rect(off, cy - 8, C.WIDTH, 52, C.NAVY)
        pyxel.dither(1.0)
        pyxel.line(off, cy - 8, off + C.WIDTH, cy - 8, C.LIGHT_BLUE)
        pyxel.line(-off, cy + 43, -off + C.WIDTH, cy + 43, C.LIGHT_BLUE)
        big_text_center(cy, b.title, C.WHITE, 4, x=C.WIDTH / 2 + off)
        if b.sub:
            gfx.text_center(cy + 30, b.sub, C.YELLOW, x=C.WIDTH / 2 - off)
    elif b.kind == "warning":
        on = (b.t // 6) % 2 == 0
        for yy in (110, 170):
            pyxel.rect(0, yy, C.WIDTH, 10, C.RED if on else C.BLACK)
            for i in range(-1, C.WIDTH // 16 + 2):
                x0 = i * 16 + (b.t * 2) % 16
                pyxel.tri(x0, yy, x0 + 8, yy, x0, yy + 10, C.YELLOW if on else C.RED)
        big_text_center(128, b.title, C.RED if on else C.YELLOW, 5, shadow=C.BLACK)
        if b.sub:
            gfx.text_center(184, b.sub + " APPROACHING", C.ORANGE)
    elif b.kind == "clear":
        rise = b.slide(12) * 60
        col = (C.YELLOW, C.ORANGE, C.WHITE, C.LIME)[(b.t // 3) % 4]
        big_text_center(140 + rise, b.title, col, 4)
        if b.sub:
            gfx.text_center(174 + rise, b.sub, C.WHITE)
    elif b.kind == "phase":
        if (b.t // 4) % 2 == 0:
            big_text_center(40, b.title, C.ORANGE, 2)
    elif b.kind == "synergy":
        # Schmales Band oberhalb der Stage-Banner, fährt von links ein und nach rechts aus
        off = b.slide(10) * C.WIDTH
        cy = 70
        pyxel.dither(0.6)
        pyxel.rect(off, cy - 6, C.WIDTH, 34, C.PURPLE)
        pyxel.dither(1.0)
        pyxel.line(off, cy - 6, off + C.WIDTH, cy - 6, C.PINK)
        pyxel.line(off, cy + 27, off + C.WIDTH, cy + 27, C.PINK)
        col = (C.CYAN, C.WHITE, C.LIGHT_BLUE, C.WHITE)[(b.t // 3) % 4] if b.t < 30 else C.CYAN
        big_text_center(cy, b.title, col, 3, x=C.WIDTH / 2 + off)
        if b.sub:
            gfx.text_center(cy + 20, b.sub, C.YELLOW, x=C.WIDTH / 2 + off)
