# OrbitStrike Roguelike: Design

Stand 2026-11-30. Grundlage ist Branch `weiterentwicklung` (Commit d6ac6a5): Arcade-Shooter mit 7 Gegnertypen, 5 Bossen, 5 Waffen, 7 Power-ups, Audio, Menüs, Highscores.

## Vision

Aus dem Arcade-Shooter wird ein Run-basiertes Roguelike: Jeder Run ist eine Reise durch 3 Sektoren auf einer verzweigten Sternenkarte. Kurze, intensive Gefechte (45 bis 90 s) wechseln sich mit Entscheidungen ab: welche Route, welches Modul, kaufen oder sparen, Risiko im Ereignis eingehen oder nicht. Builds entstehen aus Modulen mit Tags, die sich gegenseitig verstärken (Synergien). Tod ist endgültig, aber jeder Run bringt Sternenstaub für dauerhafte Freischaltungen. Ein Run dauert 25 bis 35 Minuten.

Die Hitze-Mechanik aus V1 bleibt der Kern und wird zum Build-Thema (Module, die vom Überhitzen profitieren).

Der Arcade-Modus bleibt als eigener Menüpunkt erhalten.

## Run-Ablauf

1. Hangar: Schiff wählen, Bedrohungsstufe wählen, optional Seed eingeben oder Tagesrun.
2. Sektorkarte: 7 Reihen plus Bossreihe, der Spieler wählt jeweils einen verbundenen Knoten in der nächsten Reihe.
3. Knoten abarbeiten, danach zurück zur Karte.
4. Sektorboss besiegt: nächster Sektor (volle Reparatur um 40 % der fehlenden HP).
5. Boss von Sektor 3 besiegt: Sieg. Tod: Run-Zusammenfassung, Sternenstaub gutschreiben.

Zwischen zwei Knoten wird der Run gespeichert. Menüpunkt "CONTINUE RUN" setzt auf der Karte fort; ein abgebrochenes Gefecht beginnt neu.

## Knotentypen

| Typ | Symbol | Inhalt |
|---|---|---|
| COMBAT | Schwert | 3 Wellen, danach Draft |
| ELITE | Totenkopf | Wellen + 1 bis 2 Elite-Gegner, seltener Draft |
| SHOP | Münze | Module, Waffe, Reparatur, Munition |
| EVENT | Fragezeichen | Textereignis mit Wahl |
| DOCK | Schraubenschlüssel | Reparieren, Waffe +1 oder Modul ausbauen |
| TREASURE | Truhe | garantiert 1 Modul seltener+ |
| ANOMALY | Spirale | Gefecht mit Mutator, doppelte Belohnung |
| BOSS | Krone | Sektorboss, danach Boss-Draft (episch+) |

Kartenregeln je Sektor: Reihe 0 nur COMBAT; ELITE nicht in Reihe 0 und 1; mindestens 1 SHOP und 1 EVENT; Reihe 6 komplett DOCK; Reihe 3 enthält mindestens 1 TREASURE; nie zwei SHOP direkt hintereinander auf einem Pfad; 4 Spalten, 3 bis 4 Startknoten, jeder Knoten hat 1 bis 3 Nachfolger, keine sich kreuzenden Kanten.

## Gefechte

Ein Gefecht ist ein `Encounter`: Biom, Liste von Wellen im bestehenden Director-Skriptformat `(startframe, typ, anzahl, muster, params)`, Gegnerlevel, Elite-Liste, optional Mutator. Der Generator kauft Wellen aus einem Bedrohungsbudget (Punkte je Gegnertyp), damit Gefechte variieren, aber fair bleiben. Gefecht endet, wenn alle Wellen gespawnt und alle Gegner tot sind (Planeten zählen nicht).

Biome:
1. Sektor 1 OUTER RIM: drifter, fighter, diver, asteroid. Bosse: Galaxy Core oder Pirate Captain.
2. Sektor 2 MINEFIELD NEBULA: minelayer, shieldbearer, gunship, asteroid, fighter. Bosse: Swarm Mother oder Iron Bastion.
3. Sektor 3 VOID EXPANSE: alle Typen, mehr Elites. Boss: Void Phantom mit zusätzlicher Phase.

Elite-Affixe (Elite = normaler Gegner mit 3x HP, Umrandung, 1 bis 2 Affixe):
ARMORED (nimmt 40 % weniger Schaden, Krits voll), SWIFT (+60 % Tempo und Feuerrate), SPLITTING (zerfällt in 2 Kopien mit 30 % HP), WARDING (Nachbarn im Radius 60 erhalten Schild), VENGEFUL (Ring aus 10 Kugeln beim Tod), REGENERATING (2 % HP pro Sekunde).

