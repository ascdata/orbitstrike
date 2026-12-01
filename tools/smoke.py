"""Rauchtest mit echtem Pyxel-Fenster: ein Autopilot spielt N Frames, alle draw()-Pfade laufen mit.

Aufruf: python tools/smoke.py [frames] [screenshot.png]
        python tools/smoke.py --run [max_updates] [screenshot.png]
Beendet sich selbst. Exit-Code != 0 bei Ausnahme.

--run: startet einen Run mit Seed 1 (STARBLADE, Bedrohung 0) und spielt per DemoPilot und
Auto-Auswahl, bis 3 Knoten abgeschlossen sind. Je Pyxel-Frame laufen RUN_SPEED Updates, damit der
Test nicht minutenlang dauert; gezeichnet wird trotzdem jeder Frame. Mit Screenshot entsteht
zusätzlich <name>-combat.png aus dem ersten Gefecht.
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
from orbitstrike.scenes import DemoPilot, PlayScene, TitleScene  # noqa: E402

ARGS = [a for a in sys.argv[1:] if a != "--run"]
RUN = "--run" in sys.argv[1:]
FRAMES = int(ARGS[0]) if ARGS else (30000 if RUN else 900)
SHOT = ARGS[1] if len(ARGS) > 1 else None
RUN_SPEED = 6          # Updates je Pyxel-Frame im Run-Modus
RUN_NODES = 3


class Bot:
    def __init__(self, app: App) -> None:
        self.app = app
        self.n = 0

    def read(self) -> InputState:
        self.n += 1
        t = self.n / 40
        scene = self.app.scene
        if isinstance(scene, TitleScene):
            scene.menu.index = scene.items.index("ARCADE")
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


class RunBot:
    """Spielt einen Run: Karte und Menüs per Enter, Gefechte per DemoPilot mit Nachhilfe."""

    def __init__(self, app: App) -> None:
        self.app = app
        self.n = 0
        self.pilot = DemoPilot()

    def read(self) -> InputState:
        from orbitstrike.scenes.run_play import RunPlayScene

        self.n += 1
        scene = self.app.scene
        if not isinstance(scene, RunPlayScene):
            return InputState(confirm=self.n % 10 == 0)
        world = scene.world
        # Nachhilfe, damit 3 Knoten sicher und zügig gelingen: Schiff heil, Gegner schneller weg
        world.player.hp = world.player.max_hp
        if world.frame % 20 == 0:
            for e in list(world.enemies):
                if e.alive and e.y > 0:
                    world.damage_enemy(e, 4.0, can_crit=False)
        return self.pilot.read(world)


app = App()
controller = None
if RUN:
    from orbitstrike.run.controller import RunController
    from orbitstrike.run.ships import new_run

    app.input = RunBot(app)  # type: ignore[assignment]
    controller = RunController(app, new_run(1, "starblade", 0), app.meta, auto=True)
    controller.begin()
    app.update()   # Szenenwechsel übernehmen
else:
    app.input = Bot(app)  # type: ignore[assignment]
app.input.use_mouse = True  # type: ignore[attr-defined]
count = 0
combat_shot = False


def screenshot(path: str) -> None:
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
    _write_png(path, w, h, rows)


def update() -> None:
    global count
    if RUN:
        update_run()
        return
    count += 1
    app.update()
    if count >= FRAMES:
        if SHOT:
            screenshot(SHOT)
        print(f"smoke ok: {count} frames, scene={type(app.scene).__name__}", flush=True)
        pyxel.quit()


def update_run() -> None:
    global count, combat_shot
    assert controller is not None
    for _ in range(RUN_SPEED):
        count += 1
        app.update()
        nodes = controller.state.counters.get("nodes", 0)
        if nodes >= RUN_NODES:
            if SHOT:
                screenshot(SHOT)
            print(f"smoke ok: run {count} updates, {nodes} nodes, sector {controller.state.sector}, "
                  f"scene={type(app.scene).__name__}", flush=True)
            pyxel.quit()
        if controller.state.status != "active" or count >= FRAMES:
            print(f"smoke fail: run status={controller.state.status} nodes={nodes} after {count} updates",
                  flush=True)
            sys.exit(1)
    world = getattr(app.scene, "world", None)
    if SHOT and not combat_shot and world is not None and world.frame >= 400:
        combat_shot = True
        screenshot(str(Path(SHOT).with_name(Path(SHOT).stem + "-combat.png")))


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
