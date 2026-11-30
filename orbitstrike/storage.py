"""Persistenz für Highscores und Einstellungen (JSON im Benutzerverzeichnis)."""
from __future__ import annotations

import json
import os
from pathlib import Path


def data_dir() -> Path:
    base = os.environ.get("ORBITSTRIKE_HOME")
    if base:
        return Path(base)
    xdg = os.environ.get("XDG_DATA_HOME")
    return (Path(xdg) if xdg else Path.home() / ".local" / "share") / "orbitstrike"


def load_json(name: str, default):
    try:
        with open(data_dir() / name, encoding="utf-8") as f:
            return json.load(f)
    except (OSError, ValueError):
        return default


def save_json(name: str, data) -> None:
    try:
        d = data_dir()
        d.mkdir(parents=True, exist_ok=True)
        tmp = d / (name + ".tmp")
        with open(tmp, "w", encoding="utf-8") as f:
            json.dump(data, f, indent=2)
        tmp.replace(d / name)
    except OSError:
        pass  # z. B. im Browser ohne Dateisystem: Spiel läuft trotzdem
