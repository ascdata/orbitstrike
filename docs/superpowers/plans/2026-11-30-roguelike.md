# OrbitStrike Roguelike Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** OrbitStrike wird ein Run-basiertes Roguelike mit Sternenkarte, Modulen mit Synergien, Elites, Shop, Ereignissen, Schiffen und Meta-Progression; der Arcade-Modus bleibt.

**Architecture:** Neue reine Logik unter `orbitstrike/run/` (headless, deterministisch je Seed), angebunden an die bestehende `World` über drei Stellschrauben: `StatBlock` (Werte), `HookBus` (Ereignis-Callbacks der Module) und `EncounterDirector` (ersetzt im Run den Stage-Director). Szenen werden in ein Paket `orbitstrike/scenes/` aufgeteilt, damit parallele Agents je eigene Dateien besitzen. Ein `RunController` steuert den Ablauf Karte, Knoten, Belohnung.

**Tech Stack:** Python 3.9+, Pyxel 2.8, pytest, ruff. Keine neuen Abhängigkeiten.

**Spec:** `docs/superpowers/specs/2026-11-30-roguelike-design.md` (jedes Task-Briefing muss sie mitlesen; Zahlenwerte stehen dort).

## Global Constraints

- Python 3.9: jede Datei `from __future__ import annotations`, kein `match`, keine `X | Y` außerhalb von Annotationen.
- `update()` und alle Logik unter `orbitstrike/run/` rufen Pyxel nie auf; nur `draw()` darf zeichnen.
- Zufall nur über übergebene `random.Random`-Instanzen; im Run immer über `rng_for(seed, ...)` (Task 2), nie `random` direkt.
- Arcade-Modus muss sich unverändert verhalten: alle neuen World-Attribute haben neutrale Standardwerte, `pytest` der bestehenden 174 Tests bleibt grün.
- Spieltexte Englisch in Großbuchstaben (Pyxel-Font), Code-Kommentare Deutsch, keine Gedankenstriche (`–`, `—`, freistehendes ` - `) in Kommentaren, Doku, Commits.
- Grafik nur mit Pyxel-Primitiven und Palette 0 bis 15, Konstanten aus `config.py`.
- Interpreter: `/home/a.schaudin@PH/IdeaProjects/orbitstrike/.venv/bin/python`; Tests aus dem Worktree-Root `<py> -m pytest -q`; Lint `uvx ruff check .`; Rauchtest `<py> tools/smoke.py 1500 <scratchpad>/x.png` muss `smoke ok` ausgeben.
- Commits: `git add <pfade>` (nie `-A`), deutsche Message, letzte Zeile `Co-Authored-By: Claude Opus 5.5 <noreply@anthropic.com>`. Git-Sperren nie umgehen. Nicht pushen.
- Persistenz nur über `storage.load_json/save_json` (Dateien: `run.json`, `meta.json`, `daily.json`).

## Review Focus

1. Fortsetzen eines gespeicherten Runs nach Absturz oder Beenden mitten im Gefecht: Erwartung ist Neustart des Knotens mit identischem Gefecht, kein verlorener Run, kein doppelter Draft. Test in Task 10 (`test_resume_mid_combat_restarts_same_encounter`).
2. Kaputte oder alte `run.json`/`meta.json` (fehlende Schlüssel, unbekannte Modul-IDs, falscher Typ): Erwartung ist, dass das Spiel startet, unbekannte Module still verworfen werden und kaputte Runs als "kein Run" gelten. Tests in Task 2 und Task 9.
3. Modul-Kombinationen, die sich gegenseitig auslösen (Blitz löst Blitz aus, Splitter teilen sich erneut, Raketen aus Bomben aus Raketen): Erwartung ist keine Endlosschleife und keine explodierende Entitätenzahl. Test in Task 6 (`test_all_modules_together_stay_bounded`).
4. Spieler kann sich nichts leisten oder hat 1 HP beim BLOOD CONTRACT: Erwartung ist, dass Kauf abgelehnt wird statt Tod durch Kauf. Test in Task 8 (`test_blood_contract_never_kills`).
5. Karte mit Sackgasse oder unerreichbarem Boss bei bestimmten Seeds: Erwartung ist, dass jeder Startknoten den Boss erreicht. Test in Task 5 (`test_every_start_reaches_boss_for_200_seeds`).

---

## Wellen und Parallelisierung

| Welle | Tasks | Parallel |
|---|---|---|
| 0 | 1, 2, 3, 4 | nein, 1 Agent |
| 1 | 5, 6, 7, 8, 9 | ja, 5 Agents |
| 2 | 10, 11, 12 | ja, 3 Agents |
| 3 | 13, 14 | nacheinander |

Nach jeder Welle: Branches in `roguelike` mergen, volle Testsuite, Rauchtest, `/code-review`, erst dann nächste Welle. Jeder Agent bekommt einen eigenen Worktree und muss vor Beginn prüfen, dass HEAD den Merge der vorigen Welle enthält (sonst `git merge --ff-only <commit>`, nie `reset`).

Datei-Besitz in Welle 1 und 2 steht im jeweiligen Task unter **Files**. Geteilte Dateien (`world.py`, `entities.py`) sind ab Welle 1 tabu; alle nötigen Einhängepunkte schafft Welle 0.

---

### Task 1: Szenen in ein Paket aufteilen

Reine Umstrukturierung ohne Verhaltensänderung, damit spätere Agents getrennte Dateien besitzen.

**Files:**
- Delete: `orbitstrike/scenes.py`
- Create: `orbitstrike/scenes/__init__.py`, `base.py` (Scene, _StarScene, Menu, any_input, format_time, big_text_center, draw_logo), `title.py`, `settings_scene.py`, `help.py`, `highscore.py`, `play.py` (PlayScene, DemoPilot), `gameover.py`
- Modify: Importe in `orbitstrike/app.py`, `tests/test_scenes.py`, `tools/smoke.py`

**Interfaces:**
- Produces: `from orbitstrike.scenes import Scene, Menu, TitleScene, PlayScene, GameOverScene, SettingsScene, HelpScene, HighscoreScene, DemoPilot` funktioniert weiter (Re-Export in `__init__.py`). Neue Szenen späterer Tasks liegen als eigene Module im Paket.

- [ ] **Step 1:** Zirkuläre Importe (Title importiert Play, Play importiert GameOver, GameOver importiert Title) über Funktions-lokale Importe auflösen.
- [ ] **Step 2:** Run: `<py> -m pytest -q && <py> tools/smoke.py 1500` Expected: 174 passed, `smoke ok`.
- [ ] **Step 3:** Commit `Szenen in ein Paket aufgeteilt`.

### Task 2: Run-Zufall und Run-Zustand

**Files:**
- Create: `orbitstrike/run/__init__.py`, `orbitstrike/run/rng.py`, `orbitstrike/run/state.py`
- Test: `tests/run/test_rng.py`, `tests/run/test_state.py` (plus `tests/run/__init__.py`)

