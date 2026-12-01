"""Simulationsbot: spielt einen ganzen Run headless, ohne Szenen und ohne Fenster.

Der Bot treibt den echten RunController. Statt Szenen öffnet der Controller hier nur Marker
(BotController ersetzt _scene, _launch_combat und next_scene_after_node); der Bot liest den
Marker und wendet die Wahl mit denselben run/-Funktionen an wie die Szenen (rewards.apply_offer,
rewards.skip_draft, shop.buy, events.resolve_choice, dock.apply_dock). Gefechte fliegt der
DemoPilot der Attract-Demo; Ende des Gefechts wie in RunPlayScene (clear_battlefield, danach
Siegesbanner-Frames, dann harvest).

Entscheidungen (Plan, Task 13):
- Karte: meidet ELITE unter 40 % HP, sonst zufällig.
- Draft: höchste Seltenheit, bei Gleichstand das Modul, dessen Tag schon am häufigsten verbaut ist.
- Shop: Reparatur unter 50 % HP, danach das günstigste bezahlbare Modul, solange Schrott reicht.
- Ereignis: erste verfügbare Wahl.
- Dock: Reparatur unter 60 % HP, sonst Waffenstufe (bei Maximalstufe Reparatur).
HP-Anteile beziehen sich auf die effektiven Max-HP (GLASS CANNON eingerechnet).

Zufall nur über rng_for(seed, "bot"); der Run ist je Seed deterministisch. Persistenz läuft wie
im Spiel über storage; Aufrufer setzen ORBITSTRIKE_HOME auf ein Wegwerfverzeichnis.
"""
from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any, Dict, List, Optional

from ..scenes.play import DemoPilot
from ..scenes.run_play import CLEAR_FRAMES, OVER_FRAMES
from . import dock as D
from . import meta as M
from . import shop as S
from . import synergies
from . import threat as T
from .combat import clear_battlefield, harvest
from .controller import RunController
from .events import EventDef, resolve_choice
from .items import RARITIES
from .rewards import Offer, apply_offer, skip_draft
from .rng import rng_for
from .ships import new_run
from .state import effective_max_hp

AVOID_ELITE_BELOW = 0.4
SHOP_REPAIR_BELOW = 0.5
DOCK_REPAIR_BELOW = 0.6
COMBAT_FRAME_LIMIT = 30 * 60 * 6      # 6 Minuten je Gefecht, danach gilt es als verloren
RUN_FRAME_LIMIT = 30 * 60 * 90        # Sicherheitsnetz für den ganzen Run
MAX_STEPS = 2000                      # Szenenwechsel je Run, Schutz vor Endlosschleifen


# ---------------------------------------------------------------------- Marker statt Szenen


class _Marker:
    """Steht für eine Szene: merkt sich Art und Argumente, mehr nicht."""

    def __init__(self, kind: str, *args: Any, **kw: Any) -> None:
        self.kind = kind
        self.args = args
        self.kw = kw


def _marker_class(kind: str) -> Any:
    def make(app: Any, controller: Any, *args: Any, **kw: Any) -> _Marker:
        return _Marker(kind, *args, **kw)
    return make


class _App:
    """Schlanker App-Ersatz: merkt sich nur die zuletzt geöffnete Szene."""

    def __init__(self) -> None:
        self.scene: Any = None
        self.settings = None

    def change(self, scene: Any) -> None:
        self.scene = scene


class BotController(RunController):
    """RunController, der statt Szenen Marker öffnet. Ablauf und Buchungen bleiben die echten."""

    def _scene(self, name: str) -> Any:
        return _marker_class(name)

    def next_scene_after_node(self) -> Any:
        return _Marker("map")

    def _launch_combat(self) -> None:
        self.app.change(_Marker("combat", self.build_world()))


# ---------------------------------------------------------------------- Ergebnis


@dataclass
class CombatLog:
    node_kind: str          # Kartenknoten (combat, elite, anomaly, boss, event)
    combat_kind: str        # Gefechtsart des Encounters
    sector: int
    frames: int             # bis encounter_clear bzw. Tod, ohne Banner
    won: bool


