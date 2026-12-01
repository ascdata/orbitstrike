"""Integration: echter RunController mit den echten Szenen, bedient per simulierter Eingabe.

Die Controller-Tests laufen mit Fake-Szenen, die Szenen-Tests mit einem Fake-Controller. Hier
greifen beide Seiten wirklich ineinander: Karte, Gefecht, Draft, Shop, Ereignis und Dock werden
per InputState (Mausklick auf die Hotspots) durchlaufen. Zwischendurch wird der Prozess
simuliert neu gestartet (Meta frisch laden, Titel, CONTINUE RUN), und es wird auf
Doppelbuchungen geprüft. Kein Pyxel-Fenster nötig: es wird nur update() aufgerufen.
"""
from __future__ import annotations

import copy
from typing import Any, List, Optional, Tuple

import pytest

from orbitstrike import audio
from orbitstrike import settings as st
from orbitstrike.app import App
from orbitstrike.input import InputState
from orbitstrike.run import meta as M
from orbitstrike.run.mapgen import generate_map
from orbitstrike.run.ships import new_run
from orbitstrike.run.state import load_run
from orbitstrike.scenes.dock import DockScene
from orbitstrike.scenes.draft import INPUT_DELAY, DraftScene
from orbitstrike.scenes.event import EventScene
from orbitstrike.scenes.map import MapScene
from orbitstrike.scenes.run_play import RunPlayScene
from orbitstrike.scenes.run_summary import RunSummaryScene
from orbitstrike.scenes.shop import ShopScene
from orbitstrike.scenes.title import TitleScene

COMBAT_KINDS = ("combat", "elite", "anomaly", "boss")


class FakeApp:
    """Wie App, aber ohne Pyxel: Szenenwechsel erst nach update(), dann enter()."""

    start_run = App.start_run
    continue_run = App.continue_run

    def __init__(self, meta: Optional[M.MetaProgress] = None) -> None:
        self.settings = st.Settings()
        self.meta = meta if meta is not None else M.load_meta()
        self.scene: Any = None
        self._next: Any = None

    def change(self, scene: Any) -> None:
        self._next = scene

    def quit(self) -> None:
        pass

    def update(self, inp: Optional[InputState] = None) -> None:
        if self.scene is not None:
            self.scene.update(inp or InputState())
        if self._next is not None:
            self.scene, self._next = self._next, None
            self.scene.enter()

    def idle(self, frames: int) -> None:
        for _ in range(frames):
            self.update()

    def click(self, rect: Tuple[float, float, float, float]) -> None:
        x, y, w, h = rect
        mx, my = x + w / 2, y + h / 2
        self.update(InputState(mouse_x=mx, mouse_y=my))
        self.update(InputState(mouse_x=mx, mouse_y=my, click=True, confirm=True))


@pytest.fixture(autouse=True)
def quiet(monkeypatch, tmp_path):
    for name in ("play_music", "stop_music", "handle_events", "play_sfx", "play_jingle"):
        if hasattr(audio, name):
            monkeypatch.setattr(audio, name, lambda *a, **k: None)
    monkeypatch.setenv("ORBITSTRIKE_HOME", str(tmp_path))


# ---------------------------------------------------------------------- Helfer


def route(seed: int) -> Optional[List[str]]:
    """Pfad durch Sektor 1, der mit einem Gefecht beginnt und Shop, Ereignis und Dock enthält."""
    smap = generate_map(seed, 1, 0)
    paths: List[List[str]] = []

    def walk(nid: str, acc: List[str]) -> None:
        acc = acc + [nid]
        node = smap.nodes[nid]
        if not node.next:
            paths.append(acc)
            return
        for nxt in node.next:
            walk(nxt, acc)

    for start in smap.starts():
        walk(start.id, [])
    for path in paths:
        kinds = [smap.nodes[n].kind for n in path]
        if kinds[0] == "combat" and {"shop", "event", "dock"} <= set(kinds):
            return path
    return None


def seed_and_route() -> Tuple[int, List[str]]:
    for seed in range(1, 200):
        path = route(seed)
        if path is not None:
            return seed, path
    raise AssertionError("keine passende Karte")


def disk() -> dict:
    state = load_run()
    assert state is not None
    return state.to_dict()


def restart() -> FakeApp:
    """Prozessneustart: Meta frisch laden, Titel, CONTINUE RUN per Tasten."""
    app = FakeApp(meta=M.load_meta())
    app.change(TitleScene(app))
    app.update()
    app.idle(10)
    title = app.scene
    assert "CONTINUE RUN" in title.items
    target = title.items.index("CONTINUE RUN")
    while title.menu.index != target:
        app.update(InputState(down=True))
    app.update(InputState(confirm=True))
    assert app.scene is not title
    return app