**Interfaces:**
- Produces:
  - `rng_for(seed: int, *parts: object) -> random.Random` (Seed aus `zlib.crc32` über `":".join(map(str, (seed,) + parts))`; plattformstabil, unabhängig von `PYTHONHASHSEED`).
  - `@dataclass RunState` mit Feldern: `seed: int`, `ship_id: str`, `threat: int = 0`, `daily: bool = False`, `sector: int = 1`, `map_data: Optional[dict] = None`, `position: Optional[str] = None`, `visited: List[str]`, `hp: float = 10.0`, `max_hp: float = 10.0`, `scrap: int = 0`, `rockets: int = 5`, `bombs: int = 1`, `shield: int = 0`, `weapon_kind: str = "blaster"`, `weapon_level: int = 1`, `modules: List[str]`, `bonus_stats: Dict[str, float]` (dauerhafte Werte-Boni aus Drafts), `draft_pity: int = 0`, `phoenix_used: bool = False`, `pending: Optional[dict] = None` (Knoten, der betreten aber nicht abgeschlossen wurde: `{"node": id, "kind": str}`), `counters: Dict[str, int]` (kills, elites, bosses, combats, frames, scrap_earned), `status: str = "active"`.
  - `RunState.to_dict() -> dict`, `RunState.from_dict(data: Any) -> Optional[RunState]` (None bei unbrauchbaren Daten; fehlende Felder mit Defaults; `modules` gefiltert durch optionalen Parameter `known_modules: Optional[set] = None`).
  - `save_run(state) -> None`, `load_run(known_modules=None) -> Optional[RunState]`, `clear_run() -> None` über Datei `run.json`.

- [ ] **Step 1: Tests schreiben**

```python
def test_rng_for_is_stable_and_independent():
    a = rng_for(42, "map", 1).random()
    assert a == rng_for(42, "map", 1).random()
    assert a != rng_for(42, "map", 2).random()

def test_state_roundtrip():
    s = RunState(seed=7, ship_id="starblade", modules=["heat_sink"], visited=["r0c1"])
    assert RunState.from_dict(s.to_dict()) == s

def test_from_dict_rejects_garbage_and_filters_unknown_modules():
    assert RunState.from_dict("x") is None
    assert RunState.from_dict({"seed": "nope"}) is None
    s = RunState.from_dict({"seed": 1, "ship_id": "starblade", "modules": ["heat_sink", "gone"]}, known_modules={"heat_sink"})
    assert s.modules == ["heat_sink"]

def test_save_load_clear(tmp_path, monkeypatch):
    monkeypatch.setenv("ORBITSTRIKE_HOME", str(tmp_path))
    save_run(RunState(seed=3, ship_id="starblade"))
    assert load_run().seed == 3
    clear_run()
    assert load_run() is None
```

- [ ] **Step 2:** Run `<py> -m pytest tests/run -q` Expected: FAIL (ImportError).
- [ ] **Step 3:** Implementieren wie unter Interfaces.
- [ ] **Step 4:** Run `<py> -m pytest -q` Expected: alle grün.
- [ ] **Step 5:** Commit `Run-Zustand und deterministischer Run-Zufall`.

### Task 3: Werte-System (StatBlock) in Spieler, Waffe und World

**Files:**
- Create: `orbitstrike/run/stats.py`
- Modify: `orbitstrike/world.py`, `orbitstrike/entities.py` (Player.move, Rocket), `orbitstrike/weapons.py` (Weapon.update), `orbitstrike/powerups.py` (Magnet-Radius)
- Test: `tests/run/test_stats.py`

**Interfaces:**
- Produces:
  - `STAT_DEFAULTS: Dict[str, float]` exakt: `move_speed 1.0, damage 1.0, fire_rate 1.0, heat_gen 1.0, heat_cool 1.0, crit_chance 0.0, crit_mult 2.0, pierce 0, extra_projectiles 0, projectile_speed 1.0, rocket_damage 1.0, rocket_radius 1.0, pickup_radius 1.0, scrap_gain 1.0, damage_taken 1.0, contact_damage_taken 1.0, shield_max 3`.
  - `@dataclass Modifier(stat: str, op: str, value: float, source: str)` mit `op in ("add", "mul")`.
  - `class StatBlock`: `__init__(base: Optional[Dict[str, float]] = None)`, `add(mod: Modifier) -> None`, `remove_source(source: str) -> None`, `get(stat: str) -> float` = `(base + Summe add) * Produkt mul`; unbekannter Stat wirft `KeyError`.
  - `World.stats: StatBlock` (Default `StatBlock()`), `World.volley: list` (in diesem Frame abgefeuerte Spielerprojektile).
- Wirkung (alle Defaults neutral, Arcade unverändert):
  - `World.add_player_bullet`: Schaden x `damage`, `pierce +` `pierce`, Geschwindigkeit x `projectile_speed`, an `volley` anhängen.
  - `Weapon.update`: Hitze pro Salve x `heat_gen`, Abkühlung x `heat_cool`, `fire_delay` geteilt durch `fire_rate` (als Float-Cooldown akkumulieren, damit 1.3 wirkt); nach `fire()` je `extra_projectiles` eine Kopie des ersten Volley-Projektils mit x-Versatz +8, -8, +16, -16.
  - `Rocket`: `damage` x `rocket_damage`, `splash` x `rocket_radius`.
  - `Player.move`: Tastentempo x `move_speed`, Maus-Folgefaktor x `move_speed` (max 0.35).
  - Magnet in `powerups.py`: `MAGNET_RADIUS` x `pickup_radius`.
  - `World.damage_player(damage, contact=False)`: x `damage_taken`, bei Kontakt zusätzlich x `contact_damage_taken`.
  - `powerups` Schild-Obergrenze liest `shield_max`.

- [ ] **Step 1: Tests schreiben**

```python
def test_statblock_add_then_mul():
    s = StatBlock(); s.add(Modifier("damage", "add", 0.5, "a")); s.add(Modifier("damage", "mul", 2.0, "b"))
    assert s.get("damage") == 3.0
    s.remove_source("b"); assert s.get("damage") == 1.5

def test_damage_stat_scales_player_bullets():
    w = World(seed=1); w.stats.add(Modifier("damage", "mul", 2.0, "t"))
    w.update(InputState(fire=True))
    assert all(b.damage == 2.0 for b in w.player_bullets)

def test_extra_projectiles_and_heat_gen():
    w = World(seed=1); w.stats.add(Modifier("extra_projectiles", "add", 2, "t")); w.stats.add(Modifier("heat_gen", "mul", 0.5, "t"))
    w.update(InputState(fire=True))
    assert len(w.player_bullets) == 3
    assert w.player.weapon.heat < C.HEAT_PER_SHOT

def test_arcade_defaults_unchanged():
    # gleicher Seed, gleiche Eingaben: Score und Frame-Zustand wie vor der Änderung (Referenzwert vorher ermitteln und eintragen)
    ...
```

  `test_arcade_defaults_unchanged`: vor Step 3 auf dem alten Stand `World(seed=11)` 900 Frames mit `InputState(fire=True, move_x=1.0)` laufen lassen, `(score, kills, len(enemies))` notieren und als Erwartung eintragen.
- [ ] **Step 2:** Run `<py> -m pytest tests/run/test_stats.py -q` Expected: FAIL.
- [ ] **Step 3:** Implementieren.
- [ ] **Step 4:** Run `<py> -m pytest -q && <py> tools/smoke.py 1500` Expected: alles grün, `smoke ok`.
- [ ] **Step 5:** Commit `Werte-System für Spieler, Waffen und Raketen`.

### Task 4: Hooks, Statuseffekte, Krit, Graze, Schrott, Verbündete, Hit-Stop, Modul-Registry

Letzter Task der Welle 0. Danach sind `world.py` und `entities.py` für alle anderen Tasks tabu, also hier alle Einhängepunkte vollständig anlegen.

**Files:**
- Create: `orbitstrike/run/hooks.py`, `orbitstrike/run/items.py`, `orbitstrike/run/synergies.py` (Stub), `orbitstrike/run/loadout.py`
- Modify: `orbitstrike/world.py`, `orbitstrike/entities.py`, `orbitstrike/powerups.py`
- Test: `tests/run/test_hooks.py`, `tests/run/test_status.py`, `tests/run/test_items_registry.py`