@dataclass
class BotResult:
    seed: int
    ship: str
    threat: int
    won: bool
    sector: int
    nodes: int
    frames: int
    death_node: Optional[str] = None     # Knotentyp, an dem der Run endete (bei Niederlage)
    death_sector: Optional[int] = None
    timeout: bool = False
    combats: List[CombatLog] = field(default_factory=list)
    modules: List[str] = field(default_factory=list)
    scrap_earned: int = 0
    scrap_left: int = 0


# ---------------------------------------------------------------------- Bot


class RunBot:
    def __init__(self, seed: int, ship: str = "starblade", threat: int = 0,
                 meta: Optional[M.MetaProgress] = None) -> None:
        self.seed = int(seed)
        self.ship = ship
        self.threat = T.clamp(threat)
        self.meta = meta if meta is not None else M.MetaProgress()
        self.rng = rng_for(self.seed, "bot")
        self.app = _App()
        self.controller = BotController(self.app, new_run(self.seed, ship, self.threat), self.meta)
        self.combats: List[CombatLog] = []
        self.frames = 0
        self.timeout = False

    @property
    def state(self) -> Any:
        return self.controller.state

    def hp_ratio(self) -> float:
        top = effective_max_hp(self.state)
        return self.state.hp / top if top > 0 else 0.0

    # ------------------------------------------------------------------ Ablauf

    def play(self) -> BotResult:
        ctrl = self.controller
        ctrl.begin()
        steps = 0
        death_node: Optional[str] = None
        death_sector: Optional[int] = None
        while self.state.status == "active":
            steps += 1
            if steps > MAX_STEPS or self.frames > RUN_FRAME_LIMIT:
                self.timeout = True
                ctrl.abandon()
                break
            scene = self.app.scene
            kind = getattr(scene, "kind", None)
            if kind == "map":
                self.choose_node()
            elif kind == "combat":
                pending = self.state.pending or {}
                node = ctrl.map.nodes.get(pending.get("node", ""))
                node_kind = node.kind if node is not None else "?"
                sector = self.state.sector
                if not self.fight(scene.args[0], node_kind, pending.get("combat", "?")):
                    death_node, death_sector = node_kind, sector
            elif kind == "draft":
                self.draft(list(scene.args[0]))
            elif kind == "shop":
                self.shop(scene.args[0])
            elif kind == "event":
                self.event(scene.args[0], scene.kw.get("rng"))
            elif kind == "dock":
                self.dock()
            else:
                raise RuntimeError(f"unerwartete Szene {scene!r}")
        s = self.state
        return BotResult(seed=self.seed, ship=self.ship, threat=self.threat, won=s.status == "won",
                         sector=s.sector, nodes=s.counters.get("nodes", 0), frames=self.frames,
                         death_node=death_node, death_sector=death_sector, timeout=self.timeout,
                         combats=list(self.combats), modules=list(s.modules),
                         scrap_earned=s.counters.get("scrap_earned", 0), scrap_left=s.scrap)

    # ------------------------------------------------------------------ Karte

    def choose_node(self) -> None:
        ctrl = self.controller
        options = ctrl.map.choices(self.state.position)
        if not options:
            raise RuntimeError("keine wählbaren Knoten")
        if self.hp_ratio() < AVOID_ELITE_BELOW:
            safe = [n for n in options if n.kind != "elite"]
            options = safe or options
        ctrl.choose_node(self.rng.choice(options).id)

    # ------------------------------------------------------------------ Gefecht

    def fight(self, world: Any, node_kind: str, combat_kind: str) -> bool:
        """Gefecht bis zum Ende fliegen und melden. True bei Sieg."""
        pilot = DemoPilot()
        cleared_at: Optional[int] = None
        after = 0
        while True:
            world.update(pilot.read(world))
            if cleared_at is None and not world.game_over:
                if any(name == "encounter_clear" for name, _ in world.events):
                    cleared_at = world.frame
                    clear_battlefield(world)
            if world.game_over or cleared_at is not None:
                after += 1
                if after > (OVER_FRAMES if world.game_over else CLEAR_FRAMES):
                    break
            if world.frame > COMBAT_FRAME_LIMIT:
                break
        self.frames += world.frame
        result = harvest(world)
        won = result.won and cleared_at is not None
        frames = cleared_at if cleared_at is not None else world.frame
        self.combats.append(CombatLog(node_kind, combat_kind, self.state.sector, int(frames), won))
        if world.frame > COMBAT_FRAME_LIMIT and cleared_at is None and not world.game_over:
            self.timeout = True
            self.controller.abandon(result)
            return False
        self.controller.combat_finished(result)
        return won

    # ------------------------------------------------------------------ Draft

    def _tag_score(self, offer: Offer) -> int:
        if offer.kind != "module" or not offer.item_id:
            return -1
        from .items import get_item

        counts = synergies.tag_counts(self.state.modules)
        try:
            tags = get_item(offer.item_id).tags
        except KeyError:
            return -1
        return max((counts.get(t, 0) for t in tags), default=0)

    def pick_offer(self, offers: List[Offer]) -> Optional[int]:
        """Index des besten Angebots: höchste Seltenheit, dann Tag-Treffer, dann Modul vor Wert."""
        if not offers:
            return None

        def key(i: int) -> tuple:
            o = offers[i]
            rarity = RARITIES.index(o.rarity) if o.kind == "module" and o.rarity in RARITIES else 0
            return (rarity, self._tag_score(o), o.kind == "module", -i)

        return max(range(len(offers)), key=key)

    def draft(self, offers: List[Offer]) -> None:
        i = self.pick_offer(offers)
        if i is None:
            skip_draft(self.state)
        else:
            apply_offer(self.state, offers[i])
        self.controller.draft_done()

    # ------------------------------------------------------------------ Shop

    def shop(self, shop: S.Shop) -> None:
        s = self.state
        ctrl = self.controller
        if self.hp_ratio() < SHOP_REPAIR_BELOW:
            for i, offer in enumerate(shop.offers):
                if offer.kind == "repair" and S.can_buy(s, shop, i) == (True, ""):
                    S.buy(s, shop, i)
                    ctrl.save_shop(shop)
        while True:
            buyable = [i for i, o in enumerate(shop.offers)
                       if o.kind == "module" and S.can_buy(s, shop, i) == (True, "")]
            if not buyable:
                break
            i = min(buyable, key=lambda j: (S.shop_price(s, shop, j), j))
            S.buy(s, shop, i)
            ctrl.save_shop(shop)
        ctrl.shop_done()

    # ------------------------------------------------------------------ Ereignis

    def event(self, event: EventDef, rng: Any = None) -> None:
        ctrl = self.controller
        if rng is None:
            rng = ctrl.event_rng(event)
        choice = next(c for c in event.choices if c.available(self.state))
        ctrl.event_done(resolve_choice(self.state, choice, rng))

    # ------------------------------------------------------------------ Dock

    def dock(self) -> None:
        s = self.state
        options = D.dock_options(s)
        if self.hp_ratio() < DOCK_REPAIR_BELOW or "upgrade_weapon" not in options:
            D.apply_dock(s, "repair", repair_ratio=T.dock_repair_ratio(s.threat))
        else:
            D.apply_dock(s, "upgrade_weapon")
        self.controller.dock_done()


