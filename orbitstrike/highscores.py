"""Highscore-Tabelle und Arcade-Namenseingabe. Reine Logik ohne Pyxel, gut testbar."""
from __future__ import annotations

import datetime
from dataclasses import asdict, dataclass, field
from typing import Any, List, Optional

from . import storage

FILENAME = "highscores.json"
MAX_ENTRIES = 10
NAME_LEN = 3
ALPHABET = "ABCDEFGHIJKLMNOPQRSTUVWXYZ0123456789 "


def clean_name(name: Any) -> str:
    """Name auf genau 3 erlaubte Zeichen bringen (Großbuchstaben, Ziffern, Leerzeichen)."""
    text = str(name).upper() if name is not None else ""
    chars = [c if c in ALPHABET else " " for c in text[:NAME_LEN]]
    while len(chars) < NAME_LEN:
        chars.append(" ")
    result = "".join(chars)
    return result if result.strip() else "???"


@dataclass
class Entry:
    name: str
    score: int
    stage: int = 1
    date: str = field(default_factory=lambda: datetime.date.today().isoformat())

    @classmethod
    def from_dict(cls, data: Any) -> Optional["Entry"]:
        """Ein Eintrag aus JSON; None bei unbrauchbaren Daten."""
        if not isinstance(data, dict):
            return None
        score = data.get("score")
        if isinstance(score, bool) or not isinstance(score, (int, float)) or score < 0:
            return None
        stage = data.get("stage", 1)
        if isinstance(stage, bool) or not isinstance(stage, (int, float)) or stage < 1:
            stage = 1
        date = data.get("date")
        return cls(
            name=clean_name(data.get("name")),
            score=int(score),
            stage=int(stage),
            date=date if isinstance(date, str) else "",
        )


class HighscoreTable:
    def __init__(self, entries: Optional[List[Entry]] = None) -> None:
        self.entries: List[Entry] = []
        for e in entries or []:
            self._insert_sorted(e)
        del self.entries[MAX_ENTRIES:]

    # ------------------------------------------------------------------ Logik

    def _insert_sorted(self, entry: Entry) -> int:
        # Bei Gleichstand bleibt der ältere Eintrag vorn
        i = 0
        while i < len(self.entries) and self.entries[i].score >= entry.score:
            i += 1
        self.entries.insert(i, entry)
        return i

    def qualifies(self, score: int) -> bool:
        if score <= 0:
            return False
        if len(self.entries) < MAX_ENTRIES:
            return True
        return score > self.entries[-1].score

    def rank_for(self, score: int) -> Optional[int]:
        """Platz (0-basiert), den ein Score bekäme, oder None."""
        if not self.qualifies(score):
            return None
        return sum(1 for e in self.entries if e.score >= score)

    def insert(self, entry: Entry) -> Optional[int]:
        """Fügt ein und liefert den Platz (0-basiert) oder None, wenn es nicht reicht."""
        if not self.qualifies(entry.score):
            return None
        entry.name = clean_name(entry.name)
        i = self._insert_sorted(entry)
        del self.entries[MAX_ENTRIES:]
        return i

    @property
    def best(self) -> int:
        return self.entries[0].score if self.entries else 0

    # ------------------------------------------------------------------ Persistenz

    def to_list(self) -> list:
        return [asdict(e) for e in self.entries]

    @classmethod
    def from_data(cls, data: Any) -> "HighscoreTable":
        if isinstance(data, dict):  # auch {"entries": [...]} akzeptieren
            data = data.get("entries")
        if not isinstance(data, list):
            return cls()
        return cls([e for e in (Entry.from_dict(d) for d in data) if e is not None])


def load() -> HighscoreTable:
    return HighscoreTable.from_data(storage.load_json(FILENAME, []))


def save(table: HighscoreTable) -> None:
    storage.save_json(FILENAME, table.to_list())


class NameEntry:
    """Arcade-Namenseingabe: Hoch/Runter wählt Zeichen, Links/Rechts den Platz, Tippen setzt direkt."""

    def __init__(self, initial: str = "AAA") -> None:
        self.chars = list(clean_name(initial).replace("?", "A"))
        self.cursor = 0
        self.done = False

    @property
    def name(self) -> str:
        return clean_name("".join(self.chars))

    def _step(self, delta: int) -> None:
        c = self.chars[self.cursor]
        i = ALPHABET.index(c) if c in ALPHABET else 0
        self.chars[self.cursor] = ALPHABET[(i + delta) % len(ALPHABET)]

    def type_char(self, ch: str) -> None:
        ch = ch.upper()
        if ch not in ALPHABET:
            return
        self.chars[self.cursor] = ch
        self.cursor = min(NAME_LEN - 1, self.cursor + 1)

    def update(self, inp) -> None:
        if self.done:
            return
        text = getattr(inp, "text", "")
        if text:
            # Getippte Zeichen haben Vorrang; WASD sollen dann nicht zusätzlich als Richtung wirken
            for ch in text:
                self.type_char(ch)
        else:
            if inp.up:
                self._step(1)
            if inp.down:
                self._step(-1)
            if inp.left:
                self.cursor = max(0, self.cursor - 1)
            if inp.right:
                self.cursor = min(NAME_LEN - 1, self.cursor + 1)
        if inp.back:
            # Rücktaste: Zeichen löschen und zurückgehen
            if self.chars[self.cursor] == " " and self.cursor > 0:
                self.cursor -= 1
            self.chars[self.cursor] = " "
        elif inp.confirm:
            self.done = True