**Interfaces:**
- Produces:
  - `HOOK_NAMES = ("combat_start", "tick", "fire", "bullet_hit", "enemy_killed", "player_hit", "overheat", "cooled", "pickup", "bomb", "rocket", "graze", "combat_end", "player_dying")`.
  - `class HookBus`: `on(name: str, fn: Callable, source: str) -> None`; `off_source(source: str) -> None`; `call(name: str, world, **kw) -> None`; `filter(name: str, value: float, world, **kw) -> float` (reicht `value` durch alle Callbacks, jeder gibt neuen Wert zurück). Unbekannter Name wirft `ValueError`. Rekursionsschutz: `call` innerhalb desselben Hook-Namens tiefer als 4 Ebenen wird ignoriert.
  - World-Aufrufe: `fire` (bullets=volley) nach Weapon.update, `bullet_hit` als `filter` auf den Schaden (bullet=, enemy=), `enemy_killed` (enemy=), `player_hit` als `filter` auf den Schaden (contact=), `player_dying` als `filter` auf HP vor Game Over (Rückgabe > 0 verhindert den Tod; für PHOENIX CORE und EMERGENCY FIELD), `overheat`, `cooled`, `pickup` (kind=), `bomb`, `rocket` (rocket=), `graze` (bullet=), `tick` jeden Frame. `combat_start`/`combat_end` ruft der EncounterDirector bzw. `run/combat.py` auf.
  - `World.hooks: HookBus`, `World.allies: list` (Drohnen, Klingen; update und draw wie Effekte, ohne 600er-Grenze, aber Max 32), `World.scrap: int = 0`, `World.scrap_drops: bool = False`, `World.enemy_hp_mult: float = 1.0` (in `add_enemy` auf `hp` und `max_hp`), `World.enemy_bullet_speed: float = 1.0` (in `add_enemy_bullet` auf vx, vy), `World.hitstop: int = 0` plus `request_hitstop(frames: int)` (während >0 macht `update` nur Countdown), `World.flags: Dict[str, Any]` (frei für Mutatoren).
  - `World.damage_enemy(enemy, damage, source: str = "bullet", can_crit: bool = True)`: Krit-Wurf nur wenn `stats.get("crit_chance") > 0` (sonst kein `rng`-Verbrauch, damit Arcade-Determinismus bleibt); Krit multipliziert mit `crit_mult`, emit `"crit"`.
  - `World.apply_status(enemy, kind: str, frames: int)` mit `kind in ("burn", "slow", "freeze")`; `Enemy.status: Dict[str, int]`. Wirkung in `World.update`: `freeze` überspringt `enemy.update`, `slow` überspringt jeden zweiten Frame, `burn` macht alle 30 Frames 1 Schaden über `damage_enemy(..., source="burn", can_crit=False)`. Bosse: `freeze` wird zu `slow`, `slow` halbe Dauer. Zeichnen: Statusfarbe als Ring (burn ORANGE, slow CYAN, freeze WHITE).
  - Graze: Gegnerkugel mit Abstand <= `player.radius + 10`, die den Spieler nicht trifft, löst einmal je Kugel (`bullet.grazed`) `emit("graze")` und Hook `graze` aus.
  - `powerups.Scrap(PowerUp)` mit `kind = "scrap"`, `value: int`; bei `world.scrap_drops` droppt jeder Gegnertod Schrott im Wert `max(1, score_value)` (Elites x5) zusätzlich zu `maybe_drop`; Einsammeln: `world.scrap += round(value * stats.get("scrap_gain"))`.
  - `Enemy.elite: bool = False`, `Enemy.affixes: tuple = ()`.
  - Ereignis `damage` (x=, y=, amount=, crit=) aus `damage_enemy`, nur wenn `world.flags.get("damage_events")` gesetzt ist (Arcade aus, Run an; Task 10 setzt es in `build_world`).
  - `run/items.py`: `RARITIES = ("common", "rare", "epic", "legendary")`, `TAGS = ("heat", "kinetic", "rocket", "drone", "shield", "volt", "cryo", "scrap")`; `@dataclass(frozen=True) ItemDef(id: str, name: str, desc: str, rarity: str, tags: Tuple[str, ...], factory: Callable[[], "Module"])`; `class Module` mit `id: str`, `attach(self, world) -> None` (Stats und Hooks mit `source=self.id` registrieren), `on_combat_end(self, state) -> None`, `run_effects: Dict[str, float] = {}` (bekannte Schlüssel: `draft_size`, `shop_mult`, `hp_payment`); `register(defn: ItemDef) -> None` (doppelte ID wirft), `get_item(id) -> ItemDef`, `all_items() -> List[ItemDef]`, `make_module(id) -> Module`, `run_effect(module_ids, key, default) -> float` (Summe bei `draft_size`, Produkt bei `shop_mult`, max bei Flags). Zwei Beispielmodule zum Testen: `heat_sink`, `tungsten_tips` (Werte aus Spec).
  - `run/synergies.py` (Stub, Task 6 füllt): `tag_counts(module_ids) -> Dict[str, int]`, `active_synergies(module_ids) -> List[str]`, `attach_synergies(world, module_ids) -> None`.
  - `run/loadout.py`: `apply_loadout(world, base_stats: Dict[str, float], module_ids: List[str]) -> List[Module]`: setzt `world.stats = StatBlock(base_stats)`, instanziert Module, `attach`, dann `attach_synergies`; unbekannte IDs überspringen.

- [ ] **Step 1: Tests schreiben** (Auszug, je Punkt der Interfaces mindestens ein Test)

```python
def test_filter_chains_values():
    bus = HookBus(); bus.on("bullet_hit", lambda v, w, **k: v * 2, "a"); bus.on("bullet_hit", lambda v, w, **k: v + 1, "b")
    assert bus.filter("bullet_hit", 1.0, None) == 3.0
    bus.off_source("a"); assert bus.filter("bullet_hit", 1.0, None) == 2.0

def test_unknown_hook_raises():
    with pytest.raises(ValueError): HookBus().on("nope", print, "x")

def test_freeze_stops_movement_and_boss_gets_slow():
    w = World(seed=1); e = Drifter(100, 100); w.add_enemy(e); w.apply_status(e, "freeze", 30)
    y = e.y; w.update(InputState()); assert e.y == y
    b = create_boss(0); w.add_enemy(b); w.apply_status(b, "freeze", 30); assert "freeze" not in b.status and b.status["slow"] == 15

def test_burn_ticks_damage():
    w = World(seed=1); e = Planet(100, 100, C.ORANGE, radius=12); w.add_enemy(e); hp = e.hp
    w.apply_status(e, "burn", 60)
    for _ in range(31): w.update(InputState())
    assert e.hp == hp - 1

def test_crit_only_rolls_when_chance_positive():
    w = World(seed=1); state = w.rng.getstate(); e = Planet(10, 10, 1); w.add_enemy(e); w.damage_enemy(e, 0.1)
    assert w.rng.getstate() == state

def test_player_dying_filter_can_prevent_death():
    w = World(seed=1); w.hooks.on("player_dying", lambda hp, world, **k: 5.0, "phoenix")
    w.damage_player(999); assert not w.game_over and w.player.hp == 5.0

def test_graze_fires_once_per_bullet(): ...
def test_scrap_drop_and_collect(): ...
def test_hitstop_freezes_update(): ...
def test_registry_rejects_duplicates_and_loadout_skips_unknown(): ...
```

- [ ] **Step 2:** Run `<py> -m pytest tests/run -q` Expected: FAIL.
- [ ] **Step 3:** Implementieren.
- [ ] **Step 4:** Run `<py> -m pytest -q && uvx ruff check . && <py> tools/smoke.py 1500` Expected: grün, `smoke ok`.
- [ ] **Step 5:** Commit `Hooks, Statuseffekte, Krit, Graze, Schrott und Modul-Registry`.

