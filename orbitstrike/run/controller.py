"""Ablauf eines Runs: Karte, Knoten betreten und abschließen, Speichern, Fortsetzen, Run-Ende.

Der Controller hält RunState, MetaProgress und die Karte des aktuellen Sektors. Szenen sprechen
nur über dieses Protokoll mit dem Run: state, meta, map, choose_node, combat_finished,
draft_done, shop_done, event_done, dock_done, abandon.

Speichern: beim Betreten eines Knotens steht in state.pending, was gerade läuft; nach jedem
abgeschlossenen Knoten ist pending None. Formen von pending:
- {"node", "kind": "combat", "combat": Gefechtsart, "then": [Draft-Quellen danach]}
- {"node", "kind": "draft", "source", "offers": [...], "then": [...]}
- {"node", "kind": "shop", "shop": {...}}
- {"node", "kind": "event", "event": Ereignis-ID}
- {"node", "kind": "dock"}
Ein fortgesetztes Gefecht beginnt neu (gleicher Seed, gleicher Encounter), ein Draft zeigt
dieselben Angebote (nie neu würfeln, sonst zählt Pity doppelt), ein Ereignis mit Gefecht wird
nicht neu aufgelöst.

Szenen aus Task 11 (Draft, Shop, Ereignis, Dock) werden per Import mit Rückfall eingebunden:
fehlen sie oder ist auto gesetzt, wählt der Controller selbst (Draft: Angebot 0, Shop: gehen,
Ereignis: letzte verfügbare Wahl, Dock: reparieren). Die Szenen wenden die Wahl selbst an
(apply_offer, skip_draft, buy, reroll, resolve_choice, apply_dock); draft_done, shop_done,
event_done und dock_done sind reine Abschlussmeldungen, der Controller bucht nichts nach.
Persistenz macht allein der Controller; der Shop meldet Kauf und Reroll über save_shop(shop).
Zufall für Shop-Reroll und Ereignis liefert nur der Controller (reroll_rng, event_rng).
Musik wählen die Szenen selbst (MapScene, ShopScene); unter run/ wird nie Audio angesprochen.
"""
from __future__ import annotations

import dataclasses
import importlib
import random
from typing import TYPE_CHECKING, Any, Dict, List, Optional

from . import meta as M
from . import threat as T
from .combat import CombatResult, apply_result, build_world
from .daily import record_daily
from .dock import apply_dock
from .encounters import KINDS as COMBAT_KINDS
from .encounters import Encounter, generate_encounter
from .events import EventDef, EventOutcome, pick_event, resolve_choice
from .mapgen import SectorMap, generate_map
from .persist import get_event, offer_from_dict, offer_to_dict, shop_from_dict, shop_to_dict
from .rewards import SOURCES, Offer, apply_offer, roll_draft, skip_draft
from .rng import rng_for
from ..weapons import WEAPON_KINDS
from .ships import SHIP_IDS
from .shop import Shop, generate_shop
from .state import RunState, clear_run, effective_max_hp, heal, load_run, save_run

if TYPE_CHECKING:  # pragma: no cover
    from ..world import World

# Draft-Quellen nach einem gewonnenen Gefecht je Knotentyp. ANOMALY: doppelte Belohnung
NODE_DRAFTS: Dict[str, List[str]] = {
    "combat": ["combat"],
    "elite": ["elite"],
    "anomaly": ["combat", "combat"],
    "boss": ["boss"],
}
LAST_SECTOR = 3
BOSS_HEAL = 0.4          # nach einem Boss: 40 % der fehlenden HP

# Szenen aus Task 11: Modul und Klasse; Signatur (app, controller, *args)
SCENES: Dict[str, tuple] = {
    "draft": ("orbitstrike.scenes.draft", "DraftScene"),
    "shop": ("orbitstrike.scenes.shop", "ShopScene"),
    "event": ("orbitstrike.scenes.event", "EventScene"),
    "dock": ("orbitstrike.scenes.dock", "DockScene"),
}
PENDING_KINDS = ("combat", "draft", "shop", "event", "dock")

# Fehler, an denen kaputte run.json-Daten erkannt werden
BROKEN = (KeyError, TypeError, ValueError, AttributeError, IndexError)


def daily_score(state: RunState) -> int:
    """Punkte im Tagesrun: Fortschritt zählt am meisten, Kämpfen gibt Feinschliff.

    100 je abgeschlossenem Knoten, 500 je besiegtem Boss, 25 je Elite-Abschuss, 1 je Abschuss,
    2000 für den Sieg.
    """
    c = state.counters
    score = (100 * c.get("nodes", 0) + 500 * c.get("bosses", 0) + 25 * c.get("elites", 0)
             + c.get("kills", 0))
    if state.status == "won":
        score += 2000
    return max(0, int(score))


