"""Sound und Musik. Schnittstelle: setup(), handle_events(events), play_music(name), stop_music()."""
from __future__ import annotations


def setup() -> None:
    """Sounds und Musik in Pyxel registrieren. Wird einmal nach pyxel.init aufgerufen."""


def handle_events(events: list[tuple[str, dict]]) -> None:
    """Spielereignisse (World.events) in Soundeffekte übersetzen."""


def play_music(name: str) -> None:
    pass


def stop_music() -> None:
    pass