**Ende Welle 0:** Merge, `/code-review`, Commit-Hash als Basis für Welle 1 notieren.

---

### Task 5: Sternenkarte (Generator und Kartenszene)

**Files:**
- Create: `orbitstrike/run/mapgen.py`, `orbitstrike/scenes/map.py`
- Test: `tests/run/test_mapgen.py`, `tests/test_map_scene.py`

**Interfaces:**
- Consumes: `rng_for` (Task 2), `RunState` (Task 2).
- Produces:
  - `NODE_KINDS = ("combat", "elite", "shop", "event", "dock", "treasure", "anomaly", "boss")`, `ROWS = 7`, `COLS = 4`.
  - `@dataclass MapNode(id: str, row: int, col: int, kind: str, next: List[str])`; IDs `"r{row}c{col}"`, Boss-ID `"boss"` (Reihe 7).
  - `@dataclass SectorMap(sector: int, nodes: Dict[str, MapNode])` mit `starts() -> List[MapNode]`, `successors(node_id: str) -> List[MapNode]`, `choices(position: Optional[str]) -> List[MapNode]` (None liefert Startknoten), `to_dict()`, `from_dict(data) -> SectorMap`.
  - `generate_map(seed: int, sector: int, threat: int) -> SectorMap` mit allen Kartenregeln aus der Spec; Algorithmus: 6 zufällige Pfade von Reihe 0 nach 6 (Spalte wechselt je Reihe um -1, 0, +1; Kanten dürfen sich nicht kreuzen, also Kante (c, c+1) verbietet (c+1, c) in derselben Reihe), dann Typen zuweisen, dann Regeln reparieren (Neuwürfeln bis gültig, max 50 Versuche, danach deterministischer Fallback "alles combat außer Pflichtknoten"). Gewichte für freie Knoten: combat 45, event 20, elite 12 (Sektor 3: 18), shop 8, anomaly 7, treasure 0 (nur Pflicht in Reihe 3).
  - `MapScene(app, controller)`: zeigt Sektor, Knoten als Symbole aus Primitiven (Spec-Tabelle), Kanten, besuchte Knoten gedimmt, aktuelle Position blinkt, wählbare Knoten hervorgehoben, Tooltip mit Knotentyp. Auswahl per Maus-Hover/Klick, Links/Rechts plus Bestätigen, Gamepad. Ruft `controller.choose_node(node_id)`. Kopfzeile: HP, Schrott, Sektor, Bedrohung; Modulleiste unten (Name-Kürzel, Icons kommen in Task 11 über `icons.draw_item_icon`, falls vorhanden per `getattr`).
  - Controller-Protokoll, das die Szene nutzt: `controller.state: RunState`, `controller.map: SectorMap`, `controller.choose_node(node_id: str) -> None`.

- [ ] **Step 1: Tests schreiben**

```python
@pytest.mark.parametrize("sector", [1, 2, 3])
def test_every_start_reaches_boss_for_200_seeds(sector):
    for seed in range(200):
        m = generate_map(seed, sector, 0)
        assert 3 <= len(m.starts()) <= 4
        for s in m.starts(): assert reaches(m, s.id, "boss")

def test_map_rules_hold():  # für 200 Seeds je Sektor
    # Reihe 0 nur combat, keine elite in Reihe 0/1, Reihe 6 nur dock, >=1 treasure in Reihe 3, >=1 shop, >=1 event,
    # kein shop->shop, 1 bis 3 Nachfolger, keine gekreuzten Kanten
    ...

def test_map_deterministic_and_roundtrip():
    a = generate_map(5, 2, 0); assert a == generate_map(5, 2, 0)
    assert SectorMap.from_dict(a.to_dict()) == a

def test_map_scene_selects_with_keys():
    ctrl = FakeController(generate_map(1, 1, 0)); sc = MapScene(FakeApp(), ctrl)
    sc.update(InputState(right=True)); sc.update(InputState(confirm=True))
    assert ctrl.chosen in [n.id for n in ctrl.map.starts()]
```

- [ ] **Step 2:** Run, Expected FAIL. **Step 3:** Implementieren. **Step 4:** `<py> -m pytest -q` grün; Screenshot der Karte über ein Scratchpad-Skript ansehen (Lesbarkeit aller 8 Symbole bei 480x360). **Step 5:** Commit `Sternenkarte mit Generator und Kartenszene`.

### Task 6: 43 Module und Synergien

**Files:**
- Create: `orbitstrike/run/modules/__init__.py` (importiert alle Teilmodule, damit sie sich registrieren), `heat.py`, `kinetic.py`, `rocket.py`, `drone.py`, `shield.py`, `volt.py`, `cryo.py`, `scrap.py`, `misc.py`
- Modify: `orbitstrike/run/synergies.py` (Stub füllen), `orbitstrike/run/items.py` (nur die zwei Beispielmodule in `kinetic.py`/`heat.py` verschieben)
- Test: `tests/run/test_modules.py`, `tests/run/test_synergies.py`

**Interfaces:**
- Consumes: `HookBus`, `StatBlock`, `Modifier`, `World.apply_status`, `World.allies`, `World.request_hitstop`, `World.damage_enemy(source=...)`, `register/ItemDef/Module` (Task 3, 4).
- Produces: 40 registrierte IDs in snake_case aus den Spec-Namen (`thermal_core`, `heat_sink`, `coolant_loop`, `overclock`, `vent_nova`, `ember_rounds`, `tungsten_tips`, `targeting_lens`, `hollow_point`, `rail_accelerator`, `twin_barrel`, `split_chamber`, `ammo_printer`, `payload_plus`, `kill_reload`, `micro_missiles`, `cluster_bomb`, `wingman`, `orbit_saw`, `interceptor`, `repair_bot`, `drone_link`, `capacitor`, `overshield`, `reflector`, `graze_core`, `emergency_field`, `arc_emitter`, `static_build`, `tesla_hull`, `storm_cell`, `cryo_rounds`, `shatter`, `frost_wake`, `absolute_zero`, `salvage_magnet`, `bounty_chip`, `compound_interest`, `blood_contract`, `glass_cannon`, `lucky_star`, `phoenix_core`, `singularity`). Liste `ALL_MODULE_IDS` (43 Einträge) exportieren.
  - Run-weite Wirkungen über `run_effects`: `lucky_star` `{"draft_size": 1}`, `blood_contract` `{"hp_payment": 1}`, SCRAP-Synergie `{"shop_mult": 0.8}` über `synergies.run_effects(module_ids) -> Dict[str, float]`.
  - `repair_bot.on_combat_end(state)`: `state.hp = min(state.max_hp, state.hp + 1)`. `phoenix_core`: `attach` registriert nur, wenn `world.flags.get("phoenix_used_before")` falsch ist; Hook `player_dying` gibt `max_hp * 0.5` zurück, setzt `world.flags["phoenix_used"] = True` und meldet sich danach ab (Task 10 überträgt das Flag in `state.phoenix_used`).
  - `synergies.SYNERGY_THRESHOLD = 3`; `attach_synergies` registriert die 8 Synergie-Wirkungen aus der Spec mit `source="syn_<tag>"` und emittiert beim `combat_start` je aktiver Synergie `emit("synergy", tag=...)`.
  - Neue Ereignisse: `"chain"` (Kettenblitz, für Grafik und Sound), `"module_trigger"` (id=) bei jeder sichtbaren Modulauslösung.
- Grenzen gegen Kettenreaktionen: Blitze und Splitter tragen `source="volt"`/`"split"` und lösen selbst keine `bullet_hit`-Hooks mit Kettenwirkung aus; Raketen aus `cluster_bomb` lösen kein `micro_missiles` aus; `world.allies` max 32.