def ctrl_of(app: FakeApp) -> Any:
    return app.scene.controller


def win_combat(app: FakeApp) -> None:
    scene = app.scene
    assert isinstance(scene, RunPlayScene)
    app.idle(3)
    w = scene.world
    w.director.finished = True
    w.emit("encounter_clear", sector=scene.controller.state.sector, kind="combat")
    scene._handle_events()
    for _ in range(200):
        if app.scene is not scene:
            return
        app.update()
    raise AssertionError("Gefecht endet nicht")


def ready(app: FakeApp) -> None:
    app.idle(INPUT_DELAY + 2)


def click_node(app: FakeApp, node_id: str) -> None:
    scene = app.scene
    assert isinstance(scene, MapScene)
    node = scene.controller.map.nodes[node_id]
    x, y = scene.node_pos(node)
    app.update(InputState(mouse_x=x, mouse_y=y))
    app.update(InputState(mouse_x=x, mouse_y=y, click=True, confirm=True))


# ---------------------------------------------------------------------- Tests


def test_shop_purchase_survives_resume():
    from orbitstrike.run.controller import RunController

    seed, path = seed_and_route()
    app = FakeApp()
    state = new_run(seed, "starblade", 0)
    state.scrap = 500
    RunController(app, state, app.meta).begin()
    app.update()
    ctrl = ctrl_of(app)
    # direkt zum Shop springen: Vorgänger als Position setzen
    shop_id = next(n for n in path if ctrl.map.nodes[n].kind == "shop")
    ctrl.state.position = path[path.index(shop_id) - 1]
    ctrl.save()
    click_node(app, shop_id)
    shop_scene = app.scene
    assert isinstance(shop_scene, ShopScene)
    ready(app)
    i = next(k for k in range(len(shop_scene.shop.offers)) if shop_scene.status(k)[0])
    offer = shop_scene.shop.offers[i]
    price = shop_scene.price(i)
    scrap_before = ctrl.state.scrap
    app.click(shop_scene.offer_rect(i))
    assert shop_scene.shop.sold[i]
    assert ctrl.state.scrap == scrap_before - price

    app2 = restart()
    shop2 = app2.scene
    assert isinstance(shop2, ShopScene)
    assert shop2.shop.sold[i]
    assert ctrl_of(app2).state.scrap == scrap_before - price
    if offer.kind == "module":
        assert ctrl_of(app2).state.modules.count(offer.item_id) == 1
    # Verlassen bucht nichts nach
    ready(app2)
    app2.click(shop2.hot.rect("leave"))
    assert isinstance(app2.scene, MapScene)
    assert disk()["scrap"] == scrap_before - price


def test_full_sector_with_real_scenes_and_resumes():
    from orbitstrike.run.controller import RunController

    seed, path = seed_and_route()
    app = FakeApp()
    state = new_run(seed, "starblade", 0)
    state.scrap = 400
    RunController(app, state, app.meta).begin()
    app.update()
    assert isinstance(app.scene, MapScene)

    resumed = {"draft": False, "shop": False, "event": False}
    chosen = 0
    seen = set()
    for node_id in path:
        ctrl = ctrl_of(app)
        assert isinstance(app.scene, MapScene)
        assert disk() == ctrl.state.to_dict()      # auf der Karte ist alles gespeichert
        nodes_before = ctrl.state.counters.get("nodes", 0)
        app.idle(2)
        click_node(app, node_id)
        chosen += 1
        kind = ctrl.map.nodes[node_id].kind
        seen.add(kind)
        # Knoten abarbeiten, bis wieder die Karte (oder ein neuer Sektor) erscheint
        for _ in range(20):
            scene = app.scene
            if isinstance(scene, MapScene):
                break
            if isinstance(scene, RunPlayScene):
                win_combat(app)
            elif isinstance(scene, DraftScene):
                app = _draft(app, resume=not resumed["draft"])
                resumed["draft"] = True
            elif isinstance(scene, ShopScene):
                app = _shop(app, resume=not resumed["shop"])
                resumed["shop"] = True
            elif isinstance(scene, EventScene):
                app = _event(app, resume=not resumed["event"])
                resumed["event"] = True
            elif isinstance(scene, DockScene):
                _dock(app)
            else:
                raise AssertionError(type(scene).__name__)
        else:
            raise AssertionError("Knoten endet nicht")
        ctrl = ctrl_of(app)
        assert ctrl.state.counters["nodes"] == nodes_before + 1, kind

    ctrl = ctrl_of(app)
    s = ctrl.state
    assert all(resumed.values())
    assert {"combat", "shop", "event", "dock"} <= seen
    assert s.sector == 2 and s.visited == [] and s.status == "active"
    assert s.counters["nodes"] == chosen
    assert s.counters["bosses"] == 1
    assert len(set(s.modules)) == len(s.modules)
    assert disk() == s.to_dict()


