"""Sound und Musik, komplett im Code definiert (kein .pyxres).

Schnittstelle:
    setup()                       einmal nach pyxel.init
    handle_events(events)         jeden Spielframe mit World.events aufrufen
    play_music(name)              title, stage, boss, gameover, map, shop (boss_fast setzt boss_phase selbst)
    play_sfx(name)                Effekt direkt, z. B. draft_open, buy, scrap aus den Run-Szenen
    stop_music()
    set_enabled(music, sfx)       Schalter aus dem Settings-Menü
    set_volume(music, sfx)        Lautstärke 0.0 bis 1.0 je Gruppe

Musik läuft auf den Kanälen 0 bis 2, Soundeffekte nur auf Kanal 3.
Ohne setup() (headless Tests) werden nur interne Zustände geführt.
Die Zeit für Jingles und Effekt-Prioritäten zählt in Frames, die
handle_events() weiterschaltet (ein Aufruf entspricht einem Frame).
"""
from __future__ import annotations

import os

from typing import Dict, List, Optional, Tuple

# ---------------------------------------------------------------- Konstanten

MUSIC_CHANNELS = (0, 1, 2)
SFX_CHANNEL = 3
FPS = 30
TICKS_PER_SEC = 120  # Pyxel: speed = Ticks pro Note, 120 Ticks je Sekunde

# Gleich wichtige Effekte dürfen sich erst nach so vielen Frames ablösen
MIN_SAME_PRIO_FRAMES = 3

# Musikstücke, die während eines Jingles nur vorgemerkt und danach gestartet werden
_DEFERRABLE = ("stage", "boss", "boss_fast")

# ---------------------------------------------------------------- Notenhilfen


def _track(src: str, tone: str, vol: int, eff: str = "n") -> Tuple[str, str, str, str]:
    """Baut eine Spur aus Tokens.

    Token: Note wie "a3" oder "c#4", "r" für Pause, "-" hält die vorige Note.
    Suffix "~" Vibrato (wird beim Halten übernommen), "!" Ausklingen,
    "^" Gleiten von der vorigen Note.
    """
    notes: List[str] = []
    effs: List[str] = []
    prev, prev_eff = "r", eff
    for tok in src.split():
        if tok == "-":
            n = prev
            e = prev_eff if prev_eff == "v" else eff
        else:
            e = eff
            if tok[-1] in "~!^":
                e = {"~": "v", "!": "f", "^": "s"}[tok[-1]]
                tok = tok[:-1]
            n = tok
        notes.append(n)
        effs.append(e)
        prev, prev_eff = n, e
    return " ".join(notes), tone, str(vol), "".join(effs)


def _chords(chords: List[str], pattern: str, octaves: Dict[str, int]) -> str:
    """Ein Takt je Akkord der Form "Grundton/Ton1/Ton2/Ton3".

    pattern: L/H = Grundton in tiefer/hoher Oktave, 1/2/3 = Akkordtöne,
    . = Pause, - = halten.
    """
    out: List[str] = []
    for chord in chords:
        tones = chord.split("/")
        for ch in pattern:
            if ch == ".":
                out.append("r")
            elif ch == "-":
                out.append("-")
            elif ch in "LH":
                out.append(f"{tones[0]}{octaves[ch]}")
            else:
                out.append(tones[int(ch)])
    return " ".join(out)


# Schlagzeug auf dem Rauschkanal: Zeichen -> (Note, Lautstärke)
_DRUMS = {"K": ("c1", 7), "S": ("f2", 5), "H": ("c4", 2), "h": ("c4", 1), "C": ("g3", 4)}


def _drums(pattern: str) -> Tuple[str, str, str, str]:
    notes, vols = [], []
    for ch in pattern:
        if ch == ".":
            notes.append("r")
            vols.append("0")
        else:
            n, v = _DRUMS[ch]
            notes.append(n)
            vols.append(str(v))
    return " ".join(notes), "n", "".join(vols), "f"


# ---------------------------------------------------------------- Kompositionen
# Jede Spur besteht aus Takten zu 16 Schritten (Sechzehntel).