- [ ] **Step 1: Tests schreiben.** Parametrisierter Wirkungstest je Modul: kleines Szenario (Testhelfer `arena(module_ids, seed=1)` baut World mit `apply_loadout`), das genau die Wirkung prüft, z. B.

```python
def test_thermal_core_bonus_only_when_hot():
    w = arena(["thermal_core"]); e = dummy(w, hp=100)
    w.player.weapon.heat = 10; hit(w, e, 1.0); low = 100 - e.hp
    w.player.weapon.heat = 20; hit(w, e, 1.0); assert (100 - low - e.hp) == pytest.approx(low * 1.25)

def test_every_module_has_a_test():
    assert set(ALL_MODULE_IDS) <= TESTED_IDS  # TESTED_IDS wird von den Einzeltests befüllt

def test_all_modules_together_stay_bounded():
    w = arena(ALL_MODULE_IDS); spawn_wave(w, 30)
    for _ in range(1800): w.update(InputState(fire=True, rocket=w.frame % 20 == 0, bomb=w.frame % 300 == 0))
    assert len(w.player_bullets) < 600 and len(w.allies) <= 32 and len(w.effects) <= 600

def test_synergy_activates_at_three_and_emits():
    assert active_synergies(["heat_sink", "coolant_loop", "thermal_core"]) == ["heat"]
```

- [ ] **Step 2:** FAIL prüfen. **Step 3:** Implementieren (jedes Modul mit `draw` für sichtbare Teile wie Drohnen, Klingen, Blitze aus Primitiven). **Step 4:** Tests grün, Rauchtest mit einem Scratchpad-Skript, das alle Module lädt, Screenshot ansehen. **Step 5:** Commit `43 Module und 8 Synergien`.

### Task 7: Gefechte, Elites, Mutatoren, EncounterDirector

**Files:**
- Create: `orbitstrike/run/encounters.py`, `orbitstrike/run/affixes.py`, `orbitstrike/run/mutators.py`, `orbitstrike/run/encounter_director.py`
- Modify: `orbitstrike/bosses.py` (nur additiv: `BOSS_IDS`, `create_boss_by_id`)
- Test: `tests/run/test_encounters.py`, `tests/run/test_affixes.py`, `tests/run/test_mutators.py`

**Interfaces:**
- Consumes: Director-Skriptformat und `build_group` aus `director.py`, `ENEMY_TYPES`, `World`-Attribute aus Task 4.
- Produces:
  - `bosses.BOSS_IDS = {"galaxy": GalaxyBoss, "pirate": PirateBoss, "swarm": SwarmMother, "bastion": Fortress, "phantom": Phantom}`; `create_boss_by_id(boss_id: str, hp_mult: float = 1.0, extra_phase: bool = False) -> Boss` (extra_phase: Schwellen um 0.15 angehoben plus zusätzliche Schwelle 0.15, HP x1.3).
  - `ENEMY_COST = {"drifter": 1, "fighter": 1, "diver": 2, "asteroid": 2, "gunship": 4, "minelayer": 4, "shieldbearer": 3}`; `BIOMES = {1: {...}, 2: {...}, 3: {...}}` mit Gegnerpool und Bosspool laut Spec.
  - `@dataclass Encounter(kind: str, sector: int, biome: str, level: float, waves: List[list], elites: List[Tuple[int, str, Tuple[str, ...]]], mutator: Optional[str], boss_id: Optional[str], title: str)`; `to_dict/from_dict`.
  - `generate_encounter(seed: int, sector: int, node_id: str, kind: str, threat: int) -> Encounter`: nutzt `rng_for(seed, "enc", sector, node_id)`; Budget `8 + 4 * sector + 2 * threat_elite_bonus`, verteilt auf 3 Wellen (ELITE/ANOMALY 3 Wellen, BOSS 1 kurze Vorwelle); Level = `sector - 1 + 0.5 * (row / 6)`.
  - `AFFIXES = ("armored", "swift", "splitting", "warding", "vengeful", "regenerating")`; `make_elite(enemy, affixes: Tuple[str, ...], world) -> None` (3x HP, `elite=True`, Wirkung über World-Hooks/Status mit `source=f"affix_{id(enemy)}"`; Elite-Umrandung zeichnet `affixes.draw_elite_overlay(enemy)`, aufgerufen aus EncounterDirector-`draw_overlay(world)`).
  - `MUTATORS = ("darkness", "fast_forward", "glass", "bullet_rain", "magnetic")`; `apply_mutator(world, name) -> None`, `draw_mutator_overlay(world, name)` (Darkness: dithered Schwarz außerhalb Radius 90 um den Spieler).
  - `class EncounterDirector` mit denselben öffentlichen Attributen wie `Director` (`stage`, `stage_name`, `stage_title`, `boss_active`, `phase`, `timer`, `wave`, `wave_count`, `boss_index`, `level`, `rush`) plus `encounter: Encounter`, `finished: bool`, `draw_overlay(world)`. Ablauf: `combat_start`-Hook, Intro 45 Frames, Wellen nacheinander (nächste Welle, wenn vorige gespawnt und höchstens 2 Gegner übrig oder 600 Frames vergangen), bei BOSS Warnung plus `create_boss_by_id`; Ende: alle Wellen gespawnt und keine Nicht-Planeten-Gegner mehr bzw. Boss tot, dann einmalig `emit("encounter_clear")`, Hook `combat_end`, `finished = True`. Elite-Spawns emittieren `"elite_spawn"`. Bedrohung wirkt über `world.enemy_hp_mult`, `world.enemy_bullet_speed` (Werte aus `run/threat.py` von Task 9; bis dahin Parameter `hp_mult`, `bullet_speed` am Konstruktor: `EncounterDirector(encounter, hp_mult=1.0, bullet_speed=1.0)`).

- [ ] **Step 1: Tests schreiben**

```python
def test_encounter_deterministic_and_within_budget(): ...
@pytest.mark.parametrize("kind", ["combat", "elite", "anomaly", "boss"])
def test_director_finishes_encounter_headless(kind):
    enc = generate_encounter(3, 1, "r2c1", kind, 0); w = World(seed=3, director=EncounterDirector(enc))
    for _ in range(9000):
        w.player.invuln = 99; w.update(InputState())
        for e in list(w.enemies): w.damage_enemy(e, 5)  # alles abschießen
        if w.director.finished: break
    assert w.director.finished and [n for n, _ in w.events].count("encounter_clear") <= 1

@pytest.mark.parametrize("affix", AFFIXES)
def test_each_affix_has_effect(affix): ...
@pytest.mark.parametrize("name", MUTATORS)
def test_each_mutator_changes_world(name): ...
def test_boss_by_id_extra_phase_has_more_phases_and_hp(): ...
def test_sector_boss_pools(): ...  # Sektor 1 nur galaxy/pirate, 2 swarm/bastion, 3 phantom
```

- [ ] **Step 2-4:** FAIL, implementieren, grün; Screenshot eines Elites mit 2 Affixen und von DARKNESS ansehen. **Step 5:** Commit `Gefechte, Elite-Affixe, Mutatoren und EncounterDirector`.

### Task 8: Draft, Shop, Dock, Ereignisse (Logik)

**Files:**
- Create: `orbitstrike/run/rewards.py`, `orbitstrike/run/shop.py`, `orbitstrike/run/dock.py`, `orbitstrike/run/events.py`
- Test: `tests/run/test_rewards.py`, `tests/run/test_shop.py`, `tests/run/test_dock.py`, `tests/run/test_events.py`