Mutatoren für ANOMALY: DARKNESS (Sichtradius um den Spieler), FAST FORWARD (alles 25 % schneller), GLASS (Spieler und Gegner nehmen doppelten Schaden), BULLET RAIN (zusätzliche Kugeln von oben), MAGNETIC (Pickups fliehen statt angezogen zu werden).

## Belohnungen und Ökonomie

Schrott (SCRAP) ist die Run-Währung: fällt als Pickup von Gegnern (Elites 5x), Gefechtsabschluss +15 bis 25. Draft nach jedem Gefecht: 1 aus 3 Optionen (Modul, Waffenstufe +1, Waffenwechsel, Werte-Boost wie +2 Max-HP), Überspringen gibt 10 Schrott. Seltenheiten: COMMON 60 %, RARE 30 %, EPIC 9 %, LEGENDARY 1 % (Elite verschiebt um eine Stufe, Boss nur EPIC+). Module, die schon im Besitz sind, erscheinen nicht erneut. Pity: nach 4 Drafts ohne RARE+ ist die nächste Option garantiert RARE+.

Dock: genau eine Wahl aus Reparieren (50 % der Max-HP), Waffenstufe +1 oder ein Modul ausbauen (z. B. GLASS CANNON loswerden).

Shop: 3 Module, 1 Waffenangebot, Reparatur (3 HP), 3 Raketen, 1 Bombe; Preise COMMON 40, RARE 70, EPIC 110, LEGENDARY 160; Reroll 15, jedes weitere +10.

## Module (43)

Tags: HEAT, KINETIC, ROCKET, DRONE, SHIELD, VOLT, CRYO, SCRAP. Rarity in Klammern (C, R, E, L).

HEAT: THERMAL CORE (C) +25 % Schaden bei Hitze über 50 %; HEAT SINK (C) Hitzeaufbau -20 %; COOLANT LOOP (C) Abkühlen +40 %; OVERCLOCK (R) Feuerrate +30 %, Hitze +30 %; VENT NOVA (R) Überhitzen löst Schockwelle aus (Radius 80, 6 Schaden, löscht Kugeln); EMBER ROUNDS (E) Treffer bei Hitze über 70 % setzen Brand.
KINETIC: TUNGSTEN TIPS (C) +1 Durchschlag; TARGETING LENS (C) +10 % Krit; HOLLOW POINT (R) Krit-Schaden +100 %; RAIL ACCELERATOR (R) Projektiltempo +40 %, Schaden +15 %; TWIN BARREL (R) +2 Projektile je Salve, Schaden -15 %; SPLIT CHAMBER (E) jeder 4. Treffer teilt sich in 3 Splitter.
ROCKET: AMMO PRINTER (C) alle 8 s +1 Rakete; PAYLOAD PLUS (C) Raketenschaden +50 %, Radius +30 %; KILL RELOAD (R) Elite-Abschuss +2 Raketen; MICRO MISSILES (R) Raketen teilen sich in 3; CLUSTER BOMB (E) Bombe setzt 6 Suchraketen frei.
DRONE: WINGMAN (C) Drohne schießt mit 25 % Schaden; ORBIT SAW (R) kreisende Klinge mit Kontaktschaden; INTERCEPTOR (R) Drohne schießt alle 2 s eine Gegnerkugel ab; REPAIR BOT (R) +1 HP nach jedem Gefecht; DRONE LINK (E) Drohnen +50 % Schaden, Schiff +5 % je Drohne.
SHIELD: CAPACITOR (C) jedes Gefecht startet mit 1 Schildladung; OVERSHIELD (R) Max-Schild +1, lädt alle 20 s; REFLECTOR (R) Schildtreffer werfen 5 Kugeln zurück; GRAZE CORE (R) knapp verfehlende Kugeln kühlen 2 Hitze und geben Schrott; EMERGENCY FIELD (E) unter 30 % HP einmal je Gefecht 3 s unverwundbar plus Kugeln löschen.
VOLT: ARC EMITTER (C) 15 % Chance auf Kettenblitz (3 Ziele, 2 Schaden); STATIC BUILD (R) jeder 10. Treffer entlädt Blitz; TESLA HULL (R) Gegnerkontakt löst Blitz aus, Kontaktschaden -50 %; STORM CELL (E) Blitze springen auf +2 Ziele und können kritisch treffen.
CRYO: CRYO ROUNDS (C) 20 % Chance Verlangsamung 2 s; SHATTER (R) verlangsamte Gegner nehmen +40 % Schaden; FROST WAKE (R) Bombe friert alle Gegner 3 s ein; ABSOLUTE ZERO (E) Abschuss verlangsamter Gegner verlangsamt Nachbarn.
SCRAP: SALVAGE MAGNET (C) Pickup-Radius +60 %, Schrott +20 %; BOUNTY CHIP (C) Elites geben doppelten Schrott; COMPOUND INTEREST (R) Gefechtsbeginn +10 % Schrott (max 25); BLOOD CONTRACT (E) im Shop mit HP statt Schrott zahlen (1 HP je 20 Schrott).
Ohne Tag: GLASS CANNON (R) Schaden +50 %, Max-HP -40 %; LUCKY STAR (E) Draft zeigt 4 Optionen; PHOENIX CORE (L) einmal je Run bei Tod mit 50 % HP weiter; SINGULARITY (L) Bombe wird zum schwarzen Loch, das 4 s Gegner und Kugeln einsaugt.

