# Journal

## 2026-11-30

### Erledigt

1. Arcade-Ausbau auf Branch `weiterentwicklung` (Stand d6ac6a5, lokal, nicht gepusht):
   - Paketstruktur statt Einzelskript
   - 7 Gegnertypen, 5 Stages mit Wellen und 5 Bosse mit Phasen
   - 5 Waffen und 7 Power-ups
   - eigene Chiptune-Musik und Soundeffekte
   - Menüs, Einstellungen, Highscores, HUD
   - pyproject.toml, CI (Python 3.9 und 3.12, ruff), Web-Build für GitHub Pages, neue README
2. Roguelike-Design und Umsetzungsplan geschrieben (a8eec2d):
   - `docs/superpowers/specs/2026-11-30-roguelike-design.md`
   - `docs/superpowers/plans/2026-11-30-roguelike.md`
3. Branch `roguelike` von `weiterentwicklung` abgezweigt.
4. Welle 0 (Tasks 1 bis 4) von einem Opus-Agent umgesetzt und gemergt: Szenen-Paket, `RunState` mit `rng_for`, `StatBlock`, `HookBus`, Statuseffekte, Krit, Graze, Schrott, Verbündete, Hit-Stop, Modul-Registry.
5. Arcade-Modus nachweislich unverändert, abgesichert durch Fingerprint-Test über Seeds und rng-Zustand.
6. Nachbesserungen:
   - Wackeln mit eigenem `draw_rng`
   - `apply_loadout` mehrfach aufrufbar
   - 9 Review-Funde behoben (76f2ee9)
7. Tests und Skripte laufen stumm: Umgebungsvariable `ORBITSTRIKE_MUTE=1`, `tools/smoke.py` setzt sie selbst.

Prüfstand: 261 Tests grün, ruff sauber, Rauchtest `smoke ok`.

### Entscheidungen

1. 3 Sektoren, keine dauerhaften Werte-Boni in der Meta-Progression, keine neuen Bosse.
2. Die 5 bestehenden Bosse werden auf die Sektoren verteilt.
3. 43 Module: 28 zum Start, 3 Pakete mit je 5 zum Freischalten.
4. `world.py` und `entities.py` sind ab Welle 1 für Agents tabu. Alle Einhängepunkte stehen bereits.
5. Abweichungen der Welle 0 vom Plan stehen im Agent-Bericht. Die wichtigsten:
   - `rocket_damage` und `rocket_radius` wirken in `add_player_bullet`.
   - `add_player_bullet(b, scale=True)` hat den neuen Parameter `scale`.
   - `Player.move(inp, speed)` bekommt das Tempo als Parameter.
   - `clear_run` schreibt `null` statt die Datei zu löschen.

### Hinweise für Welle 1 (in die Briefings übernehmen)

1. Task 10: Schiffswerte und Draft-Boni mit `stats.combine_base(ship_base, bonus)` kombinieren, kein Dict-Merge. `world.scrap = state.scrap` setzt nur Task 10.
2. Task 7: Affix-Hooks je Gegner (`source=f"affix_{id(enemy)}"`) beim Tod des Gegners per `off_source` abmelden.
3. Task 6: SINGULARITY kann die normale Bombe nur ergänzen, nicht ersetzen.
4. Zusätzliche Einhängepunkte aus Welle 0:
   - World: `enemy_tempo`, `enemy_damage_mult`, `elite_kills`, `boss_kills`, `modules`, `add_ally`
   - Enemy: `damage_mult`, `ward`, `tempo`
   - Projektile: `Bullet.source`, `Rocket.source`
   - Flags: `overheat_lock`, `pickup_repel`, `damage_events`
   - Overlay: `director.draw_overlay(world)`
   - Ereignisse: `ward_block`, `player_saved`
5. Jedes Briefing enthält die Regel: Spielfenster nur mit `ORBITSTRIKE_MUTE=1`.

### Offen

1. Welle 1 starten, sobald der Nutzer es freigibt:
   - Tasks 5 bis 9
   - fünf Opus-Agents parallel, je ein Worktree
   - Basis-Commit 76f2ee9 auf `roguelike`
2. Arcade-Ausbau anspielen: Balance, Lautstärke und Melodien sind bisher nur rechnerisch geprüft.
3. Push nach GitHub ist noch nicht entschieden: eigener Branch für einen Pull Request oder direkt nach `main`.
4. GitHub Pages für den Web-Build in den Repo-Einstellungen aktivieren (Quelle "GitHub Actions").
5. Aufräumen: Unter `.claude/worktrees/` liegen zwei verwaiste Agent-Worktrees, einer davon gesperrt. Beide sind gemergt und können weg.