**Interfaces:**
- Consumes: `RunState`, `rng_for`, `items.all_items/get_item/run_effect`, `weapons.WEAPON_KINDS/make_weapon`. Synergie-Laufwirkungen über `synergies.run_effects` (Stub liefert `{}`, bis Task 6 gemergt ist).
- Produces:
  - `@dataclass Offer(kind: str, label: str, desc: str, rarity: str = "common", item_id: Optional[str] = None, weapon_kind: Optional[str] = None, stat: Optional[Tuple[str, float]] = None, price: int = 0)`; `kind in ("module", "weapon_level", "weapon_switch", "stat", "repair", "rockets", "bomb")`.
  - `RARITY_WEIGHTS = {"common": 60, "rare": 30, "epic": 9, "legendary": 1}`; `roll_draft(state: RunState, rng, source: str, unlocked: Set[str]) -> List[Offer]` mit `source in ("combat", "elite", "boss", "treasure")`, Größe 3 plus `draft_size`; Regeln aus Spec (kein Besitz doppelt, Elite eine Stufe besser, Boss nur EPIC+, Treasure RARE+ und nur Module, Pity nach 4); Mischung: mindestens 2 Module, falls genug verfügbar, sonst Stat-Angebote (`("max_hp", 2)`, `("rockets", 3)`, `("bombs", 1)`, `("damage", 0.08)` als dauerhafte Boni in `state.bonus_stats`).
  - `apply_offer(state, offer) -> None`, `skip_draft(state) -> None` (+10 Schrott).
  - `PRICES = {"common": 40, "rare": 70, "epic": 110, "legendary": 160}`; `@dataclass Shop(offers: List[Offer], sold: List[bool], rerolls: int = 0)`; `generate_shop(state, rng, unlocked, threat_mult: float = 1.0) -> Shop`; `price(state, offer, threat_mult=1.0) -> int` (x `shop_mult`); `can_buy(state, shop, i) -> Tuple[bool, str]`; `buy(state, shop, i, pay_hp: bool = False) -> bool` (HP-Zahlung nur mit `hp_payment`, 1 HP je 20 Schrott aufgerundet, nur wenn danach HP >= 1); `reroll_cost(shop) -> int` (15 + 10 x rerolls); `reroll(state, shop, rng, unlocked) -> bool`.
  - `DOCK_CHOICES = ("repair", "upgrade_weapon", "remove_module")`; `dock_options(state) -> List[str]` (upgrade nur unter Max-Stufe, remove nur mit Modulen); `apply_dock(state, choice: str, module_id: Optional[str] = None, repair_ratio: float = 0.5) -> None`.
  - `@dataclass EventOutcome(lines: List[str], combat: Optional[str] = None, draft: Optional[str] = None)`; `@dataclass Choice(label: str, cost: str, available: Callable[[RunState], bool], resolve: Callable[[RunState, random.Random], EventOutcome])`; `@dataclass EventDef(id: str, title: str, lines: List[str], choices: List[Choice])`; `EVENTS: List[EventDef]` (12 laut Spec, je 2 bis 3 Wahlen, mindestens eine immer verfügbar, Texte max 50 Zeichen je Zeile, max 6 Zeilen); `pick_event(state, rng, seen: Set[str]) -> EventDef`.

- [ ] **Step 1: Tests schreiben**

```python
def test_draft_never_offers_owned_and_respects_size(): ...
def test_boss_draft_is_epic_plus(): ...
def test_pity_guarantees_rare_after_four(): ...
def test_lucky_star_adds_option(): ...
def test_shop_prices_and_reroll_cost_progression(): ...
def test_blood_contract_never_kills():
    s = RunState(seed=1, ship_id="starblade", modules=["blood_contract"], hp=2, scrap=0)
    shop = Shop(offers=[Offer("module", "X", "", "epic", item_id="hollow_point")], sold=[False])
    assert not buy(s, shop, 0, pay_hp=True) and s.hp == 2
def test_dock_options_and_apply(): ...
@pytest.mark.parametrize("ev", EVENTS, ids=lambda e: e.id)
def test_every_event_resolves_every_choice_without_error(ev): ...  # mit RunState voller und leerer Ressourcen
def test_event_text_fits_screen(): ...
```

- [ ] **Step 2-4:** FAIL, implementieren, grün. **Step 5:** Commit `Draft, Shop, Dock und 12 Ereignisse`.

### Task 9: Schiffe, Bedrohung, Meta-Progression, Tagesrun, Hangar

**Files:**
- Create: `orbitstrike/run/ships.py`, `orbitstrike/run/threat.py`, `orbitstrike/run/meta.py`, `orbitstrike/run/daily.py`, `orbitstrike/scenes/hangar.py`
- Test: `tests/run/test_ships.py`, `tests/run/test_threat.py`, `tests/run/test_meta.py`, `tests/run/test_daily.py`, `tests/test_hangar_scene.py`

**Interfaces:**
- Consumes: `RunState`, `storage`, `items.all_items` (für Pakete).
- Produces:
  - `@dataclass(frozen=True) ShipDef(id, name, hp, weapon_kind, start_modules: Tuple[str, ...], speed, base_stats: Dict[str, float], unlock_cost: int, unlock_rule: Optional[str], color: int)`; `SHIPS` (4 laut Spec; `base_stats` enthält mindestens `crit_chance 0.05` und `move_speed`); `get_ship(id) -> ShipDef`; `draw_ship_preview(ship, x, y, frame)` (Grafik, je Schiff andere Silhouette).
  - `new_run(seed: int, ship_id: str, threat: int, daily: bool = False) -> RunState` (HP inkl. Bedrohung 6, Startmodule, Waffe).
  - `threat.py`: `MAX_THREAT = 8`, Funktionen `enemy_hp_mult(t)`, `extra_elite_chance(t)`, `dock_repair_ratio(t)`, `shop_mult(t)`, `enemy_bullet_speed(t)`, `start_hp_delta(t)`, `elites_two_affixes(t)`, `boss_extra_phase(t)` mit Werten aus der Spec; `describe(t) -> List[str]` (Texte für den Hangar).
  - `@dataclass MetaProgress(stardust: int = 0, ships: List[str], packs: List[str], max_threat: Dict[str, int], seen_modules: List[str], seen_enemies: List[str], seen_bosses: List[str], best: Dict[str, dict], runs: int = 0, wins: int = 0)`; `load_meta()/save_meta(meta)` über `meta.json` (robust); `STARTER_MODULES` (28 IDs, alle Tags vertreten, disjunkt zu den Paketen; Starter plus Pakete = alle 43), `MODULE_PACKS = {"pack_overload": [...5], "pack_swarm": [...5], "pack_void": [...5]}`, Kosten 200/300/400; `unlocked_modules(meta) -> Set[str]`; `stardust_for(state: RunState) -> int` (Formel Spec); `record_run(meta, state) -> int` (gutschreiben, Freischaltungen nach Regeln, gibt Staub zurück); `can_unlock(meta, kind, id) -> bool`, `unlock(meta, kind, id) -> bool`.
  - `daily.py`: `daily_seed(d: datetime.date) -> int` (`int(d.strftime("%Y%m%d"))`), `daily_ship(d) -> str` (rotiert über die 4 Schiffe nach Tag im Jahr), `DAILY_THREAT = 3`, `record_daily(score_data) / load_daily()` über `daily.json`.
  - `HangarScene(app)`: Schiffswahl mit Vorschau und Werten (gesperrte Schiffe grau mit Preis), Bedrohungswahl 0 bis freigeschaltet mit `describe`, Seed-Feld (Ziffern tippen, leer = zufällig über `random.SystemRandom`), Buttons START, DAILY RUN, UNLOCKS (Pakete und Schiffe kaufen), BACK. START ruft `app.start_run(new_run(...))` (in Task 10 gebaut; bis dahin `getattr(app, "start_run", None)`).