Synergien (ab 3 Modulen desselben Tags, Banner "SYNERGY: HEAT"):
HEAT: Überhitzen sperrt nur 1 s statt bis Hitze 0. KINETIC: +1 Durchschlag. ROCKET: alle 25 Abschüsse +1 Rakete. DRONE: +1 Wingman. SHIELD: Schild lädt alle 15 s. VOLT: Blitze +2 Ziele. CRYO: 3. Verlangsamung friert 1,5 s ein. SCRAP: Shop -20 %.

## Schiffe

| Schiff | HP | Waffe | Startmodul | Freischaltung |
|---|---|---|---|---|
| STARBLADE | 10 | Blaster | keins | Start |
| EMBER | 11 | Spread | THERMAL CORE | 300 Staub |
| WARDEN | 13 | Laser | CAPACITOR | 500 Staub |
| HIVE | 8 | Swarm | WINGMAN | Sektor 2 erreichen |

Tempo: EMBER 1.1, WARDEN 0.85, sonst 1.0. EMBER zusätzlich Kugeltempo x2.2 und Schaden x1.2 (Balance 2026-12-01, vorher 9 HP ohne Boni).

## Meta-Progression

Sternenstaub je Run: 10 je Gefecht, 25 je Elite, 60 je Boss, x(1 + 0,15 x Bedrohung). Ausgaben im Hangar: Schiffe, Modul-Pakete (je Paket 5 neue Module in den Pool; zum Start sind 28 der 43 freigeschaltet, 3 Pakete schalten die übrigen 15 frei), Bedrohungsstufen werden durch Siege freigeschaltet (Sieg auf Stufe n schaltet n+1 frei). Keine dauerhaften Werte-Boni, damit Runs fair bleiben.

Bedrohung 0 bis 8, kumulativ: 1 Gegner +15 % HP; 2 mehr Elites; 3 Docks reparieren 30 % statt 50 %; 4 Shop +25 %; 5 Gegnerkugeln +15 % Tempo; 6 Start mit -3 Max-HP (Balance 2026-12-01, vorher -2); 7 Elites haben immer 2 Affixe; 8 Bosse +1 Phase (alle Phasenschwellen verdichtet, HP +30 %).

Statistik und Kodex: entdeckte Module, Gegner, Bosse; Bestwerte je Schiff.

## Tagesrun

Seed = Datum (YYYYMMDD), festes Schiff (rotiert), Bedrohung 3, eigene Bestenliste in `daily.json`.

## Ereignisse (12)

Datengetrieben, jede Wahl mit sichtbarem Preis: DERELICT FREIGHTER, SMUGGLER, WORMHOLE, ANCIENT BEACON, REFUGEE SHIP, ROGUE AI, SOLAR FLARE, BLACK MARKET SURGEON, GRAVEYARD OF SHIPS, PIRATE TOLL, CRYSTAL NURSERY, MIRROR SHIP. Beispiel DERELICT FREIGHTER: "Durchsuchen" 60 %: Modul RARE, 40 %: Elite-Gefecht; "Schrott bergen" +30 Schrott; "Weiterfliegen".

## Feedback und Saft

Hit-Stop 3 Frames bei Krit-Abschuss eines Elites und Bosstreffer unter 10 % HP; Schadenszahlen (abschaltbar); Krit-Treffer gelb mit größerer Zahl; Synergie-Banner; Modul-Icons als generierte 12x12-Glyphen (Form je Tag, Farbe je Seltenheit, Buchstabe); neue Soundeffekte für Draft, Kauf, Synergie, Elite-Spawn, Krit.

## Nicht im Umfang

Online-Bestenlisten, Koop, Story-Kampagne, neue Bosse (die 5 bestehenden werden auf die Sektoren verteilt).

## Erfolgskriterien

1. Ein vollständiger Run (3 Sektoren) ist headless per Bot durchspielbar und deterministisch je Seed.
2. Der Simulationsbot gewinnt auf Bedrohung 0 mit dem Start-Schiff in 30 bis 60 % der Seeds und auf Bedrohung 8 in unter 10 %.
3. Kein Modul ist ohne Wirkung; jedes hat mindestens einen Test.
4. Fortsetzen eines gespeicherten Runs ergibt denselben Zustand wie ohne Unterbrechung.
5. Alle bisherigen Funktionen (Arcade, Highscores, Settings) funktionieren weiter.