class RunController:
    def __init__(self, app: Any, state: RunState, meta: M.MetaProgress, auto: bool = False) -> None:
        self.app = app
        self.state = state
        self.meta = meta
        self.auto = auto                      # True: Task-11-Szenen nie öffnen, selbst wählen (Bot, Rauchtest)
        self.scene_overrides: Dict[str, Any] = {}   # Szenenklassen ersetzen (Tests)
        self.unlocked = M.unlocked_modules(meta)
        self.stardust = 0
        self.unlocks: List[str] = []
        self.map = self._load_map()

    # ------------------------------------------------------------------ Aufbau

    def _load_map(self) -> SectorMap:
        s = self.state
        if s.map_data is None:
            smap = generate_map(s.seed, s.sector, s.threat)
            s.map_data = smap.to_dict()
            return smap
        smap = SectorMap.from_dict(s.map_data)
        if smap.sector != s.sector:
            raise ValueError("Karte passt nicht zum Sektor")
        for node in smap.nodes.values():
            for nid in node.next:
                if nid not in smap.nodes:
                    raise ValueError(f"Kante zu unbekanntem Knoten {nid!r}")
        if s.position is not None and s.position not in smap.nodes:
            raise ValueError(f"Position {s.position!r} nicht auf der Karte")
        return smap

    @classmethod
    def resume(cls, app: Any, meta: M.MetaProgress, auto: bool = False,
               scene_overrides: Optional[Dict[str, Any]] = None, start: bool = True) -> Optional["RunController"]:
        """Gespeicherten Run laden und die passende Szene öffnen. None, wenn es keinen brauchbaren Run gibt."""
        state = load_run(known_modules=set(M.ALL_MODULE_IDS))
        if state is None or state.status != "active":
            cls._discard_unusable()
            return None
        try:
            ctrl = cls(app, state, meta, auto=auto)
            ctrl._check_pending()
        except BROKEN:
            cls._discard_unusable()
            return None
        if scene_overrides:
            ctrl.scene_overrides = dict(scene_overrides)
        if start:
            ctrl.resume_scene()
        return ctrl

    @staticmethod
    def _discard_unusable() -> None:
        """Unbrauchbaren Spielstand verwerfen, damit der Titel CONTINUE RUN nicht mehr anbietet."""
        if load_run() is not None:
            clear_run()

    def begin(self) -> None:
        """Neuen Run starten: speichern und zur Karte."""
        self.save()
        self.app.change(self.next_scene_after_node())

    def save(self) -> None:
        save_run(self.state)

    # ------------------------------------------------------------------ Szenen

    def _scene(self, name: str) -> Any:
        if name in self.scene_overrides:
            return self.scene_overrides[name]
        if self.auto:
            return None
        module_name, class_name = SCENES[name]
        try:
            module = importlib.import_module(module_name)
        except ImportError:
            return None
        return getattr(module, class_name, None)

    def next_scene_after_node(self) -> Any:
        from ..scenes.map import MapScene

        return MapScene(self.app, self)

    def resume_scene(self) -> None:
        """Szene zum gespeicherten Stand öffnen."""
        p = self.state.pending
        if p is None:
            self.app.change(self.next_scene_after_node())
            return
        kind = p["kind"]
        if kind == "combat":
            self._launch_combat()
        elif kind == "draft":
            self._open_draft([offer_from_dict(o) for o in p["offers"]])
        elif kind == "shop":
            self._open_shop(shop_from_dict(p["shop"]))
        elif kind == "event":
            self._open_event(get_event(p["event"]))
        else:
            self._open_dock()

    def _check_pending(self) -> None:
        """Kaputtes pending, unbekanntes Schiff oder unbekannte Waffe wirft einen der BROKEN-Fehler."""
        if self.state.ship_id not in SHIP_IDS:
            raise ValueError(f"unbekanntes Schiff {self.state.ship_id!r}")
        if self.state.weapon_kind not in WEAPON_KINDS:
            raise ValueError(f"unbekannte Waffe {self.state.weapon_kind!r}")
        p = self.state.pending
        if p is None:
            return
        if p["node"] not in self.map.nodes or p["kind"] not in PENDING_KINDS:
            raise ValueError("pending ungültig")
        if self.state.position != p["node"]:
            raise ValueError("pending passt nicht zur Position")
        for source in p.get("then", []):
            if source not in SOURCES:
                raise ValueError(f"unbekannte Draft-Quelle {source!r}")
        kind = p["kind"]
        if kind == "combat":
            if p["combat"] not in COMBAT_KINDS:
                raise ValueError("unbekannte Gefechtsart")
        elif kind == "draft":
            if p["source"] not in SOURCES:
                raise ValueError("unbekannte Draft-Quelle")
            for offer in p["offers"]:
                offer_from_dict(offer)
        elif kind == "shop":
            shop_from_dict(p["shop"])
        elif kind == "event":
            get_event(p["event"])

    # ------------------------------------------------------------------ Karte

    def choose_node(self, node_id: str) -> None:
        s = self.state
        if s.status != "active" or s.pending is not None:
            return
        if node_id not in [n.id for n in self.map.choices(s.position)]:
            return
        node = self.map.nodes[node_id]
        s.position = node_id
        kind = node.kind
        if kind in COMBAT_KINDS:
            self._start_combat(node_id, kind, list(NODE_DRAFTS[kind]))
        elif kind == "treasure":
            self._start_draft(node_id, "treasure", [])
        elif kind == "shop":
            rng = rng_for(s.seed, "shop", s.sector, node_id, 0)
            shop = generate_shop(s, rng, self.unlocked, threat_mult=T.shop_mult(s.threat))
            s.pending = {"node": node_id, "kind": "shop", "shop": shop_to_dict(shop)}
            self.save()
            self._open_shop(shop)
        elif kind == "event":
            rng = rng_for(s.seed, "event", s.sector, node_id)
            event = pick_event(s, rng, set(s.seen_events))
            if event.id not in s.seen_events:
                s.seen_events.append(event.id)
            s.pending = {"node": node_id, "kind": "event", "event": event.id}
            self.save()
            self._open_event(event)
        elif kind == "dock":
            s.pending = {"node": node_id, "kind": "dock"}
            self.save()
            self._open_dock()
        else:
            s.pending = {"node": node_id, "kind": "dock"}
            self._complete_node()

    # ------------------------------------------------------------------ Gefecht

    def encounter(self) -> Encounter:
        """Encounter des laufenden Gefechts, deterministisch aus Seed, Sektor und Knoten."""
        s = self.state
        p = s.pending or {}
        return generate_encounter(s.seed, s.sector, p["node"], p["combat"], s.threat)

    def build_world(self) -> "World":
        return build_world(self.state, self.encounter())

    def _start_combat(self, node_id: str, combat_kind: str, then: List[str]) -> None:
        self.state.pending = {"node": node_id, "kind": "combat", "combat": combat_kind, "then": then}
        self.save()
        self._launch_combat()

    def _launch_combat(self) -> None:
        from ..scenes.run_play import RunPlayScene

        self.app.change(RunPlayScene(self.app, self, self.build_world()))

    def combat_finished(self, result: CombatResult) -> None:
        s = self.state
        p = s.pending
        if s.status != "active" or p is None or p.get("kind") != "combat":
            return
        apply_result(s, result)
        if not result.won:
            self._end_run("lost")
            return
        if p["combat"] == "boss":
            s.counters["bosses"] = s.counters.get("bosses", 0) + 1
            if s.sector >= LAST_SECTOR:
                self._mark_visited(p["node"])
                self._end_run("won")
                return
        then = list(p.get("then", []))
        if then:
            self._start_draft(p["node"], then[0], then[1:])
        else:
            self._complete_node()

    # ------------------------------------------------------------------ Draft

    def _start_draft(self, node_id: str, source: str, then: List[str]) -> None:
        s = self.state
        rng = rng_for(s.seed, "draft", s.sector, node_id, source, len(then))
        offers = roll_draft(s, rng, source, self.unlocked)   # schreibt draft_pity fort, genau einmal
        s.pending = {"node": node_id, "kind": "draft", "source": source,
                     "offers": [offer_to_dict(o) for o in offers], "then": list(then)}
        self.save()
        self._open_draft(offers)

    def _open_draft(self, offers: List[Offer]) -> None:
        cls = self._scene("draft")
        if cls is not None:
            self.app.change(cls(self.app, self, offers))
            return
        if offers:
            apply_offer(self.state, offers[0])
        else:
            skip_draft(self.state)
        self.draft_done()

    def draft_done(self) -> None:
        p = self.state.pending
        if p is None or p.get("kind") != "draft":
            return
        then = list(p.get("then", []))
        if then:
            self._start_draft(p["node"], then[0], then[1:])
        else:
            self._complete_node()

    # ------------------------------------------------------------------ Shop

    def _open_shop(self, shop: Shop) -> None:
        cls = self._scene("shop")
        if cls is not None:
            self.app.change(cls(self.app, self, shop))
            return
        self.shop_done()

    def reroll_rng(self, shop: Shop) -> random.Random:
        """Zufall für den nächsten Reroll, fest je Knoten und Reroll-Nummer. Einzige Quelle für ShopScene."""
        s = self.state
        return rng_for(s.seed, "shop_reroll", s.sector, s.position, shop.rerolls)

    def save_shop(self, shop: Shop) -> None:
        """Nach Kauf oder Reroll (ShopScene): Shop und RunState gemeinsam speichern."""
        p = self.state.pending
        if p is not None and p.get("kind") == "shop":
            p["shop"] = shop_to_dict(shop)
            self.save()

    def shop_done(self) -> None:
        p = self.state.pending
        if p is not None and p.get("kind") == "shop":
            self._complete_node()

    # ------------------------------------------------------------------ Ereignis

    def event_rng(self, event: EventDef) -> random.Random:
        """Zufall für die Auflösung der Wahl, fest je Knoten und Ereignis. Einzige Quelle für EventScene."""
        s = self.state
        return rng_for(s.seed, "event", s.sector, s.position, event.id)

    def _open_event(self, event: EventDef) -> None:
        cls = self._scene("event")
        if cls is not None:
            self.app.change(cls(self.app, self, event, rng=self.event_rng(event)))
            return
        choices = [c for c in event.choices if c.available(self.state)]
        outcome = resolve_choice(self.state, choices[-1], self.event_rng(event))
        self.event_done(outcome)

    def event_done(self, outcome: EventOutcome) -> None:
        """Wahl ist schon aufgelöst. Danach: Gefecht (dann Draft), nur Draft oder fertig."""
        p = self.state.pending
        if p is None or p.get("kind") != "event":
            return
        node_id = p["node"]
        if outcome.combat:
            then = [outcome.combat] + ([outcome.draft] if outcome.draft else [])
            self._start_combat(node_id, outcome.combat, then)
        elif outcome.draft:
            self._start_draft(node_id, outcome.draft, [])
        else:
            self._complete_node()

    # ------------------------------------------------------------------ Dock

    def _open_dock(self) -> None:
        cls = self._scene("dock")
        if cls is not None:
            self.app.change(cls(self.app, self))
            return
        apply_dock(self.state, "repair", repair_ratio=T.dock_repair_ratio(self.state.threat))
        self.dock_done()

    def dock_done(self) -> None:
        p = self.state.pending
        if p is not None and p.get("kind") == "dock":
            self._complete_node()

    # ------------------------------------------------------------------ Abschluss

    def _mark_visited(self, node_id: str) -> None:
        s = self.state
        s.pending = None
        if node_id not in s.visited:
            s.visited.append(node_id)
        s.counters["nodes"] = s.counters.get("nodes", 0) + 1

    def _complete_node(self) -> None:
        s = self.state
        node_id = (s.pending or {}).get("node", s.position)
        self._mark_visited(node_id)
        node = self.map.nodes.get(node_id)
        if node is not None and node.kind == "boss":
            self._advance_sector()
        self.save()
        self.app.change(self.next_scene_after_node())

    def _advance_sector(self) -> None:
        s = self.state
        s.sector += 1
        heal(s, BOSS_HEAL * max(0.0, effective_max_hp(s) - s.hp))
        s.position = None
        s.visited = []
        s.map_data = None
        self.map = self._load_map()

    def abandon(self, result: Optional[CombatResult] = None) -> None:
        """Run aufgeben. Mit result (harvest des laufenden Gefechts) werden Zähler und gesehene
        Gegner gebucht wie bei einer Niederlage, auch wenn das Gefecht schon gewonnen schien."""
        s = self.state
        if s.status != "active":
            return
        p = s.pending
        if result is not None and p is not None and p.get("kind") == "combat":
            apply_result(s, dataclasses.replace(result, won=False))
        self._end_run("lost")

    def _end_run(self, status: str) -> None:
        from ..bosses import BOSS_IDS
        from ..scenes.run_summary import RunSummaryScene
        from .encounters import ENEMY_COST

        s = self.state
        s.status = status
        s.pending = None
        self.unlocks = []
        self.stardust = M.record_run(self.meta, s, self.unlocks)
        # Kodex: record_run kennt nur Module, Gegner und Bosse kommen von hier
        for value in s.seen_enemies:
            if value in ENEMY_COST and value not in self.meta.seen_enemies:
                self.meta.seen_enemies.append(value)
        for value in s.seen_bosses:
            if value in BOSS_IDS and value not in self.meta.seen_bosses:
                self.meta.seen_bosses.append(value)
        M.save_meta(self.meta)
        clear_run()
        if s.daily:
            c = s.counters
            record_daily({"seed": s.seed, "score": daily_score(s), "ship": s.ship_id, "sector": s.sector,
                          "nodes": c.get("nodes", 0), "kills": c.get("kills", 0), "won": status == "won"})
        self.app.change(RunSummaryScene(self.app, s, self.stardust, unlocks=list(self.unlocks)))
