"""Eingabe-Abstraktion: die Spiellogik sieht nur InputState, nie Pyxel direkt."""
from __future__ import annotations

from dataclasses import dataclass


@dataclass
class InputState:
    # Zielposition der Maus (None, wenn die Maus nicht benutzt wird)
    mouse_x: float | None = None
    mouse_y: float | None = None
    # Bewegung per Tastatur/Gamepad, jeweils -1..1
    move_x: float = 0.0
    move_y: float = 0.0
    fire: bool = False        # gehalten: Standardwaffe
    rocket: bool = False      # gedrückt (Flanke): Rakete
    bomb: bool = False        # gedrückt (Flanke): Bombe
    pause: bool = False       # gedrückt (Flanke)
    confirm: bool = False     # gedrückt (Flanke), Menüs
    back: bool = False        # gedrückt (Flanke), Menüs
    up: bool = False          # gedrückt (Flanke), Menüs
    down: bool = False        # gedrückt (Flanke), Menüs
    left: bool = False        # gedrückt (Flanke), Menüs
    right: bool = False       # gedrückt (Flanke), Menüs
    click: bool = False       # linke Maustaste gedrückt (Flanke), für Menüs mit Hover
    text: str = ""            # in diesem Frame getippte Buchstaben und Ziffern (Namenseingabe)


class PyxelInput:
    """Liest Maus, Tastatur und Gamepad. Schaltet automatisch zwischen Maus und Tasten um."""

    def __init__(self) -> None:
        self.use_mouse = True
        self._last_mouse = (None, None)
        self._text_keys: list = []

    def read(self) -> InputState:
        import pyxel

        btn, btnp = pyxel.btn, pyxel.btnp
        mx, my = pyxel.mouse_x, pyxel.mouse_y
        if (mx, my) != self._last_mouse and self._last_mouse != (None, None):
            self.use_mouse = True
        self._last_mouse = (mx, my)

        move_x = (btn(pyxel.KEY_RIGHT) or btn(pyxel.KEY_D) or btn(pyxel.GAMEPAD1_BUTTON_DPAD_RIGHT)) - (
            btn(pyxel.KEY_LEFT) or btn(pyxel.KEY_A) or btn(pyxel.GAMEPAD1_BUTTON_DPAD_LEFT)
        )
        move_y = (btn(pyxel.KEY_DOWN) or btn(pyxel.KEY_S) or btn(pyxel.GAMEPAD1_BUTTON_DPAD_DOWN)) - (
            btn(pyxel.KEY_UP) or btn(pyxel.KEY_W) or btn(pyxel.GAMEPAD1_BUTTON_DPAD_UP)
        )
        if move_x or move_y:
            self.use_mouse = False

        def edge(*keys: int) -> bool:
            return any(btnp(k) for k in keys)

        def menu_edge(*keys: int) -> bool:
            return any(btnp(k, 12, 4) for k in keys)

        if not self._text_keys:
            chars = "ABCDEFGHIJKLMNOPQRSTUVWXYZ0123456789"
            self._text_keys = [(ch, getattr(pyxel, "KEY_" + ch)) for ch in chars if hasattr(pyxel, "KEY_" + ch)]
        text = "".join(ch for ch, key in self._text_keys if btnp(key))

        return InputState(
            mouse_x=mx if self.use_mouse else None,
            mouse_y=my if self.use_mouse else None,
            move_x=float(move_x),
            move_y=float(move_y),
            fire=bool(btn(pyxel.MOUSE_BUTTON_LEFT) or btn(pyxel.KEY_SPACE) or btn(pyxel.GAMEPAD1_BUTTON_A)),
            rocket=edge(pyxel.MOUSE_BUTTON_RIGHT, pyxel.KEY_E, pyxel.KEY_SHIFT, pyxel.GAMEPAD1_BUTTON_B),
            bomb=edge(pyxel.MOUSE_BUTTON_MIDDLE, pyxel.KEY_Q, pyxel.GAMEPAD1_BUTTON_X),
            pause=edge(pyxel.KEY_P, pyxel.KEY_ESCAPE, pyxel.GAMEPAD1_BUTTON_START),
            confirm=edge(pyxel.KEY_RETURN, pyxel.KEY_SPACE, pyxel.MOUSE_BUTTON_LEFT, pyxel.GAMEPAD1_BUTTON_A),
            back=edge(pyxel.KEY_ESCAPE, pyxel.KEY_BACKSPACE, pyxel.GAMEPAD1_BUTTON_B),
            up=menu_edge(pyxel.KEY_UP, pyxel.KEY_W, pyxel.GAMEPAD1_BUTTON_DPAD_UP),
            down=menu_edge(pyxel.KEY_DOWN, pyxel.KEY_S, pyxel.GAMEPAD1_BUTTON_DPAD_DOWN),
            left=menu_edge(pyxel.KEY_LEFT, pyxel.KEY_A, pyxel.GAMEPAD1_BUTTON_DPAD_LEFT),
            right=menu_edge(pyxel.KEY_RIGHT, pyxel.KEY_D, pyxel.GAMEPAD1_BUTTON_DPAD_RIGHT),
            click=edge(pyxel.MOUSE_BUTTON_LEFT),
            text=text,
        )
