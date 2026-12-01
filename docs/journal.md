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

## 2026-12-01

### Erledigt

1. Welle 1 freigegeben und gestartet: fünf Opus-Agents parallel, je ein Worktree, Basis 4a2ea8f.
2. Briefings je Task, globale Regeln und Ledger liegen im git-ignorierten Ordner `.superpowers/sdd/2026-11-30-roguelike/`:
   - `task-N-brief.md` (Auszug aus dem Plan)
   - `global-constraints.md` (Plan-Regeln plus Hinweise aus Welle 0, stumm testen, Git-Sperren)
   - `progress.md` (Ledger)
   - Berichte erwartet unter `task-N-report.md`

### Stand bei Feierabend

Die Agents liefen noch, bisher ohne Commit und ohne Bericht. Zuordnung der Worktrees unter `.claude/worktrees/`:

1. Task 5 (Sternenkarte): `agent-ac4d31a0242b9138e`
2. Task 6 (Module, Synergien): `agent-aeaa1249fc408b0d7`
3. Task 7 (Gefechte, Elites, Mutatoren): `agent-a7e49da344cb66c1b`
4. Task 8 (Draft, Shop, Dock, Ereignisse): `agent-aac691dfd2f6327c3`
5. Task 9 (Schiffe, Meta, Hangar): `agent-afb96a0b85ac4cdea`

### Nächste Schritte

1. Je Worktree prüfen: Commits auf dem Branch `worktree-agent-…` seit 4a2ea8f, Bericht `task-N-report.md`, uncommittete Änderungen (`git -C <worktree> status`).
2. Unvollständige Tasks neu anstoßen: Agent auf denselben Brief und Worktree setzen, vorhandenen Stand weiterführen statt neu beginnen.
3. Je Task ein frischer Reviewer (Brief, Bericht, Diff gegen 4a2ea8f).
4. Branches in `roguelike` mergen, volle Testsuite, ruff, Rauchtest (stumm), dann Gesamtreview der Welle.
5. Danach Welle 2 (Tasks 10 bis 12) erst auf Freigabe.

### Offen (unverändert)

1. Arcade-Ausbau anspielen (Balance, Lautstärke, Melodien).
2. Push nach GitHub nicht entschieden.
3. GitHub Pages aktivieren.
4. Verwaiste Worktrees aus Welle 0 (`agent-a292e41f855c8fc74`, `agent-ac94f227fbfeebc9a`) aufräumen.

## 2026-12-01 (Fortsetzung)

### Erledigt

1. Welle 1 abgeschlossen. Die Agents der ersten Session waren ohne Commit abgebrochen; neue Agents haben den vorhandenen Stand je Worktree weitergeführt.
2. Je Task ein Review, Funde nachgebessert, alles in `roguelike` gemergt:
   - Task 5 Sternenkarte (bis 18294e5)
   - Task 6 Module und Synergien (bis 1dd4257)
   - Task 7 Gefechte, Elites, Mutatoren (bis 5409e03)
   - Task 8 Draft, Shop, Dock, Ereignisse (bis 7a2aebc)
   - Task 9 Schiffe, Meta, Hangar (bis a7825ee)
3. Wichtige Korrekturen aus den Reviews:
   - Encounter-Director multipliziert die Bedrohung, statt sie zu überschreiben.
   - Ereignis-Wahlen mit HP-Preis nur verfügbar, wenn danach mindestens 1 HP bleibt.
   - EMERGENCY FIELD rettet vor PHOENIX CORE, unabhängig von der Reihenfolge.
   - FROST WAKE hinterlässt nach der Bombe 3 s ein Frostfeld; SINGULARITY zieht nun wirklich an.
   - Hangar: WASD und ESC funktionieren auf der Seed-Zeile.
4. Neue Regel: Pyxel nie sichtbar starten, immer `SDL_VIDEODRIVER=offscreen` (Screenshots gehen trotzdem). `tools/smoke.py` setzt das selbst (655e971).
5. Modulliste der Meta-Progression per Test gegen die echte Registry abgeglichen (bc16de9).
6. Gesamtreview der Welle: APPROVED mit Auflagen für Welle 2.
7. Alle Agent-Worktrees und ihre Branches aufgeräumt.

Prüfstand: 506 Tests grün, ruff sauber, Rauchtest offscreen `smoke ok`.

### Auflagen für Welle 2 (aus dem Gesamtreview)

Vollständige Übergabeliste in `.superpowers/sdd/2026-11-30-roguelike/wave-1-review.md` (git-ignoriert). Vor dem Start in Plan und Briefings festlegen:

1. Bedrohung nur an einer Stelle: `encounters.py` setzt mehr Elites und die Boss-Zusatzphase schon selbst. `threat.extra_elite_chance` und `threat.boss_hp_mult` nicht zusätzlich verdrahten (sonst Boss-HP x1.69), sondern entfernen oder als einzige Quelle nutzen.
2. Pflichtreihenfolge in `combat.build_world`: Spielerwerte und `phoenix_used_before` vor `apply_loadout` setzen; Bedrohung nur einmal (World oder Director-Konstruktor); Mutator nicht durch späteres Setzen des Kugeltempos überschreiben.
3. `run/state.py` in den Dateibesitz von Task 10: Felder für gesehene Ereignisse, Gegner, Bosse und Tagesrun-Score; `CombatResult` liefert Boss-Zahl.
4. Serialisierung: `Offer` (stat als Tupel), Rückweg für `Shop`, `get_event(id)`.
5. Resume: Draft und Shop beim Fortsetzen nicht neu würfeln (Pity), Shop-Zufall je Reroll festlegen.
6. Nur eine `MetaProgress`-Instanz (Hangar und `app.meta`), sonst überschreibt der Run Käufe aus dem Hangar.

