"""Tagesrun: Seed aus dem Datum, festes Schiff je Tag, Bedrohung 3, eigene Bestenliste.

daily.json hat die Form {"YYYYMMDD": [eintrag, ...]}; jeder Eintrag ist ein Dict mit mindestens
"score" (Zahl), absteigend sortiert, höchstens MAX_ENTRIES je Tag und MAX_DAYS Tage.
Der Tagesrun ist auch mit noch gesperrtem Schiff spielbar, damit alle denselben Run bekommen.
"""
from __future__ import annotations

import copy
import datetime
from typing import Any, Dict, List, Optional

from .. import storage
from .ships import SHIP_IDS, new_run
from .state import RunState

DAILY_FILE = "daily.json"
DAILY_THREAT = 3
MAX_ENTRIES = 10
MAX_DAYS = 30


def daily_seed(d: datetime.date) -> int:
    return int(d.strftime("%Y%m%d"))


def daily_ship(d: datetime.date) -> str:
    """Rotiert über alle Schiffe nach Tag im Jahr; der 1. Januar gehört dem ersten Schiff."""
    return SHIP_IDS[(d.timetuple().tm_yday - 1) % len(SHIP_IDS)]


def new_daily_run(d: datetime.date) -> RunState:
    return new_run(daily_seed(d), daily_ship(d), DAILY_THREAT, daily=True)


def _valid_entry(entry: Any) -> bool:
    score = entry.get("score") if isinstance(entry, dict) else None
    return isinstance(score, (int, float)) and not isinstance(score, bool)


def load_daily() -> Dict[str, List[dict]]:
    """Bestenliste laden; Unbrauchbares wird still verworfen."""
    data = storage.load_json(DAILY_FILE, None)
    if not isinstance(data, dict):
        return {}
    board: Dict[str, List[dict]] = {}
    for day, entries in data.items():
        if not (isinstance(day, str) and day.isdigit() and isinstance(entries, list)):
            continue
        clean = [e for e in entries if _valid_entry(e)]
        clean.sort(key=lambda e: e["score"], reverse=True)
        board[day] = clean[:MAX_ENTRIES]
    return board


def record_daily(score_data: Any) -> Optional[int]:
    """Ergebnis eintragen. score_data braucht "seed" (int, YYYYMMDD) und "score" (Zahl).

    Gibt den Platz (0 = bester) zurück oder None, wenn das Ergebnis nicht in die Liste kommt
    oder die Daten unbrauchbar sind.
    """
    seed = score_data.get("seed") if isinstance(score_data, dict) else None
    if not (isinstance(seed, int) and not isinstance(seed, bool)) or not _valid_entry(score_data):
        return None
    if score_data["score"] < 0:
        return None
    entry = copy.deepcopy(score_data)
    board = load_daily()
    day = str(seed)
    entries = board.setdefault(day, [])
    rank = next((i for i, e in enumerate(entries) if entry["score"] > e["score"]), len(entries))
    if rank >= MAX_ENTRIES:
        return None
    entries.insert(rank, entry)
    del entries[MAX_ENTRIES:]
    # Nur die jüngsten Tage behalten (Schlüssel YYYYMMDD sortieren sich wie Daten)
    for old in sorted(board, key=int)[:-MAX_DAYS]:
        del board[old]
    storage.save_json(DAILY_FILE, board)
    return rank if day in board else None
