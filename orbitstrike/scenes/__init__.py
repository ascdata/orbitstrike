"""Szenen als Paket: je Szene ein Modul, damit spätere Erweiterungen getrennte Dateien besitzen.

Die bisherigen Namen bleiben über diesen Re-Export erreichbar
(from orbitstrike.scenes import TitleScene, PlayScene, ...).
"""
from __future__ import annotations

from .base import (
    ATTRACT_DELAY,
    DEMO_LENGTH,
    Menu,
    Scene,
    _StarScene,
    any_input,
    big_text_center,
    draw_logo,
    format_time,
)
from .gameover import GameOverScene
from .help import HELP_LINES, HELP_TIPS, HelpScene
from .highscore import HighscoreScene, draw_table
from .play import DemoPilot, PlayScene
from .settings_scene import SettingsScene
from .title import TitleScene

__all__ = [
    "ATTRACT_DELAY", "DEMO_LENGTH", "HELP_LINES", "HELP_TIPS", "DemoPilot", "GameOverScene", "HelpScene",
    "HighscoreScene", "Menu", "PlayScene", "Scene", "SettingsScene", "TitleScene", "_StarScene", "any_input",
    "big_text_center", "draw_logo", "draw_table", "format_time",
]