### Offen

1. Welle 2 (Tasks 10 bis 12) erst auf Freigabe; vorher Briefings mit den Auflagen oben bauen.
2. Arcade-Ausbau anspielen (Balance, Lautstärke, Melodien).
3. Push nach GitHub nicht entschieden.
4. GitHub Pages aktivieren.

## 2026-12-01 (Welle 2)

### Erledigt

1. Bedrohung aus einer Quelle (0e4c507): Schwellen nur in `threat.py`, Wirkung nur in `encounters.py`; `extra_elite_chance` und `boss_hp_mult` entfernt.
2. Welle 2 parallel gebaut und gemergt:
   - Task 10 Controller, Gefechts-Anbindung, Speichern und Fortsetzen, Titelmenü (eed9805, 909e084)
   - Task 11 Szenen für Draft, Shop, Ereignis, Dock, Icons, Run-HUD (4b0ef61)
   - Task 12 Schadenszahlen, Banner, neue Sounds, Kodex, Option DAMAGE NUMBERS (5406020)
3. Gesamtreview Welle 2 mit echtem E2E-Durchlauf (15 Knoten, 4 Resumes): APPROVED mit Nachbesserungen, behoben in 01e6aa9:
   - Shop speichert nach Kauf und Reroll
   - Kartenmenü (ESC): RESUME, TITLE, ABANDON RUN
   - Integrationstest mit echtem Controller und echten Szenen
   - Run-HUD ohne Arcade-Score; ABANDON bucht das laufende Gefecht; kaputte run.json wird gelöscht
   - Musik aus `run/` in die Szenen verlegt; RNG für Reroll und Ereignis nur aus dem Controller
   - Rückfrage vor dem Überschreiben eines aktiven Runs
4. Festlegungen: Tagesrun-Score 100 je Knoten, 500 je Boss, 25 je Elite, 1 je Kill, 2000 für den Sieg. ANOMALY gibt zwei Drafts. DARKNESS endet mit dem Siegesbanner.

Prüfstand: 653 Tests grün, ruff sauber, Rauchtest Arcade und `--run` offscreen ok.

### Offen

1. Hand-Anspieltest durch den Nutzer: ein Sektor im Run-Modus (Plan, Ende Welle 2).
2. Danach Welle 3: Task 13 (Simulationsbot und Balance, inkl. GLASS-CANNON-Anzeige der HP und Balance-Punkte aus `wave-1-review.md`), dann Task 14 (Doku, Hilfe, Gesamtreview).
3. Arcade-Ausbau anspielen, Push nach GitHub, GitHub Pages: unverändert offen.

## 2026-12-01 (Welle 3, Version 3.0)

### Erledigt

1. Task 13 Simulationsbot und Balance (2758a7c, 0d19c1c, 058b01d, 7fc0c78, 1cdbbb3):
   - `run/bot.py` spielt Runs über den echten Controller, `tools/simulate_run.py` misst Siegquote, Dauer, Todesursachen
   - Gefechte länger (Budget 14 + 6 je Sektor, 4 Wellen, mehr Abstand), Bosse im Run mit eigenem HP-Faktor, Bedrohung 6 nun -3 Max-HP
   - GLASS CANNON: effektive Max-HP in Anzeige, Reparaturen und HP-Preisen
   - Gegner-IDs fortlaufend statt Speicheradresse (Determinismus)
2. Task 14 (b35eba1, f5092a1): Absturz im ersten Frame von Draft, Shop, Event und Dock behoben (beim Screenshot gefunden); README mit Run-Modus und Screenshots, Spielerhandbuch `docs/roguelike.md`, Hilfeseite RUN BASICS, Version 3.0.0.
3. Gesamtreview gegen `weiterentwicklung`: 8 Funde, behoben in d5a92c2 (Wellen-Timeout übersprang eine Welle, OVERCLOCK beim Blaster wirkungslos, REGENERATING halbiert, EMERGENCY FIELD verpuffte beim Start, Schrott-Farming an Bossdrohnen, unbekanntes Schiff in run.json, Schadenszahlen an geschützten Bossen, Hinweis Schwierigkeit im Run).

Prüfstand: 684 Tests grün, ruff sauber, Rauchtests ok. Balance (50 Runs): STARBLADE Bedrohung 0 40 % Siege, Bedrohung 8 6 %, Gefechte 41 bis 51 s, Bosse 55 bis 80 s. Details in `docs/balance/2026-12-01.md`.

### Offen

1. Hand-Anspieltest im Run-Modus (Siegquote und Dauer stammen vom DemoPilot, Schrottüberschuss beobachten).
2. EMBER zu schwach (0 bis 6 % Siege), Sektor-1-Boss knapp unter 60 s.
3. Push nach GitHub, GitHub Pages, Merge von `roguelike` nach `weiterentwicklung`/`main`: nicht entschieden.