def run_bot(seed: int, ship: str = "starblade", threat: int = 0) -> BotResult:
    """Einen Run spielen und das Ergebnis liefern."""
    return RunBot(seed, ship, threat).play()


def run_bot_isolated(seed: int, ship: str = "starblade", threat: int = 0) -> BotResult:
    """Wie run_bot, aber mit eigenem Wegwerf-ORBITSTRIKE_HOME (für parallele Prozesse)."""
    import os
    import tempfile

    old = os.environ.get("ORBITSTRIKE_HOME")
    with tempfile.TemporaryDirectory(prefix="orbitstrike-sim-") as home:
        os.environ["ORBITSTRIKE_HOME"] = home
        try:
            return run_bot(seed, ship, threat)
        finally:
            if old is None:
                os.environ.pop("ORBITSTRIKE_HOME", None)
            else:
                os.environ["ORBITSTRIKE_HOME"] = old


def summarize_combats(results: List[BotResult]) -> Dict[str, Any]:
    """Mittlere Gefechtsdauer in Sekunden je Knotentyp (nur gewonnene Gefechte)."""
    from .. import config as C

    buckets: Dict[str, List[int]] = {}
    for r in results:
        for c in r.combats:
            if c.won:
                buckets.setdefault(c.node_kind, []).append(c.frames)
    return {k: (sum(v) / len(v) / C.FPS, len(v)) for k, v in sorted(buckets.items())}