# Titel: d-Moll, ruhig und weit, Melodie mit Vibrato auf langen Tönen
_TITLE_MEL = (
    "d4~ - - - a3 - - - f3 - a3 - d4 - e4 - "
    "f4~ - - - e4 - d4 - a#3~ - - - d4 - - - "
    "c4~ - - - a3 - c4 - f4~ - - - e4 - c4 - "
    "e4~ - - - d4 - c4 - g3~ - - - - - - - "
    "a4~ - - - g4 - f4 - e4 - f4 - d4~ - - - "
    "d4 - f4 - a#4~ - a4 - f4~ - - - d4 - - - "
    "e4 - g4 - c4 - e4 - g4~ - - - f4 - e4 - "
    "c#4~ - - - e4 - - - a3~ - - - - - - - "
)
_TITLE_CHORDS = ["d/d3/f3/a3", "a#/a#2/d3/f3", "f/f3/a3/c4", "c/e3/g3/c4",
                 "d/d3/f3/a3", "a#/a#2/d3/f3", "c/e3/g3/c4", "a/c#3/e3/a3"]
_TITLE_BASS = _chords(_TITLE_CHORDS, "L-------H---L---", {"L": 1, "H": 2})
_TITLE_ARP = _chords(_TITLE_CHORDS, "1232123212321232", {"L": 2, "H": 3})

# Stage: a-Moll, treibend, Am F C G | Am F G E
_STAGE_MEL = (
    "a3 - e3 a3 c4 - b3 a3 e4 - d4 c4 b3 - a3 - "
    "c4 - a3 c4 f4 - e4 c4 a3 - c4 - f3 - a3 - "
    "g3 - c4 e4 g4 - e4 c4 d4 - e4 - g3 - c4 - "
    "b3 - d4 - g4 - d4 b3 a3 - b3 - d4 - e4 - "
    "e4 - e4 - a4 - g4 e4 d4 - c4 - b3 - c4 - "
    "f4 - e4 - c4 - a3 c4 f4 - g4 - a4~ - - - "
    "g4 - f4 - d4 - b3 d4 g4 - f4 - d4 - b3 - "
    "g#3 - b3 - e4 - g#4 - b4 - - - e4~ - - - "
)
_STAGE_ROOTS = ["a", "f", "c", "g", "a", "f", "g", "e"]
_STAGE_BASS = _chords(_STAGE_ROOTS, "L.LHL.LHL.LHL.HL", {"L": 1, "H": 2})
_STAGE_DRUMS = "K.h.S.h.KKh.S.hH" * 7 + "K.h.S.h.KSKSSSSS"

# Boss: e-phrygisch, schneller, Tritonus und Halbtonreibungen
_BOSS_MEL = (
    "e3 - - g3 - - f3 - e3 - - - b3 - a#3 - "
    "f3 - - a3 - - g3 - f3 - - - c4 - b3 - "
    "e4 - d4 - c4 - b3 - c4 - b3 - a#3 - b3 - "
    "a#3 - - - e4 - - - a#3 - - - e3 - - - "
    "e4 - - e4 - - g4 - f4 - e4 - d4 - e4 - "
    "f4 - - f4 - - a4 - g4 - f4 - e4 - f4 - "
    "g4 - f4 - e4 - d4 - e4 - f4 - g4 - a#4 - "
    "b4~ - - - - - - - a#4 - g4 - f#4 - e4 - "
)
_BOSS_ROOTS = ["e", "f", "e", "a#", "e", "f", "g", "f#"]
_BOSS_BASS = _chords(_BOSS_ROOTS, "LLHLLLHLLLHLLHLH", {"L": 1, "H": 2})
_BOSS_DRUMS = "K.HKS.HKK.HKS.SH" * 7 + "K.HKS.SKSSSSCSSS"

# Game Over: absteigend, endet auf a-Moll, läuft nicht in Schleife
_OVER_MEL = "e4 - - d4 - - c4 - - b3 - - a3 - g#3 - a3~ - - - - - - - - - - - r r r r"
_OVER_HARM = "c4 - - b3 - - a3 - - f3 - - e3 - d3 - e3~ - - - - - - - - - - - r r r r"
_OVER_BASS = "a1 - - - - - - - e1 - - - - - - - a1 - - - - - - - - - - - r r r r"

