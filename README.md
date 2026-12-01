OrbitStrike
===========

[![CI](https://github.com/ascdata/orbitstrike/actions/workflows/ci.yml/badge.svg)](https://github.com/ascdata/orbitstrike/actions/workflows/ci.yml)

OrbitStrike is a vertical pixel space shooter built with [Pyxel](https://github.com/kitao/pyxel).
It has two modes: a roguelike **run mode** with a branching star map, module drafts and
synergies, and the classic **arcade mode** where you chain kills into combos and fight your way
onto the high score table. The game runs at 480x360 pixels and 30 FPS on desktop and in the
browser.

![Title screen](assets/title_screenshot.png) ![In-game screenshot](assets/ingame_screenshot.png)

![Star map](assets/run_map.png) ![Draft](assets/run_draft.png) ![Fight with an elite](assets/run_combat.png)

Run mode
--------

- Three sectors, each a star map with combat, elite, event, shop, dock, treasure and anomaly
  nodes and a boss at the end
- 43 modules in eight tags; three modules of the same tag unlock a synergy
- Drafts after every fight, shops with rerolls, docks for repairs and weapon upgrades
- Elites with affixes such as ARMORED, SWIFT and SPLITTING, anomaly fights with mutators
- Four ships, threat levels 0 to 8, stardust to unlock ships and module packs
- Daily run with the same seed for everyone, a codex of everything you discovered
- Damage numbers, synergy banners and new sounds; the run is saved after every node

The [player guide](docs/roguelike.md) explains nodes, modules, synergies and threat levels.

Arcade features
---------------

- Stages with intro banners, boss warnings and a "stage clear" fanfare
- Boss battles with health bar and phase markers
- Blaster with heat management, homing rockets and screen clearing bombs
- Power ups dropped by destroyed enemies
- Combo system with score multiplier and combo timer
- Animated title screen with an attract demo after a few idle seconds
- Top 10 high score table with arcade style three letter name entry
- Game over screen with statistics (score, kills, max combo, stage, play time)
- Pause menu (resume, settings, quit to title)
- Settings for music, sound effects, screen shake, difficulty (easy, normal, hard) and fullscreen
- Full support for mouse, keyboard and gamepad, including menus
- High scores and settings are stored as JSON in your user data folder

Controls
--------

| Action | Mouse | Keyboard | Gamepad |
|--------|-------|----------|---------|
| Move | Move the mouse | WASD or arrow keys | D-pad |
| Fire (hold) | Left button | Space | A |
| Rocket | Right button | E or Shift | B |
| Bomb | Middle button | Q | X |
| Pause | | P or Esc | Start |
| Menu select | Hover and click | Arrows, Enter | D-pad, A |
| Menu back | | Esc or Backspace | B |
| Map menu (run) | | Esc | B |

In the high score name entry you can either type letters and digits directly or pick each
letter with up and down and move between the three slots with left and right.
Confirm with Enter, a click or A.

Installation
------------

OrbitStrike needs Python 3.9 or newer.

```bash
git clone https://github.com/ascdata/orbitstrike.git
cd orbitstrike
python -m venv .venv
source .venv/bin/activate      # Windows: .venv\Scripts\activate
pip install -e .
```

Then start the game with any of these:

```bash
orbitstrike            # console script installed by pip
python -m orbitstrike  # run the package
python main.py         # run the start script directly (only needs pyxel installed)
```

High scores, settings, the current run and unlocks are saved to `$XDG_DATA_HOME/orbitstrike` (usually
`~/.local/share/orbitstrike`). Set the environment variable `ORBITSTRIKE_HOME` to use a
different folder.

Project structure
-----------------

```
main.py                 start script for python main.py and pyxel package
orbitstrike/
  app.py                Pyxel setup, scene switching, settings and high score loading
  scenes/               one module per scene: title, play (pause, attract demo), settings,
                        help, high scores, game over, and for runs hangar, map, run_play,
                        draft, shop, event, dock, run summary, codex; base.py holds helpers
  run/                  run mode logic without Pyxel calls: state, map generation,
                        controller, encounters, modules and synergies, shop, events, meta
  juice.py, run_hud.py  damage numbers, banners and the run HUD
  hud.py                in game HUD, banners and large pixel text
  world.py              the running game: entities, collisions, score, events
  director.py           stage flow: waves, bosses, stage transitions
  entities.py           player, enemies, bullets, effects
  enemies.py, bosses.py enemy types and boss fights
  weapons.py            player weapons and heat
  powerups.py           power up drops
  background.py         scrolling starfield
  audio.py              sound effects and music
  input.py              InputState and the Pyxel input reader (mouse, keyboard, gamepad)
  highscores.py         high score table and name entry logic
  settings.py           settings with defaults, load and save
  storage.py            JSON persistence in the user data folder
  gfx.py, config.py     drawing helpers and constants
tests/                  headless pytest suite
tools/smoke.py          smoke test with an offscreen window and an autopilot
tools/simulate_run.py   balance simulation: plays many runs with a bot
assets/                 screenshots
```

Game logic never calls Pyxel in `update()`. Everything that reacts to input works on an
`InputState`, so worlds and scenes can be tested without opening a window.

Development
-----------

```bash
pip install -e ".[dev]"

python -m pytest              # headless unit tests
ruff check .                  # lint
python tools/smoke.py 1500 /tmp/shot.png   # arcade autopilot, optional screenshot
python tools/smoke.py --run 30000 /tmp/run.png   # run mode: plays three nodes
python tools/simulate_run.py --runs 50 --threat 0 --ship starblade   # balance numbers
```

The smoke test plays for the given number of frames, walks through the menus and prints
`smoke ok` on success. It renders offscreen and without sound, so no window opens.
`simulate_run.py` prints win rate, fight durations and causes of death; the current numbers
are in `docs/balance/`. It writes its high scores to a temporary folder, never to your real
data folder.

The CI workflow runs the tests on Python 3.9 and 3.12 without a display and runs ruff.

Web build
---------

Pyxel can package the game for the browser:

```bash
mkdir -p build/orbitstrike
cp main.py build/orbitstrike/
cp -r orbitstrike build/orbitstrike/
cd build
pyxel package orbitstrike orbitstrike/main.py
pyxel app2html orbitstrike.pyxapp
```

Open `orbitstrike.html` in a browser. On every push to `main` the workflow
`.github/workflows/web.yml` builds this version and publishes it on GitHub Pages
(enable Pages with source "GitHub Actions" in the repository settings).