- [ ] **Step 1: Tests schreiben**

```python
def test_new_run_applies_ship_and_threat():
    s = new_run(1, "warden", 6); assert s.max_hp == 13 - 2 and s.weapon_kind == "laser" and "capacitor" in s.modules
def test_threat_values_monotonic(): ...
def test_stardust_formula(): ...  # Zahlen aus Spec
def test_meta_roundtrip_and_garbage(): ...
def test_win_unlocks_next_threat_per_ship(): ...
def test_hive_unlocks_on_reaching_sector_two(): ...
def test_starter_modules_cover_all_tags_and_exist(): ...  # gegen ALL_MODULE_IDS erst nach Merge von Task 6; bis dahin gegen eine Konstantenliste
def test_daily_seed_and_ship_stable(): ...
def test_hangar_locked_ship_cannot_start(): ...
```

- [ ] **Step 2-4:** FAIL, implementieren, grün; Hangar-Screenshot ansehen. **Step 5:** Commit `Schiffe, Bedrohung, Meta-Progression, Tagesrun und Hangar`.

**Ende Welle 1:** Merge der 5 Branches. Erwartete Konfliktstellen: `run/synergies.py` (Task 6 gewinnt), `run/state.py` (Task 8 Feld `bonus_stats`), `run/items.py`. Danach Querschnittstest `test_starter_modules_cover_all_tags_and_exist` gegen `ALL_MODULE_IDS` scharf schalten, `/code-review`.

---

### Task 10: RunController, Gefechts-Anbindung, Run-Szenen, Speichern und Fortsetzen

**Files:**
- Create: `orbitstrike/run/controller.py`, `orbitstrike/run/combat.py`, `orbitstrike/scenes/run_play.py`, `orbitstrike/scenes/run_summary.py`
- Modify: `orbitstrike/app.py` (`start_run`, `continue_run`, `meta`), `orbitstrike/scenes/title.py` (Menü: NEW RUN, CONTINUE RUN nur wenn `load_run()`, DAILY RUN, ARCADE, HIGHSCORES, SETTINGS, HOW TO PLAY, QUIT)
- Test: `tests/run/test_controller.py`, `tests/run/test_combat.py`

**Interfaces:**
- Consumes: alles aus Welle 0 und 1.
- Produces:
  - `combat.build_world(state: RunState, encounter: Encounter) -> World`: `World(seed=rng_for(state.seed, "combat", state.sector, state.position).randrange(2**31), director=EncounterDirector(...))`, `scrap_drops=True`, Bedrohungswerte, `apply_loadout(world, ship.base_stats + state.bonus_stats, state.modules)`, Spielerwerte aus `state` (hp, max_hp, rockets, bombs, shield, Waffe via `make_weapon`), `world.flags["phoenix_used_before"] = state.phoenix_used`, Mutator.
  - `@dataclass CombatResult(won: bool, hp: float, rockets: int, bombs: int, shield: int, scrap: int, weapon_kind: str, weapon_level: int, kills: int, elites: int, frames: int, phoenix_used: bool)`; `combat.harvest(world) -> CombatResult`; `combat.apply_result(state, result, modules) -> None` (inkl. `on_combat_end` je Modul).
  - `class RunController(app, state: RunState, meta: MetaProgress)` mit `map: SectorMap`, `choose_node(node_id)`, `combat_finished(result: CombatResult)`, `draft_done()`, `shop_done()`, `event_done(outcome: EventOutcome)`, `dock_done()`, `abandon()`, `next_scene_after_node()`. Ablauf je Knotentyp: setzt `state.position`, `state.pending`, speichert, wechselt Szene (`RunPlayScene`, `DraftScene`, `ShopScene`, `EventScene`, `DockScene` aus Task 11; bis zum Merge per Funktions-Import mit Fallback auf Rückkehr zur Karte). Nach jedem abgeschlossenen Knoten: `pending = None`, `visited += [id]`, speichern, `MapScene`. Boss besiegt: Sektor +1, neue Karte, 40 % der fehlenden HP heilen; Sektor 3 besiegt: `status="won"`, `record_run`, `clear_run`, `RunSummaryScene`. Tod: `status="lost"`, ebenso.
  - Resume: `App.continue_run()` lädt `RunState`; ist `pending` gesetzt und Kampfknoten, startet dasselbe Gefecht neu (gleicher Seed), sonst Karte. Draft-Belohnung wird erst in `draft_done` als abgeschlossen markiert (kein doppelter Draft beim Resume: `pending = {"node": id, "kind": "draft", "offers": [...]}` speichert die gewürfelten Angebote).
  - `RunPlayScene(app, controller, world)`: wie `PlayScene`, aber ohne Highscore-Pfad; Pause-Menü mit RESUME, SETTINGS, ABANDON RUN; bei `encounter_clear` 60 Frames Siegesbanner, dann `controller.combat_finished(harvest(world))`; bei Game Over nach 60 Frames ebenso mit `won=False`. HUD-Zusatz: Schrott, Modul-Kürzel-Leiste.
  - `RunSummaryScene(app, state, stardust: int)`: Sieg oder Niederlage, Sektor, Knoten, Kills, Elites, Bosse, Zeit, Module (Liste), verdienter Staub, Freischaltungen, WEITER zum Hangar.

- [ ] **Step 1: Tests schreiben**

```python
def test_full_run_headless_with_cheat_combat_reaches_victory():
    # FakeApp; Gefechte per harvest mit won=True simuliert; Drafts nehmen Angebot 0; Shops/Events/Docks überspringen
    ...
    assert ctrl.state.status == "won" and load_run() is None and meta.runs == 1

def test_save_after_every_node_and_resume_equivalence():
    # Run A ohne Unterbrechung, Run B mit save/load nach jedem Knoten: identische RunState am Ende
    ...

def test_resume_mid_combat_restarts_same_encounter():
    ...  # build_world vor und nach Resume liefert gleiche Encounter.to_dict() und gleichen World-Seed

def test_build_world_applies_state_and_harvest_roundtrip(): ...
def test_death_records_run_and_clears_save(): ...
def test_phoenix_used_persists(): ...
```

- [ ] **Step 2-4:** FAIL, implementieren, grün, Rauchtest erweitert: `tools/smoke.py --run` startet NEW RUN mit Seed 1 und spielt per DemoPilot und Auto-Auswahl 3 Knoten. **Step 5:** Commit `Run-Ablauf mit Controller, Speichern und Fortsetzen`.

### Task 11: Belohnungs-, Shop-, Ereignis- und Dock-Szenen, Modul-Icons, Run-HUD

**Files:**
- Create: `orbitstrike/icons.py`, `orbitstrike/scenes/draft.py`, `orbitstrike/scenes/shop.py`, `orbitstrike/scenes/event.py`, `orbitstrike/scenes/dock.py`, `orbitstrike/run_hud.py`
- Test: `tests/test_run_scenes.py`

