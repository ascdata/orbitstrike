"""Einstellungen: Laden, Speichern, Standardwerte. Reine Logik ohne Pyxel."""
from __future__ import annotations

from dataclasses import asdict, dataclass
from typing import Any

from . import config as C
from . import storage

FILENAME = "settings.json"

DIFFICULTIES = ("easy", "normal", "hard")
# Multiplikator für world.difficulty: andere Module dürfen ihn z. B. auf Gegnertempo anwenden
DIFFICULTY_FACTOR = {"easy": 0.75, "normal": 1.0, "hard": 1.35}
# Lebenspunkte des Spielers je Schwierigkeit
DIFFICULTY_HP = {"easy": 14, "normal": C.PLAYER_MAX_HP, "hard": 7}


@dataclass
class Settings:
    music: bool = True
    sfx: bool = True
    screenshake: bool = True
    difficulty: str = "normal"
    fullscreen: bool = False
    damage_numbers: bool = True   # Schadenszahlen der Saft-Schicht (nur im Run, juice.py)

    @property
    def difficulty_factor(self) -> float:
        return DIFFICULTY_FACTOR.get(self.difficulty, 1.0)

    @property
    def player_hp(self) -> int:
        return DIFFICULTY_HP.get(self.difficulty, C.PLAYER_MAX_HP)

    def cycle_difficulty(self, step: int = 1) -> None:
        i = DIFFICULTIES.index(self.difficulty) if self.difficulty in DIFFICULTIES else 1
        self.difficulty = DIFFICULTIES[(i + step) % len(DIFFICULTIES)]

    def to_dict(self) -> dict:
        return asdict(self)

    @classmethod
    def from_dict(cls, data: Any) -> "Settings":
        """Baut Settings aus beliebigen Daten; Unbekanntes oder Kaputtes fällt auf Standardwerte zurück."""
        s = cls()
        if not isinstance(data, dict):
            return s
        for key in ("music", "sfx", "screenshake", "fullscreen", "damage_numbers"):
            value = data.get(key)
            if isinstance(value, bool):
                setattr(s, key, value)
        diff = data.get("difficulty")
        if isinstance(diff, str) and diff.lower() in DIFFICULTIES:
            s.difficulty = diff.lower()
        return s


def load() -> Settings:
    return Settings.from_dict(storage.load_json(FILENAME, None))


def save(settings: Settings) -> None:
    storage.save_json(FILENAME, settings.to_dict())


def apply_to_world(settings: Settings, world) -> None:
    """Überträgt die spielrelevanten Einstellungen auf eine frische Partie."""
    world.difficulty = settings.difficulty_factor
    world.screenshake = settings.screenshake
    p = world.player
    p.max_hp = float(settings.player_hp)
    p.hp = p.max_hp