# Stage geschafft: kurze Fanfare in C-Dur
_CLEAR_MEL = "c4 r c4 r c4 - g3 - c4 - e4 - g4 - - - a4 - g4 - f4 - d4 - e4~ - - - - - r r"
_CLEAR_HARM = "e3 r e3 r e3 - d3 - e3 - g3 - c4 - - - c4 - - - b3 - - - g3~ - - - - - r r"
_CLEAR_BASS = "c2 r c2 r c2 - g1 - c2 - - - c2 - - - f1 - - - g1 - - - c2 - - - - - r r"

# Boss-Warnung: Sirene mit Gleiteffekt, darunter ein Alarmpuls
_WARN_SIREN = "a2 d4^ a2^ d4^ a2^ d4^ a2^ d4^ a2^ d4^ a2^ d4^ a2^ d4^ a2^ d4^"
_WARN_LOW = "a1 d3^ a1^ d3^ a1^ d3^ a1^ d3^ a1^ d3^ a1^ d3^ a1^ d3^ a1^ d3^"
_WARN_PULSE = "K...K...K...K...K...K...K...KKKK"

# Sternenkarte: C-Dur, ruhig und schwebend, lange Töne mit Vibrato
_MAP_MEL = (
    "c4~ - - - - - g3 - a3~ - - - - - - - "
    "f3~ - - - a3 - c4 - e4~ - - - - - - - "
    "d4~ - - - - - c4 - a3~ - - - g3 - - - "
    "e3~ - - - g3 - - - c4~ - - - - - - - "
)
_MAP_CHORDS = ["c/e3/g3/c4", "f/f3/a3/c4", "d/d3/f3/a3", "c/e3/g3/c4"]
_MAP_BASS = _chords(_MAP_CHORDS, "L-------H-------", {"L": 1, "H": 2})
_MAP_ARP = _chords(_MAP_CHORDS, "1.2.3.2.1.2.3.2.", {"L": 2, "H": 3})

# Shop: G-Dur, locker hüpfend, leises Schlagzeug
_SHOP_MEL = (
    "g3 - b3 - d4 - b3 - c4 - b3 - a3 - g3 - "
    "e3 - g3 - b3 - g3 - a3 - g3 - e3 - - - "
    "c4 - e4 - g4 - e4 - d4 - c4 - b3 - a3 - "
    "d4 - - - c4 - b3 - a3 - - - d3 - - - "
)
_SHOP_CHORDS = ["g/g3/b3/d4", "e/e3/g3/b3", "c/e3/g3/c4", "d/d3/f#3/a3"]
_SHOP_BASS = _chords(_SHOP_CHORDS, "L...H...L...H.L.", {"L": 1, "H": 2})
_SHOP_DRUMS = "K...h.h.S...h.hH" * 3 + "K...h.h.S...S.hH"