**Interfaces:**
- Consumes: Task 8 Logik, `items`, Controller-Protokoll aus Task 10 (`state`, `draft_done`, `shop_done`, `event_done`, `dock_done`, `meta`).
- Produces:
  - `icons.draw_item_icon(x: float, y: float, item: ItemDef, frame: int = 0) -> None` (12x12: Form je erstem Tag, Rahmenfarbe je Seltenheit GRAY/CYAN/PINK/YELLOW, Buchstabe = erster Buchstabe des Namens), `icons.draw_offer_icon(x, y, offer, frame)`.
  - `DraftScene(app, controller, offers: List[Offer])`: 3 bis 4 Karten (Icon, Name, Seltenheit, Beschreibung umgebrochen auf Kartenbreite, Tags, Hinweis "SYNERGY 2/3" wenn ein Tag dadurch näher an die Schwelle kommt), Auswahl per Maus/Tasten, SKIP (+10 SCRAP); ruft `apply_offer` bzw. `skip_draft`, dann `controller.draft_done()`.
  - `ShopScene(app, controller, shop: Shop)`: Raster der Angebote mit Preis, gesperrt grau mit Grund aus `can_buy`, REROLL mit Kosten, PAY WITH HP-Umschalter nur mit BLOOD CONTRACT, LEAVE.
  - `EventScene(app, controller, event: EventDef)`: Titel, Text tippt sich zeilenweise auf, Wahlen mit Kosten, nicht verfügbare grau; danach Ergebnistext und WEITER, dann `controller.event_done(outcome)`.
  - `DockScene(app, controller)`: drei Optionen laut `dock_options`, bei REMOVE Modulauswahl.
  - `run_hud.draw_run_hud(world, state)`: Schrott, Modul-Icons (max 16 sichtbar, Rest "+N"), aktive Synergien, Aufblitzen bei `module_trigger`.

- [ ] **Step 1:** Tests mit Fake-Controller: jede Szene ist per Tastatur und per Mausklick bedienbar, ruft genau einmal den passenden Controller-Callback auf, Shop lehnt unbezahlbare Käufe ab, Draft-SKIP gibt Schrott, Event mit nicht verfügbarer Wahl ignoriert Klick darauf.
- [ ] **Step 2-4:** FAIL, implementieren, grün; Screenshots aller vier Szenen ansehen (Text muss in 480x360 passen, keine Überläufe). **Step 5:** Commit `Szenen für Draft, Shop, Ereignisse und Dock`.

### Task 12: Saft, Audio, Kodex

**Files:**
- Modify: `orbitstrike/audio.py` (neue Effekte), `orbitstrike/settings.py` + `orbitstrike/scenes/settings_scene.py` (Option DAMAGE NUMBERS), `orbitstrike/hud.py` (Banner)
- Create: `orbitstrike/juice.py`, `orbitstrike/scenes/codex.py`
- Test: `tests/test_juice.py`, `tests/test_codex.py`, Ergänzungen in `tests/test_audio.py`

**Interfaces:**
- Consumes: Ereignisse `crit`, `chain`, `synergy`, `elite_spawn`, `encounter_clear`, `graze`, `module_trigger`, `pickup` (kind="scrap"), `MetaProgress.seen_*`.
- Produces:
  - `juice.JuiceLayer` mit `update(world)` (liest `world.events`, erzeugt Schadenszahlen, Krit-Blitz, Synergie-Banner "SYNERGY: HEAT" 90 Frames, Elite-Spawn-Markierung) und `draw()`; `RunPlayScene` und `PlayScene` rufen sie auf (Hook in `scenes/play.py`: Attribut `self.juice` optional). Schadenszahlen nutzen das Ereignis `damage` aus Task 4.
  - Audio: Effekte für `crit`, `chain`, `synergy`, `elite_spawn`, `encounter_clear` (Jingle), `draft_open`, `buy`, `scrap`; Musik `map` (ruhig) und `shop` (locker).
  - `CodexScene(app)`: Reiter MODULES, ENEMIES, BOSSES, SHIPS; Unentdecktes als "???"; Fortschritt "23/43".

- [ ] **Step 1-4:** Tests (Juice erzeugt bei `crit` eine Zahl, Banner nur einmal je Synergie und Gefecht, Kodex zählt korrekt, Audio ignoriert weiterhin Unbekanntes), FAIL, implementieren, grün. **Step 5:** Commit `Schadenszahlen, Banner, neue Sounds und Kodex`.

**Ende Welle 2:** Merge, Rauchtest im Run-Modus, `/code-review`, Hand-Anspieltest durch den Nutzer (ein Sektor).

---

### Task 13: Simulationsbot und Balance

**Files:**
- Create: `tools/simulate_run.py`, `orbitstrike/run/bot.py`
- Modify: Zahlen in `run/threat.py`, `run/encounters.py`, `run/rewards.py`, `run/modules/*.py`, `bosses.py` (nur Werte)
- Test: `tests/run/test_bot.py`

**Interfaces:**
- Produces: `bot.RunBot(seed)` mit Entscheidungen für Karte (meidet ELITE unter 40 % HP, sonst zufällig), Draft (höchste Seltenheit, bei Gleichstand Tag mit den meisten Modulen), Shop (Reparatur unter 50 % HP, sonst günstigstes Modul), Event (erste verfügbare Wahl), Dock (Reparatur unter 60 %, sonst Waffe); Gefecht über `DemoPilot`. `simulate_run.py --runs 50 --threat 0 --ship starblade` gibt Siegquote, mittlere Dauer je Gefecht in Sekunden, Todesursachen-Verteilung nach Knotentyp und Sektor aus.
- Zielwerte (Spec, Erfolgskriterium 2): Threat 0 Starblade 30 bis 60 % Siege; Threat 8 unter 10 %; Gefechte 45 bis 90 s, Bosse 60 bis 150 s.

- [ ] **Step 1:** `test_bot_run_is_deterministic` (gleicher Seed, gleiches Ergebnis) und `test_bot_completes_or_dies_within_frame_limit`.
- [ ] **Step 2:** Simulation laufen lassen (`--runs 50` für Threat 0, 4, 8 und alle 4 Schiffe), Ergebnisse in `docs/balance/2026-xx-xx.md` festhalten.
- [ ] **Step 3:** Zahlen justieren, bis Zielwerte erreicht; jede Änderung mit Vorher/Nachher in derselben Datei.
- [ ] **Step 4:** Volle Testsuite grün. **Step 5:** Commit `Simulationsbot und Balance`.

### Task 14: Abschluss: Doku, Hilfe, Gesamtreview

**Files:**
- Modify: `README.md`, `orbitstrike/scenes/help.py`, `orbitstrike/__init__.py` (Version `3.0.0`), `pyproject.toml`
- Create: `docs/roguelike.md` (Spielerhandbuch: Knoten, Module, Synergien, Bedrohung)

- [ ] **Step 1:** README: Roguelike-Features, neue Screenshots (Karte, Draft, Gefecht mit Elites), Steuerung.
- [ ] **Step 2:** Hilfe-Szene um Seite RUN BASICS ergänzen.
- [ ] **Step 3:** `<py> -m pytest -q && uvx ruff check . && <py> tools/smoke.py 1500 && <py> tools/smoke.py --run 3000` Expected: alles grün.
- [ ] **Step 4:** `/code-review` auf den gesamten Branch gegen `weiterentwicklung`, Funde beheben.
- [ ] **Step 5:** Commit `Version 3.0: Roguelike`.

---

## Ausführung mit Opus-Agents

- Welle 0: ein Opus-Agent für Tasks 1 bis 4 nacheinander (alles hängt daran; parallele Arbeit an `world.py` würde kollidieren).
- Welle 1: fünf Opus-Agents parallel, je Worktree, Briefing = Global Constraints + eigener Task + Spec-Pfad + Commit-Hash der Basis.
- Welle 2: drei Opus-Agents parallel (10, 11, 12); Task 11 und 12 testen gegen Fake-Controller, damit sie nicht auf 10 warten.
- Welle 3: ein Opus-Agent für 13, danach 14 durch mich.
- Integration und Konfliktlösung nach jeder Welle macht die Hauptsitzung; Reviewer je Welle ist ein frischer Agent, der nur Spec, Plan und Diff sieht.
