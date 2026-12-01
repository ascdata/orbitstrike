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
from .codex import CodexScene
from .confirm import ConfirmScene
from .dock import DockScene
from .draft import DraftScene
from .event import EventScene
from .gameover import GameOverScene
from .hangar import HangarScene, UnlockScene
from .help import HELP_LINES, HELP_TIPS, HelpScene
from .highscore import HighscoreScene, draw_table
from .map import MapScene
from .play import DemoPilot, PlayScene
from .run_play import RunPlayScene
from .run_summary import RunSummaryScene
from .settings_scene import SettingsScene
from .shop import ShopScene
from .title import TitleScene

__all__ = [
    "ATTRACT_DELAY", "DEMO_LENGTH", "HELP_LINES", "HELP_TIPS", "CodexScene", "ConfirmScene", "DemoPilot",
    "DockScene", "DraftScene", "EventScene", "GameOverScene", "HangarScene", "HelpScene", "HighscoreScene",
    "MapScene", "Menu", "PlayScene", "RunPlayScene", "RunSummaryScene", "Scene", "SettingsScene", "ShopScene",
    "TitleScene", "UnlockScene", "_StarScene", "any_input", "big_text_center", "draw_logo", "draw_table",
    "format_time",
]
