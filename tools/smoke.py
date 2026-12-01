"""Rauchtest mit echtem Pyxel-Fenster: ein Autopilot spielt N Frames, alle draw()-Pfade laufen mit.

Aufruf: python tools/smoke.py [frames] [screenshot.png]
Beendet sich selbst. Exit-Code != 0 bei Ausnahme.
"""
from __future__ import annotations

import math
import os
import sys
import tempfile
from pathlib import Path

# Nie echte Highscores oder Einstellungen schreiben
os.environ.setdefault("ORBITSTRIKE_HOME", tempfile.mkdtemp(prefix="orbitstrike-smoke-"))

# Rauchtest immer ohne Ton
os.environ.setdefault("ORBITSTRIKE_MUTE", "1")

# Nie ein sichtbares Fenster öffnen; Screenshots gehen trotzdem
os.environ.setdefault("SDL_VIDEODRIVER", "offscreen")

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

import pyxel  # noqa: E402

from orbitstrike.app import App  # noqa: E402
from orbitstrike.input import InputState  # noqa: E402
from orbitstrike.scenes import PlayScene  # noqa: E402

FRAMES = int(sys.argv[1]) if len(sys.argv) > 1 else 900
SHOT = sys.argv[2] if len(sys.argv) > 2 else None


class Bot:
    def __init__(self, app: App) -> None:
        self.app = app
        self.n = 0

    def read(self) -> InputState:
        self.n += 1
        t = self.n / 40
        scene = self.app.scene
        if not isinstance(scene, PlayScene):
            return InputState(confirm=self.n % 20 == 0)
        world = scene.world
        if self.n == 300:
            world.director.rush = True
            world.score += 200  # Boss erzwingen
        if self.n == 1000 and not world.game_over:
            # Game Over erzwingen, damit Namenseingabe und Highscore-Liste mitlaufen
            world.player.invuln = 0
            world.player.shield = 0
            world.damage_player(world.player.hp + 1)
        return InputState(
            mouse_x=240 + math.sin(t) * 180,
            mouse_y=280 + math.cos(t * 1.3) * 40,
            fire=True,
            rocket=self.n % 25 == 0,
            bomb=self.n % 400 == 0,
            pause=self.n in (500, 510),
        )


app = App()
app.input = Bot(app)  # type: ignore[assignment]
app.input.use_mouse = True  # type: ignore[attr-defined]
count = 0


def update() -> None:
    global count
    count += 1
    app.update()
    if count >= FRAMES:
        if SHOT:
            app.draw()
            img = pyxel.screen
            w, h = img.width, img.height
            pal = list(pyxel.colors)
            rows = []
            for y in range(h):
                row = bytearray()
                for x in range(w):
                    c = pal[img.pget(x, y)]
                    row += bytes(((c >> 16) & 255, (c >> 8) & 255, c & 255))
                rows.append(bytes(row))
            _write_png(SHOT, w, h, rows)
        print(f"smoke ok: {count} frames, scene={type(app.scene).__name__}", flush=True)
        pyxel.quit()


def _write_png(path: str, w: int, h: int, rows: list[bytes]) -> None:
    import struct
    import zlib

    raw = b"".join(b"\x00" + r for r in rows)

    def chunk(tag: bytes, data: bytes) -> bytes:
        return struct.pack(">I", len(data)) + tag + data + struct.pack(">I", zlib.crc32(tag + data) & 0xFFFFFFFF)

    png = b"\x89PNG\r\n\x1a\n" + chunk(b"IHDR", struct.pack(">IIBBBBB", w, h, 8, 2, 0, 0, 0))
    png += chunk(b"IDAT", zlib.compress(raw, 9)) + chunk(b"IEND", b"")
    Path(path).write_bytes(png)


pyxel.run(update, app.draw)
