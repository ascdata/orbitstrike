"""Balance-Simulation: der RunBot spielt viele Runs headless und fasst die Ergebnisse zusammen.

Aufruf: python tools/simulate_run.py --runs 50 --threat 0 --ship starblade [--seed 1] [--jobs 4]
        --threat und --ship nehmen auch Listen ("0,4,8", "all").

Ausgabe je Konfiguration: Siegquote, mittlere Dauer je Gefecht in Sekunden nach Knotentyp
(nur gewonnene Gefechte, ohne Siegesbanner), Todesursachen nach Knotentyp und Sektor.
Öffnet kein Fenster, spielt keinen Ton und schreibt Spielstände nur in ein Wegwerfverzeichnis.

Reproduzierbarkeit: Gegner-IDs sind Speicheradressen (Entity.id = id(self)), und davon hängen
Kugeltreffer und Affix-Hooks ab. Deshalb startet das Skript sich mit festem PYTHONHASHSEED neu
und spielt jeden Run in einem frisch gestarteten Prozess (spawn, nicht fork: ein Fork übernähme
die je nach Ablauf verschiedene Speicherbelegung des Elternprozesses); so ergibt derselbe Aufruf
dieselben Zahlen.
"""
from __future__ import annotations

import atexit
import os
import shutil
import sys
import tempfile

# Fester Hash-Seed, sonst schwankt die Speicherbelegung und mit ihr das Ergebnis
if os.environ.get("PYTHONHASHSEED") != "0":
    os.environ["PYTHONHASHSEED"] = "0"
    os.execv(sys.executable, [sys.executable] + sys.argv)

# Vor jedem Import: stumm, unsichtbar, nie echte Spielstände anfassen
os.environ["ORBITSTRIKE_MUTE"] = "1"
os.environ["SDL_VIDEODRIVER"] = "offscreen"
_HOME = tempfile.mkdtemp(prefix="orbitstrike-sim-")
os.environ["ORBITSTRIKE_HOME"] = _HOME
atexit.register(shutil.rmtree, _HOME, True)

import argparse  # noqa: E402
import time  # noqa: E402
from collections import Counter  # noqa: E402
import multiprocessing  # noqa: E402
from pathlib import Path  # noqa: E402
from typing import List, Tuple  # noqa: E402

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from orbitstrike.run.bot import BotResult, run_bot, summarize_combats  # noqa: E402
from orbitstrike.config import FPS  # noqa: E402
from orbitstrike.run.ships import SHIP_IDS  # noqa: E402

NODE_ORDER = ("combat", "elite", "anomaly", "event", "boss")


def _job(args: Tuple[int, str, int]) -> BotResult:
    seed, ship, threat = args
    # je Run eigenes Verzeichnis, damit sich parallele run.json nicht überschreiben
    with tempfile.TemporaryDirectory(prefix="orbitstrike-sim-") as home:
        os.environ["ORBITSTRIKE_HOME"] = home
        return run_bot(seed, ship, threat)


def _parse_list(text: str, allowed: Tuple[str, ...]) -> List[str]:
    if text == "all":
        return list(allowed)
    return [t.strip() for t in text.split(",") if t.strip()]


def report(results: List[BotResult], ship: str, threat: int) -> str:
    n = len(results)
    wins = sum(r.won for r in results)
    lines = [f"## {ship.upper()} THREAT {threat}: {n} RUNS",
             f"wins {wins}/{n} = {100 * wins / max(1, n):.0f} %"]
    timeouts = sum(r.timeout for r in results)
    if timeouts:
        lines.append(f"timeouts {timeouts}")
    durations = summarize_combats(results)
    parts = []
    for kind in NODE_ORDER:
        if kind in durations:
            secs, count = durations[kind]
            parts.append(f"{kind} {secs:.0f} s (n={count})")
    lines.append("combat seconds: " + ", ".join(parts))
    by_sector = []
    for sector in (1, 2, 3):
        frames = [c.frames for r in results for c in r.combats
                  if c.won and c.sector == sector and c.node_kind == "boss"]
        if frames:
            by_sector.append(f"s{sector} {sum(frames) / len(frames) / FPS:.0f} s (n={len(frames)})")
    if by_sector:
        lines.append("boss seconds: " + ", ".join(by_sector))
    earned = sum(r.scrap_earned for r in results) / max(1, n)
    left = sum(r.scrap_left for r in results) / max(1, n)
    nodes = sum(r.nodes for r in results) / max(1, n)
    per_node = earned / nodes if nodes else 0.0
    lines.append(f"per run: scrap earned {earned:.0f} ({per_node:.1f} per node), scrap left {left:.0f}, nodes {nodes:.1f}")
    deaths = Counter((r.death_node, r.death_sector) for r in results if not r.won and r.death_node)
    if deaths:
        text = ", ".join(f"{k} s{s}: {v}" for (k, s), v in sorted(deaths.items(), key=lambda kv: (kv[0][1], kv[0][0])))
        lines.append("deaths: " + text)
    sectors = Counter(r.sector for r in results if not r.won)
    if sectors:
        lines.append("lost in sector: " + ", ".join(f"{s}: {v}" for s, v in sorted(sectors.items())))
    return "\n".join(lines)


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--runs", type=int, default=50)
    ap.add_argument("--threat", default="0", help="Stufe oder Liste, z. B. 0,4,8")
    ap.add_argument("--ship", default="starblade", help="Schiff, Liste oder all")
    ap.add_argument("--seed", type=int, default=1, help="erster Seed, danach fortlaufend")
    ap.add_argument("--jobs", type=int, default=1, help="parallele Prozesse")
    args = ap.parse_args()

    ships = _parse_list(args.ship, SHIP_IDS)
    threats = [int(t) for t in _parse_list(args.threat, ())]
    for ship in ships:
        if ship not in SHIP_IDS:
            ap.error(f"unbekanntes Schiff {ship!r}")
    configs = [(ship, threat) for threat in threats for ship in ships]
    jobs = [(args.seed + i, ship, threat) for ship, threat in configs for i in range(args.runs)]
    start = time.time()
    # jeder Run in einem frischen Prozess: gleiche Ausgangslage, gleiches Ergebnis
    ctx = multiprocessing.get_context("spawn")
    with ctx.Pool(max(1, args.jobs), maxtasksperchild=1) as pool:
        results = pool.map(_job, jobs, chunksize=1)
    for ship, threat in configs:
        subset = [r for r in results if r.ship == ship and r.threat == threat]
        print(report(subset, ship, threat))
        print()
    print(f"elapsed {time.time() - start:.0f} s")


if __name__ == "__main__":
    main()