def _draft(app: FakeApp, resume: bool) -> FakeApp:
    scene = app.scene
    ctrl = ctrl_of(app)
    offers = [o.label for o in scene.offers]
    pity = copy.deepcopy(ctrl.state.draft_pity)
    if resume:
        saved = disk()
        app = restart()
        scene = app.scene
        ctrl = ctrl_of(app)
        assert isinstance(scene, DraftScene)
        assert [o.label for o in scene.offers] == offers       # nicht neu gewürfelt
        assert ctrl.state.draft_pity == pity                    # Pity nicht doppelt
        assert ctrl.state.to_dict() == saved
    ready(app)
    offer = scene.offers[0]
    count = ctrl.state.modules.count(offer.item_id) if offer.kind == "module" else 0
    app.click(scene.card_rect(0))
    assert scene.done
    if offer.kind == "module":
        assert ctrl.state.modules.count(offer.item_id) == count + 1 == 1
    return app


def _shop(app: FakeApp, resume: bool) -> FakeApp:
    scene = app.scene
    ctrl = ctrl_of(app)
    ready(app)
    s = ctrl.state
    bought = []
    for i in range(len(scene.shop.offers)):
        if not scene.status(i)[0]:
            continue
        price, before = scene.price(i), s.scrap
        app.click(scene.offer_rect(i))
        assert scene.shop.sold[i]
        assert s.scrap == before - price                        # genau der angezeigte Preis
        bought.append(i)
        if len(bought) == 2:
            break
    assert bought
    if scene.reroll_ready():
        before, cost = s.scrap, scene.reroll_cost()
        app.click(scene.hot.rect("reroll"))
        assert s.scrap == before - cost
    if resume:
        memory = s.to_dict()
        sold, rerolls = list(scene.shop.sold), scene.shop.rerolls
        labels = [o.label for o in scene.shop.offers]
        app = restart()
        scene = app.scene
        assert isinstance(scene, ShopScene)
        now = ctrl_of(app).state.to_dict()
        for key in ("scrap", "modules", "hp", "max_hp", "rockets", "bombs", "weapon_level"):
            assert now[key] == memory[key], key
        assert scene.shop.sold == sold and scene.shop.rerolls == rerolls
        assert [o.label for o in scene.shop.offers] == labels
        ready(app)
    before = ctrl_of(app).state.to_dict()
    app.click(scene.hot.rect("leave"))
    after = ctrl_of(app).state.to_dict()
    assert after["scrap"] == before["scrap"] and after["modules"] == before["modules"]
    return app


def _event(app: FakeApp, resume: bool) -> FakeApp:
    scene = app.scene
    ready(app)
    app.update(InputState(confirm=True))        # Tippen überspringen
    app.idle(2)
    pick = next(i for i in range(len(scene.event.choices)) if scene.choice_available(i))
    app.click(scene.choice_rect(pick))
    first = scene.outcome
    assert first is not None
    after_first = ctrl_of(app).state.to_dict()
    if resume:
        event_id = scene.event.id
        app = restart()
        scene = app.scene
        assert isinstance(scene, EventScene) and scene.event.id == event_id
        ready(app)
        app.update(InputState(confirm=True))
        app.idle(2)
        app.click(scene.choice_rect(pick))
        second = scene.outcome
        assert (second.lines, second.combat, second.draft) == (first.lines, first.combat, first.draft)
        assert ctrl_of(app).state.to_dict() == after_first    # gleiche Wirkung, nicht doppelt
    app.update(InputState(confirm=True))        # Ergebnis-Tippen überspringen
    app.idle(2)
    app.click(scene.continue_rect())
    return app


def _dock(app: FakeApp) -> None:
    scene = app.scene
    s = ctrl_of(app).state
    ready(app)
    if "upgrade_weapon" in scene.options():
        level = s.weapon_level
        app.click(scene.option_rect("upgrade_weapon"))
        assert s.weapon_level == level + 1
    else:
        s.hp = 1.0
        app.click(scene.option_rect("repair"))
        assert s.hp > 1.0


def test_abandon_from_map_menu_books_loss():
    from orbitstrike.run.controller import RunController

    app = FakeApp()
    RunController(app, new_run(3, "starblade", 0), app.meta).begin()
    app.update()
    app.idle(3)
    app.update(InputState(back=True, pause=True))
    scene = app.scene
    assert isinstance(scene, MapScene) and scene.menu_open
    target = scene.MENU_ITEMS.index("ABANDON RUN")
    while scene.menu.index != target:
        app.update(InputState(down=True))
    app.update(InputState(confirm=True))
    assert isinstance(app.scene, RunSummaryScene)
    assert load_run() is None and app.meta.runs == 1