# Musik: Name -> (Index, loop, [(Spur, speed) je Kanal])
_SND_MUSIC_BASE = 0
_MUSIC_DEFS = {
    "title": (0, True, [
        (_track(_TITLE_MEL, "s", 4), 16),
        (_track(_TITLE_BASS, "t", 6), 16),
        (_track(_TITLE_ARP, "p", 2, "f"), 16),
    ]),
    "stage": (1, True, [
        (_track(_STAGE_MEL, "p", 4), 12),
        (_track(_STAGE_BASS, "t", 7, "f"), 12),
        (_drums(_STAGE_DRUMS), 12),
    ]),
    "boss": (2, True, [
        (_track(_BOSS_MEL, "s", 4), 9),
        (_track(_BOSS_BASS, "t", 7, "f"), 9),
        (_drums(_BOSS_DRUMS), 9),
    ]),
    # Gleiche Boss-Musik, schneller: ab der zweiten Bossphase
    "boss_fast": (6, True, [
        (_track(_BOSS_MEL, "s", 5), 7),
        (_track(_BOSS_BASS, "t", 7, "f"), 7),
        (_drums(_BOSS_DRUMS), 7),
    ]),
    "gameover": (3, False, [
        (_track(_OVER_MEL, "p", 5), 18),
        (_track(_OVER_BASS, "t", 7), 18),
        (_track(_OVER_HARM, "s", 3), 18),
    ]),
    "stage_clear": (4, False, [
        (_track(_CLEAR_MEL, "p", 5), 10),
        (_track(_CLEAR_BASS, "t", 7), 10),
        (_track(_CLEAR_HARM, "s", 3), 10),
    ]),
    "boss_warning": (5, False, [
        (_track(_WARN_SIREN, "s", 4), 15),
        (_track(_WARN_LOW, "t", 6), 15),
        (_drums(_WARN_PULSE), 15 // 2),
    ]),
    # Roguelike: Sternenkarte und Shop (Index 8 liegt über den 8 Standard-Musikplätzen, setup() legt ihn an)
    "map": (7, True, [
        (_track(_MAP_MEL, "s", 3), 20),
        (_track(_MAP_BASS, "t", 5), 20),
        (_track(_MAP_ARP, "p", 2, "f"), 20),
    ]),
    "shop": (8, True, [
        (_track(_SHOP_MEL, "p", 4), 14),
        (_track(_SHOP_BASS, "t", 6, "f"), 14),
        (_drums(_SHOP_DRUMS), 14),
    ]),
}
BACKGROUND_MUSIC = ("title", "stage", "boss", "boss_fast", "gameover", "map", "shop")
JINGLES = ("stage_clear", "boss_warning")


def _music_frames(name: str) -> int:
    """Länge eines Stücks in Frames (längste Spur)."""
    _, _, tracks = _MUSIC_DEFS[name]
    secs = max(len(t[0].split()) * speed / TICKS_PER_SEC for t, speed in tracks)
    return int(secs * FPS + 0.999)


# Soundeffekte: Name -> (Priorität, Noten, Klänge, Lautstärken, Effekte, speed)
_SFX_DEFS = {
    "shoot": (0, "b4 f4", "p", "2", "f", 2),
    "shoot_spread": (0, "g4 d4 a3", "p", "2", "f", 2),
    "shoot_laser": (0, "e4 f4 e4", "s", "1", "v", 2),
    "shoot_wave": (0, "c4 e4 c4", "t", "3", "s", 2),
    "shoot_swarm": (0, "a4 a3", "n", "2", "f", 2),
    "enemy_hit": (1, "g4 c4", "s", "2", "f", 2),
    "cooled": (1, "c3 g3", "t", "4", "nf", 4),
    "weapon_switch": (2, "c3 g3", "p", "4", "nf", 2),
    "weapon_upgrade": (3, "c3 g3 c4 g3 c4 g4", "p", "5", "nnnnnf", 3),
    "weapon_max": (3, "c3 e3 g3 c4 e4 g4 b4 b4", "s", "55666654", "nnnnnnvf", 3),
    "enemy_hit_boss": (1, "c2 a1", "s", "3", "f", 3),
    "rocket": (1, "c2 e2 g2 b2 d3 f3", "n", "443322", "n", 3),
    "explosion_small": (2, "f2 d2 c2 a1", "n", "6542", "f", 4),
    "overheat": (2, "c2 c#2 c2 c#2 c2 c#2", "s", "443322", "n", 4),
    "shield_hit": (2, "e4 b4 e4", "t", "5", "nvf", 4),
    "pickup": (2, "c3 e3 g3 c4 e4", "p", "5", "nnnnf", 3),
    "pickup_heal": (2, "g3 c4 e4 g4 c4 e4 g4", "t", "6", "nnnnnnv", 3),
    "stinger": (3, "e2 f2 e2 f2 a#2", "s", "5", "nnnnf", 6),
    "boss_phase": (4, "e1 a#1 e2 a#2 e3 a#3 e3 a#2", "sssnnnnn", "77776654", "ssssnnnf", 5),
    "explosion_big": (3, "a2 f2 d2 c2 a1 g1 f1 e1", "n", "77665432", "f", 6),
    "player_hit": (4, "a3 f3 c3 a2 f2", "ssnnn", "76654", "nnnnf", 4),
    "bomb": (4, "c3 b2 a2 g2 f2 e2 d2 c2 b1 a1 g1 f1", "n", "777665544321", "nnnnnnnnnnnf", 6),
    "boss_defeated": (5, "c3 e3 g3 c4 e4 g4 c4 e4 g4 b4 b4 b4", "p", "666666666543", "nnnnnnnnnvvf", 5),
    "player_dead": (5, "c4 a3 f3 d3 b2 g2 e2 c2 a1 f1 d1 c1", "ssssnnnnnnnn", "776655443321", "f", 7),
    # Roguelike: häufige Effekte kurz, leise und unwichtig, seltene Meldungen deutlich
    "crit": (2, "e4 b4 e4", "p", "445", "nnf", 2),
    "chain": (1, "c4 g3 c#4 g#3", "n", "4332", "nnnf", 2),
    "module_trigger": (1, "g3 d4", "t", "3", "nf", 2),
    "scrap": (2, "a3 e4", "p", "34", "nf", 2),
    "synergy": (3, "c3 e3 g3 c4 e4 g4 c4 g4", "s", "44555566", "nnnnnnvf", 4),
    "elite_spawn": (3, "a1 a#1 a1 a#1 e2 e2", "s", "566665", "nnnnvf", 5),
    "encounter_clear": (4, "c3 g3 c4 e4 g4 e4 g4 g4", "pppppppt", "55556665", "nnnnnnvf", 6),
    "draft_open": (2, "c3 g3 d4 a4 e4", "t", "44554", "nnnnf", 3),
    "buy": (2, "e4 b4 b4", "p", "554", "nnf", 3),
}
_SND_SFX_BASE = 28  # Musik belegt die Sounds 0 bis 26 (3 je Stück)

# Ab dieser Größe gilt eine Explosion als groß
BIG_EXPLOSION = 24


def _sfx_frames(name: str) -> int:
    _, notes, _, _, _, speed = _SFX_DEFS[name]
    return int(len(notes.split()) * speed / TICKS_PER_SEC * FPS + 0.999)


# ---------------------------------------------------------------- Abspiel-Backend


class _PyxelBackend:
    """Dünne Hülle um Pyxel, damit Tests eine Attrappe einsetzen können."""

    def play(self, ch: int, snd: int) -> None:
        import pyxel

        pyxel.play(ch, snd)

    def playm(self, msc: int, loop: bool) -> None:
        import pyxel

        pyxel.playm(msc, loop=loop)

    def stop(self, ch: int) -> None:
        import pyxel

        pyxel.stop(ch)

    def gain(self, ch: int, value: float) -> None:
        import pyxel

        pyxel.channels[ch].gain = value


# ---------------------------------------------------------------- Zustand

_ready = False
_backend: Optional[object] = None  # None: nichts abspielen, nur Zustand führen
_base_gain = 0.125

_music_on = True
_sfx_on = True
_music_vol = 1.0
_sfx_vol = 1.0

_music_slots: Optional[int] = None  # Musikplätze in Pyxel nach setup(); None: unbekannt, nicht prüfen

_frame = 0
_wanted: Optional[str] = None  # gewünschte Hintergrundmusik
_playing: Optional[str] = None  # was gerade auf den Musikkanälen läuft (auch Jingle)
_jingle: Optional[str] = None
_jingle_end = 0

_shoot_count = 0
_sfx_current: Optional[str] = None
_sfx_prio = -1
_sfx_start = 0
_sfx_until = 0


def reset() -> None:
    """Internen Zustand zurücksetzen (für Tests); Backend und Schalter bleiben."""
    global _frame, _wanted, _playing, _jingle, _jingle_end
    global _shoot_count, _sfx_current, _sfx_prio, _sfx_start, _sfx_until
    _frame = 0
    _wanted = _playing = _jingle = None
    _jingle_end = 0
    _shoot_count = 0
    _sfx_current = None
    _sfx_prio = -1
    _sfx_start = _sfx_until = 0


def setup() -> None:
    """Sounds und Musik in Pyxel registrieren. Wird einmal nach pyxel.init aufgerufen."""
    global _ready, _backend, _base_gain, _music_slots
    import pyxel

    _ensure_music_slots(pyxel)
    _music_slots = len(pyxel.musics)
    for name, (idx, _, tracks) in _MUSIC_DEFS.items():
        if idx >= len(pyxel.musics):
            continue  # Pyxel ohne erweiterbare Musikliste: Stück bleibt stumm
        seqs = []
        for ch, ((notes, tone, vol, eff), speed) in enumerate(tracks):
            snd = _SND_MUSIC_BASE + idx * 3 + ch
            pyxel.sounds[snd].set(notes, tone, vol, eff, speed)
            seqs.append([snd])
        pyxel.musics[idx].set(*seqs)
    for i, (name, (_, notes, tone, vol, eff, speed)) in enumerate(_SFX_DEFS.items()):
        pyxel.sounds[_SND_SFX_BASE + i].set(notes, tone, vol, eff, speed)
    try:
        _base_gain = pyxel.channels[0].gain
    except Exception:  # pragma: no cover
        _base_gain = 0.125
    _ready = True
    if os.environ.get("ORBITSTRIKE_MUTE", "").lower() in ("1", "true", "yes", "on"):
        # Stumm für Rauchtests und Skripte: Zustände weiterführen, aber nichts abspielen
        _backend = None
        return
    _backend = _PyxelBackend()
    _apply_volume()


def _ensure_music_slots(pyxel) -> None:
    """Musikliste von Pyxel bis zum höchsten Index verlängern (Pyxel hat 8 Plätze)."""
    need = max(idx for idx, _, _ in _MUSIC_DEFS.values()) + 1
    music_cls = getattr(pyxel, "Music", None)
    try:
        while len(pyxel.musics) < need and music_cls is not None:
            pyxel.musics.append(music_cls())
    except Exception:  # pragma: no cover
        pass


def _sfx_index(name: str) -> int:
    return _SND_SFX_BASE + list(_SFX_DEFS).index(name)


def _call(method: str, *args) -> None:
    if _backend is not None:
        getattr(_backend, method)(*args)


def _apply_volume() -> None:
    if _backend is None:
        return
    for ch in MUSIC_CHANNELS:
        _call("gain", ch, _base_gain * _music_vol)
    _call("gain", SFX_CHANNEL, _base_gain * _sfx_vol)


# ---------------------------------------------------------------- Musik


def _stop_music_channels() -> None:
    for ch in MUSIC_CHANNELS:
        _call("stop", ch)


def _start(name: str) -> None:
    """Stück sofort auf den Musikkanälen starten (ohne Prüfungen)."""
    global _playing
    idx, loop, _ = _MUSIC_DEFS[name]
    _stop_music_channels()
    # Pyxel ohne erweiterbare Musikliste: Stück wurde nicht registriert, still überspringen
    if _music_slots is None or idx < _music_slots:
        _call("playm", idx, loop)
    _playing = name


def play_music(name: str) -> None:
    """Hintergrundmusik wählen. Gleicher Name zweimal startet nicht neu.

    stage und boss warten auf das Ende eines laufenden Jingles, title und
    gameover unterbrechen ihn sofort.
    """
    global _wanted, _jingle
    if name not in BACKGROUND_MUSIC or name == _wanted:
        return
    _wanted = name
    if not _music_on:
        return
    if _jingle is not None:
        if name in _DEFERRABLE:
            return
        _jingle = None
    _start(name)


def stop_music() -> None:
    global _wanted, _playing, _jingle
    _wanted = _playing = _jingle = None
    _stop_music_channels()


def play_jingle(name: str) -> None:
    """Jingle auf den Musikkanälen spielen, danach läuft die gewünschte Musik weiter."""
    global _jingle, _jingle_end
    if name not in JINGLES or not _music_on:
        return
    _jingle = name
    _jingle_end = _frame + _music_frames(name)
    _start(name)


def _tick_music() -> None:
    global _jingle, _playing
    if _jingle is not None and _frame >= _jingle_end:
        _jingle = None
        _playing = None
        if _wanted is not None and _wanted != "gameover":
            _start(_wanted)


# ---------------------------------------------------------------- Effekte


def play_sfx(name: str) -> bool:
    """Effekt auf Kanal 3 spielen, falls die Priorität es erlaubt. Liefert True bei Erfolg."""
    global _sfx_current, _sfx_prio, _sfx_start, _sfx_until
    if not _sfx_on or name not in _SFX_DEFS:
        return False
    prio = _SFX_DEFS[name][0]
    if _frame < _sfx_until:
        if prio < _sfx_prio:
            return False
        if prio == _sfx_prio and _frame - _sfx_start < MIN_SAME_PRIO_FRAMES:
            return False
    _call("play", SFX_CHANNEL, _sfx_index(name))
    _sfx_current = name
    _sfx_prio = prio
    _sfx_start = _frame
    _sfx_until = _frame + _sfx_frames(name)
    return True


_HEAL_KINDS = ("heal", "life", "hp", "health", "shield")
# Roguelike-Ereignisse mit gleichnamigem Effekt. draft_open, buy und scrap sind keine World-Ereignisse,
# die Run-Szenen rufen dafür play_sfx(name). graze bleibt stumm, weil es auch im Arcade-Modus kommt.
_RUN_EVENT_SFX = ("crit", "chain", "module_trigger", "synergy", "elite_spawn", "encounter_clear")
_SHOOT_BY_WEAPON = {
    "blaster": "shoot",
    "spread": "shoot_spread",
    "laser": "shoot_laser",
    "wave": "shoot_wave",
    "swarm": "shoot_swarm",
}


def _sfx_for(name: str, data: dict) -> Optional[str]:
    """Ereignis auf einen Effektnamen abbilden; None heißt kein Effekt."""
    global _shoot_count
    if name == "shoot":
        # Nur jeder zweite Schuss klingt, damit Dauerfeuer nicht nervt
        _shoot_count += 1
        if _shoot_count % 2 == 0:
            return None
        weapon = str(data.get("weapon", "blaster")).lower()
        return _SHOOT_BY_WEAPON.get(weapon, "shoot")
    if name == "explosion":
        return "explosion_big" if data.get("size", 0) >= BIG_EXPLOSION else "explosion_small"
    if name == "enemy_hit":
        return "enemy_hit_boss" if data.get("boss") else "enemy_hit"
    if name == "pickup":
        kind = str(data.get("kind", "")).lower()
        if kind == "scrap":
            return "scrap"
        return "pickup_heal" if kind in _HEAL_KINDS else "pickup"
    if name == "stage_start":
        return "stinger"
    if name == "boss_phase":
        # Ab Phase 2 läuft die Boss-Musik schneller
        if _wanted == "boss":
            play_music("boss_fast")
        return "boss_phase"
    if name in ("overheat", "cooled", "rocket", "bomb", "boss_defeated", "player_hit", "player_dead",
                "shield_hit", "weapon_upgrade", "weapon_switch", "weapon_max"):
        return name
    if name in _RUN_EVENT_SFX:
        return name
    return None


def handle_events(events: List[Tuple[str, dict]]) -> None:
    """Spielereignisse (World.events) in Klänge übersetzen. Ein Aufruf = ein Frame.

    Pro Frame spielt höchstens ein Effekt, und zwar der wichtigste.
    Unbekannte Ereignisse werden ignoriert.
    """
    global _frame
    _frame += 1
    _tick_music()
    best: Optional[str] = None
    for ev in events:
        try:
            name, data = ev
        except (TypeError, ValueError):
            continue
        data = data if isinstance(data, dict) else {}
        if name in JINGLES:
            play_jingle(name)
            continue
        sfx = _sfx_for(name, data)
        if sfx is not None and (best is None or _SFX_DEFS[sfx][0] > _SFX_DEFS[best][0]):
            best = sfx
    if best is not None:
        play_sfx(best)


# ---------------------------------------------------------------- Einstellungen


def set_enabled(music: bool, sfx: bool) -> None:
    """Musik und Effekte schalten. Musik aus stoppt sofort, Musik an startet das zuletzt gewünschte Stück."""
    global _music_on, _sfx_on, _jingle, _playing
    music, sfx = bool(music), bool(sfx)
    if _music_on and not music:
        _jingle = None
        _playing = None
        _stop_music_channels()
    _music_on_before = _music_on
    _music_on = music
    if music and not _music_on_before and _wanted is not None:
        _start(_wanted)
    if _sfx_on and not sfx:
        _call("stop", SFX_CHANNEL)
    _sfx_on = sfx


def set_volume(music: Optional[float] = None, sfx: Optional[float] = None) -> None:
    """Lautstärke je Gruppe von 0.0 bis 1.0 setzen; None lässt den Wert unverändert."""
    global _music_vol, _sfx_vol
    if music is not None:
        _music_vol = min(1.0, max(0.0, float(music)))
    if sfx is not None:
        _sfx_vol = min(1.0, max(0.0, float(sfx)))
    _apply_volume()


def is_enabled() -> Tuple[bool, bool]:
    return _music_on, _sfx_on


def get_volume() -> Tuple[float, float]:
    return _music_vol, _sfx_vol


def current_music() -> Optional[str]:
    """Was gerade auf den Musikkanälen läuft (auch ein Jingle)."""
    return _playing


def wanted_music() -> Optional[str]:
    return _wanted
