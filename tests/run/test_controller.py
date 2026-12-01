"""RunController headless: Ablauf je Knotentyp, Speichern nach jedem Knoten, Fortsetzen."""
from __future__ import annotations

import datetime

import pytest

from orbitstrike import audio
from orbitstrike import settings as st
from orbitstrike import storage
from orbitstrike.input import InputState
from orbitstrike.run import combat
from orbitstrike.run import meta as M
from orbitstrike.run import persist
from orbitstrike.run.controller import RunController, daily_score
from orbitstrike.run.daily import load_daily, new_daily_run
from orbitstrike.run.events import EventOutcome
from orbitstrike.run.rewards import Offer
from orbitstrike.run.ships import new_run
from orbitstrike.run.shop import Shop
from orbitstrike.run.state import RunState, load_run, save_run
from orbitstrike.scenes.map import MapScene
from orbitstrike.scenes.run_play import RunPlayScene
from orbitstrike.scenes.run_summary import RunSummaryScene


class FakeApp:
    def __init__(self, meta=None) -> None:
        self.settings = st.Settings()
        self.meta = meta if meta is not None else M.MetaProgress()
        self.scene = None

    def change(self, scene) -> None:
        self.scene = scene
        scene.enter()

    def step(self, inp: InputState = None, frames: int = 1) -> None:
        for _ in range(frames):
            self.scene.update(inp or InputState())


class FakeScene:
    """Steht für die Szenen aus Task 11; merkt sich die Argumente."""

    created = []

    def __init__(self, app, controller, *args, **kwargs) -> None:
        self.app = app
        self.controller = controller
        self.args = args
        self.kwargs = kwargs
        FakeScene.created.append(self)

    def enter(self) -> None:
        pass

    def update(self, inp) -> None:
        pass


@pytest.fixture(autouse=True)
def quiet(monkeypatch, tmp_path):
    for name in ("play_music", "stop_music", "handle_events", "play", "play_sfx"):
        if hasattr(audio, name):
            monkeypatch.setattr(audio, name, lambda *a, **k: None)
    monkeypatch.setenv("ORBITSTRIKE_HOME", str(tmp_path))
    FakeScene.created = []


def start(seed: int = 1, ship: str = "starblade", threat: int = 0, auto: bool = True, state=None):
    app = FakeApp()
    ctrl = RunController(app, state or new_run(seed, ship, threat), app.meta, auto=auto)
    ctrl.begin()
    return app, ctrl


def finish_combat(app, ctrl, won: bool = True) -> None:
    scene = app.scene
    assert isinstance(scene, RunPlayScene)
    world = scene.world
    if won:
        world.director.finished = True
    else:
        world.player.invuln = 0
        world.player.shield = 0
        world.damage_player(world.player.hp + 100)
        assert world.game_over
    ctrl.combat_finished(combat.harvest(world))


def first_choice(ctrl) -> str:
    return ctrl.map.choices(ctrl.state.position)[0].id


def drive(app, ctrl, resume_each_node: bool = False, limit: int = 200):
    """Spielt bis zum Run-Ende: erster wählbarer Knoten, Gefechte gewonnen."""
    for _ in range(limit):
        if ctrl.state.status != "active":
            return ctrl
        scene = app.scene
        if isinstance(scene, MapScene):
            if resume_each_node:
                ctrl = RunController.resume(app, app.meta, auto=True)
                assert ctrl is not None
            ctrl.choose_node(first_choice(ctrl))
        elif isinstance(scene, RunPlayScene):
            finish_combat(app, ctrl)
        else:
            raise AssertionError(type(scene).__name__)
    raise AssertionError("Run endet nicht")


def jump_to(ctrl, kind: str) -> str:
    """Position so setzen, dass ein Knoten der Art wählbar ist, und ihn betreten."""
    smap = ctrl.map
    for node in sorted(smap.nodes.values(), key=lambda n: (n.row, n.col)):
        if node.kind != kind:
            continue
        if node.row == 0 and kind != "boss":
            ctrl.state.position = None
        else:
            preds = [p for p in smap.nodes.values() if node.id in p.next]
            if not preds:
                continue
            ctrl.state.position = preds[0].id
        ctrl.choose_node(node.id)
        return node.id
    pytest.skip(f"keine Art {kind} auf dieser Karte")


def seed_with(kind: str) -> int:
    from orbitstrike.run.mapgen import generate_map

    for seed in range(1, 200):
        if any(n.kind == kind for n in generate_map(seed, 1, 0).nodes.values()):
            return seed
    raise AssertionError(kind)


# ---------------------------------------------------------------------- ganzer Run


def test_full_run_headless_with_cheat_combat_reaches_victory():
    app, ctrl = start()
    assert isinstance(app.scene, MapScene)
    ctrl = drive(app, ctrl)
    assert ctrl.state.status == "won"
    assert load_run() is None
    assert ctrl.meta.runs == 1 and ctrl.meta.wins == 1
    assert M.load_meta().runs == 1
    assert ctrl.state.counters["bosses"] == 3
    assert ctrl.state.counters["nodes"] == 24
    assert isinstance(app.scene, RunSummaryScene)


def test_save_after_every_node_and_resume_equivalence():
    app_a, ctrl_a = start(seed=5)
    ctrl_a = drive(app_a, ctrl_a)
    app_b, ctrl_b = start(seed=5)
    ctrl_b = drive(app_b, ctrl_b, resume_each_node=True)
    assert ctrl_a.state.to_dict() == ctrl_b.state.to_dict()


def test_run_is_saved_after_node():
    app, ctrl = start()
    node = first_choice(ctrl)
    ctrl.choose_node(node)
    saved = load_run()
    assert saved.pending["node"] == node and saved.pending["kind"] == "combat"
    finish_combat(app, ctrl)
    saved = load_run()
    assert saved.pending is None and saved.visited == [node]
    assert saved.to_dict() == ctrl.state.to_dict()
    assert isinstance(app.scene, MapScene)


def test_choose_node_ignores_unreachable_nodes():
    app, ctrl = start()
    ctrl.choose_node("boss")
    assert ctrl.state.position is None and isinstance(app.scene, MapScene)


# ---------------------------------------------------------------------- Fortsetzen


def test_resume_mid_combat_restarts_same_encounter():
    app, ctrl = start(seed=3)
    ctrl.choose_node(first_choice(ctrl))
    world_a = app.scene.world
    enc_a = world_a.director.encounter.to_dict()
    seed_a = combat.combat_seed(ctrl.state)
    app_b = FakeApp()
    ctrl_b = RunController.resume(app_b, app_b.meta, auto=True)
    assert isinstance(app_b.scene, RunPlayScene)
    world_b = app_b.scene.world
    assert world_b.director.encounter.to_dict() == enc_a
    assert combat.combat_seed(ctrl_b.state) == seed_a
    assert world_a.rng.random() == world_b.rng.random()


def test_resume_without_pending_shows_map():
    app, ctrl = start()
    app_b = FakeApp()
    assert RunController.resume(app_b, app_b.meta) is not None
    assert isinstance(app_b.scene, MapScene)


def test_draft_is_rolled_once_and_not_again_on_resume():
    app, ctrl = start(seed=4, auto=False)
    ctrl.scene_overrides = {"draft": FakeScene}
    ctrl.choose_node(first_choice(ctrl))
    finish_combat(app, ctrl)
    assert isinstance(app.scene, FakeScene)
    offers = app.scene.args[0]
    assert offers and all(isinstance(o, Offer) for o in offers)
    pity = ctrl.state.draft_pity
    saved = load_run()
    assert saved.pending["kind"] == "draft" and saved.draft_pity == pity
    app_b = FakeApp()
    ctrl_b = RunController.resume(app_b, app_b.meta, scene_overrides={"draft": FakeScene})
    assert app_b.scene.args[0] == offers
    assert ctrl_b.state.draft_pity == pity
    # Auswahl wie DraftScene: anwenden, dann draft_done
    from orbitstrike.run.rewards import apply_offer

    apply_offer(ctrl_b.state, offers[0])
    ctrl_b.draft_done()
    assert ctrl_b.state.pending is None and isinstance(app_b.scene, MapScene)


def test_broken_run_json_counts_as_no_run():
    app, ctrl = start()
    data = ctrl.state.to_dict()
    data["map_data"] = {"sector": 1, "nodes": {"r0c0": {"row": 0}}}
    storage.save_json("run.json", data)
    app_b = FakeApp()
    assert RunController.resume(app_b, app_b.meta) is None
    data["map_data"] = None
    data["pending"] = {"node": "r0c0", "kind": "draft", "offers": [{"kind": 3}]}
    storage.save_json("run.json", data)
    assert RunController.resume(app_b, app_b.meta) is None
    storage.save_json("run.json", {"seed": "x"})
    assert RunController.resume(app_b, app_b.meta) is None


def test_old_run_json_without_new_fields_loads():
    state = new_run(1, "starblade", 0)
    data = state.to_dict()
    for key in ("seen_events", "seen_enemies", "seen_bosses"):
        data.pop(key)
    data["counters"].pop("nodes")
    loaded = RunState.from_dict(data)
    assert loaded is not None and loaded.seen_events == [] and loaded.counters["nodes"] == 0
    data["seen_events"] = "kaputt"
    assert RunState.from_dict(data) is None


# ---------------------------------------------------------------------- Knotentypen


def test_death_records_run_and_clears_save():
    app, ctrl = start()
    ctrl.choose_node(first_choice(ctrl))
    finish_combat(app, ctrl, won=False)
    assert ctrl.state.status == "lost"
    assert load_run() is None
    assert ctrl.meta.runs == 1 and M.load_meta().runs == 1
    assert isinstance(app.scene, RunSummaryScene)
    assert app.scene.stardust == M.stardust_for(ctrl.state)


def test_summary_continues_to_hangar_with_shared_meta():
    from orbitstrike.scenes.hangar import HangarScene

    app, ctrl = start()
    ctrl.choose_node(first_choice(ctrl))
    finish_combat(app, ctrl, won=False)
    app.step(frames=40)
    app.step(InputState(confirm=True))
    assert isinstance(app.scene, HangarScene) and app.scene.meta is app.meta


def test_seen_enemies_reach_meta():
    app, ctrl = start()
    ctrl.choose_node(first_choice(ctrl))
    world = app.scene.world
    from orbitstrike.enemies import Drifter

    world.add_enemy(Drifter(100, 40))
    world.update(InputState())
    finish_combat(app, ctrl, won=False)
    assert "drifter" in ctrl.meta.seen_enemies


def test_abandon_ends_run():
    app, ctrl = start()
    ctrl.abandon()
    assert ctrl.state.status == "lost" and load_run() is None
    assert isinstance(app.scene, RunSummaryScene)


def test_boss_advances_sector_and_heals_40_percent_of_missing():
    app, ctrl = start(seed=2)
    ctrl.state.hp = 5.0
    jump_to(ctrl, "boss")
    finish_combat(app, ctrl)
    s = ctrl.state
    assert s.sector == 2 and s.position is None and s.visited == []
    assert s.hp == pytest.approx(5.0 + 0.4 * 5.0 + 0.0, abs=1.01)   # REPAIR-Module können +1 bringen
    assert ctrl.map.sector == 2 and s.map_data == ctrl.map.to_dict()
    assert s.counters["bosses"] == 1
    assert isinstance(app.scene, MapScene)


def test_anomaly_gives_two_drafts():
    app, ctrl = start(seed=seed_with("anomaly"), auto=False)
    ctrl.scene_overrides = {"draft": FakeScene}
    jump_to(ctrl, "anomaly")
    finish_combat(app, ctrl)
    first = app.scene
    assert isinstance(first, FakeScene)
    ctrl.draft_done()
    second = app.scene
    assert isinstance(second, FakeScene) and second is not first
    ctrl.draft_done()
    assert isinstance(app.scene, MapScene) and ctrl.state.pending is None


def test_treasure_opens_draft_without_combat():
    app, ctrl = start(seed=seed_with("treasure"), auto=False)
    ctrl.scene_overrides = {"draft": FakeScene}
    jump_to(ctrl, "treasure")
    assert isinstance(app.scene, FakeScene)
    assert ctrl.state.pending["source"] == "treasure"
    assert all(o.kind == "module" for o in app.scene.args[0])


def test_shop_state_survives_resume():
    app, ctrl = start(seed=seed_with("shop"), auto=False)
    ctrl.scene_overrides = {"shop": FakeScene}
    node = jump_to(ctrl, "shop")
    shop = app.scene.args[0]
    assert isinstance(shop, Shop)
    app_b = FakeApp()
    ctrl_b = RunController.resume(app_b, app_b.meta, scene_overrides={"shop": FakeScene})
    again = app_b.scene.args[0]
    assert persist.shop_to_dict(again) == persist.shop_to_dict(shop)
    ctrl_b.shop_done()
    assert ctrl_b.state.visited[-1] == node and isinstance(app_b.scene, MapScene)


def test_shop_reroll_rng_is_fixed_per_reroll():
    app, ctrl = start(seed=seed_with("shop"), auto=False)
    ctrl.scene_overrides = {"shop": FakeScene}
    jump_to(ctrl, "shop")
    shop = app.scene.args[0]
    from orbitstrike.run.rng import rng_for

    s = ctrl.state
    assert ctrl.reroll_rng(shop).random() == ctrl.reroll_rng(shop).random()
    # gleicher Schlüssel wie ShopScene aus Task 11
    assert ctrl.reroll_rng(shop).random() == rng_for(s.seed, "shop_reroll", s.sector, s.position, 0).random()
    shop.rerolls += 1
    assert ctrl.reroll_rng(shop).random() != ctrl.reroll_rng(Shop([], [], 0)).random()


def test_event_with_combat_restarts_combat_not_event_on_resume():
    app, ctrl = start(seed=seed_with("event"), auto=False)
    ctrl.scene_overrides = {"event": FakeScene}
    jump_to(ctrl, "event")
    event = app.scene.args[0]
    assert event.id in ctrl.state.seen_events
    ctrl.state.scrap += 30           # Wirkung der aufgelösten Wahl
    ctrl.event_done(EventOutcome(["AMBUSH"], combat="elite"))
    assert isinstance(app.scene, RunPlayScene)
    assert app.scene.world.director.encounter.kind == "elite"
    app_b = FakeApp()
    ctrl_b = RunController.resume(app_b, app_b.meta, auto=True)
    assert isinstance(app_b.scene, RunPlayScene)
    assert ctrl_b.state.scrap == ctrl.state.scrap
    assert app_b.scene.world.director.encounter.kind == "elite"
    finish_combat(app_b, ctrl_b)
    assert isinstance(app_b.scene, MapScene) and ctrl_b.state.pending is None


def test_event_pick_is_fixed_per_node():
    seed = seed_with("event")
    app_a, ctrl_a = start(seed=seed, auto=False)
    ctrl_a.scene_overrides = {"event": FakeScene}
    jump_to(ctrl_a, "event")
    app_b, ctrl_b = start(seed=seed, auto=False)
    ctrl_b.scene_overrides = {"event": FakeScene}
    jump_to(ctrl_b, "event")
    assert app_a.scene.args[0].id == app_b.scene.args[0].id


def test_dock_fallback_repairs_with_threat_ratio():
    app, ctrl = start(threat=3)
    ctrl.state.hp = 2.0
    jump_to(ctrl, "dock")
    assert ctrl.state.hp == pytest.approx(2.0 + 0.3 * ctrl.state.max_hp)
    assert isinstance(app.scene, MapScene)


# ---------------------------------------------------------------------- Persistenz


def test_offer_roundtrip_restores_tuple_stat():
    offer = Offer("stat", "+2 MAX HP", "X", stat=("max_hp", 2.0), price=40)
    back = persist.offer_from_dict(persist.offer_to_dict(offer))
    assert back == offer and isinstance(back.stat, tuple)
    with pytest.raises((KeyError, TypeError, ValueError)):
        persist.offer_from_dict({"kind": "module"})


def test_shop_roundtrip_and_get_event():
    shop = Shop([Offer("repair", "R", "D", stat=("hp", 3), price=30)], [True], rerolls=2, threat_mult=1.25)
    back = persist.shop_from_dict(persist.shop_to_dict(shop))
    assert back == shop
    assert persist.get_event("wormhole").title == "WORMHOLE"
    with pytest.raises(KeyError):
        persist.get_event("nope")


# ---------------------------------------------------------------------- Tagesrun


def test_daily_run_records_score():
    state = new_daily_run(datetime.date(2026, 12, 1))
    app, ctrl = start(state=state)
    ctrl.choose_node(first_choice(ctrl))
    finish_combat(app, ctrl)
    ctrl.choose_node(first_choice(ctrl))
    if isinstance(app.scene, RunPlayScene):
        finish_combat(app, ctrl, won=False)
    else:
        ctrl.abandon()
    board = load_daily()
    entries = board[str(state.seed)]
    assert entries[0]["score"] == daily_score(ctrl.state) > 0
    assert entries[0]["ship"] == state.ship_id


def test_daily_score_rewards_progress_and_victory():
    a = new_run(1, "starblade", 3)
    b = new_run(1, "starblade", 3)
    b.counters["nodes"] = 5
    c = new_run(1, "starblade", 3)
    c.counters.update(nodes=24, bosses=3)
    c.status = "won"
    assert daily_score(a) < daily_score(b) < daily_score(c)


# ---------------------------------------------------------------------- RunPlayScene


def test_run_play_scene_victory_banner_then_result():
    app, ctrl = start()
    ctrl.choose_node(first_choice(ctrl))
    scene = app.scene
    scene.world.director.finished = True
    scene.world.emit("encounter_clear", sector=1, kind="combat")
    scene._handle_events()
    assert scene.clear_timer > 0
    app.step(frames=59)
    assert app.scene is scene
    app.step(frames=3)
    assert isinstance(app.scene, MapScene)
    assert ctrl.state.visited


def test_run_play_scene_pause_abandon():
    app, ctrl = start()
    ctrl.choose_node(first_choice(ctrl))
    scene = app.scene
    app.step(frames=3)
    app.step(InputState(pause=True))
    assert scene.paused
    scene.pause_menu.index = scene.PAUSE_ITEMS.index("ABANDON RUN")
    app.step(InputState(confirm=True))
    assert ctrl.state.status == "lost" and isinstance(app.scene, RunSummaryScene)


def test_run_play_scene_game_over_reports_loss():
    app, ctrl = start()
    ctrl.choose_node(first_choice(ctrl))
    scene = app.scene
    w = scene.world
    w.player.invuln = 0
    w.damage_player(w.player.hp + 50)
    app.step(frames=62)
    assert ctrl.state.status == "lost"


# ---------------------------------------------------------------------- Titel


def test_title_menu_new_run_opens_hangar_and_continue_only_with_save():
    from orbitstrike.scenes.hangar import HangarScene
    from orbitstrike.scenes.title import TitleScene

    app = FakeApp()
    title = TitleScene(app)
    app.change(title)
    assert "CONTINUE RUN" not in title.items
    assert title.items[0] == "NEW RUN" and "ARCADE" in title.items and "DAILY RUN" in title.items
    app.step(frames=10)
    app.step(InputState(confirm=True))
    assert isinstance(app.scene, HangarScene) and app.scene.meta is app.meta
    save_run(new_run(1, "starblade", 0))
    title = TitleScene(app)
    assert title.items[1] == "CONTINUE RUN"


# ---------------------------------------------------------------------- Szenen wenden selbst an


class ApplyingDraft(FakeScene):
    """Wie DraftScene aus Task 11: wendet Angebot 0 selbst an und meldet dann nur den Abschluss."""

    def __init__(self, app, controller, offers) -> None:
        super().__init__(app, controller, offers)
        from orbitstrike.run.rewards import apply_offer

        self.before = controller.state.to_dict()
        apply_offer(controller.state, offers[0])
        self.after = controller.state.to_dict()


def test_scene_callbacks_do_not_apply_choice_twice():
    app, ctrl = start(seed=4, auto=False)
    ctrl.scene_overrides = {"draft": ApplyingDraft}
    ctrl.choose_node(first_choice(ctrl))
    finish_combat(app, ctrl)
    scene = app.scene
    assert isinstance(scene, ApplyingDraft)
    ctrl.draft_done()
    state = ctrl.state.to_dict()
    for key in ("modules", "weapon_level", "weapon_kind", "bonus_stats", "max_hp", "hp", "rockets", "bombs",
                "scrap", "draft_pity"):
        assert state[key] == scene.after[key], key


def test_shop_purchase_by_scene_is_booked_once():
    from orbitstrike.run.shop import buy

    app, ctrl = start(seed=seed_with("shop"), auto=False)
    ctrl.scene_overrides = {"shop": FakeScene}
    ctrl.state.scrap = 500
    jump_to(ctrl, "shop")
    shop = app.scene.args[0]
    assert buy(ctrl.state, shop, len(shop.offers) - 1)   # Bombe
    scrap, bombs = ctrl.state.scrap, ctrl.state.bombs
    ctrl.shop_done()
    assert (ctrl.state.scrap, ctrl.state.bombs) == (scrap, bombs)
    assert load_run().scrap == scrap


def test_event_scene_gets_fixed_rng_and_resolved_outcome_only_routes():
    from orbitstrike.run.events import resolve_choice
    from orbitstrike.run.rng import rng_for

    app, ctrl = start(seed=seed_with("event"), auto=False)
    ctrl.scene_overrides = {"event": FakeScene}
    jump_to(ctrl, "event")
    scene = app.scene
    event = scene.args[0]
    s = ctrl.state
    rng = scene.kwargs["rng"]
    assert rng.random() == rng_for(s.seed, "event", s.sector, s.position, event.id).random()
    choice = [c for c in event.choices if c.available(s)][-1]
    outcome = resolve_choice(s, choice, ctrl.event_rng(event))
    snapshot = s.to_dict()
    outcome.draft = None
    outcome.combat = None
    ctrl.event_done(outcome)
    after = ctrl.state.to_dict()
    for key in ("scrap", "hp", "max_hp", "modules", "rockets", "bombs", "weapon_level"):
        assert after[key] == snapshot[key], key
    assert ctrl.state.pending is None


def test_dock_scene_applies_itself():
    from orbitstrike.run.dock import apply_dock

    app, ctrl = start(auto=False)
    ctrl.scene_overrides = {"dock": FakeScene}
    ctrl.state.hp = 2.0
    jump_to(ctrl, "dock")
    assert isinstance(app.scene, FakeScene)
    apply_dock(ctrl.state, "repair", repair_ratio=0.5)
    hp = ctrl.state.hp
    ctrl.dock_done()
    assert ctrl.state.hp == hp and isinstance(app.scene, MapScene)


def test_combat_scrap_booked_only_after_combat():
    app, ctrl = start()
    ctrl.choose_node(first_choice(ctrl))
    world = app.scene.world
    world.scrap = 9
    assert ctrl.state.scrap == 0
    finish_combat(app, ctrl)
    assert ctrl.state.scrap >= 9 + 15


# ---------------------------------------------------------------------- Nachbesserungen Welle 2


def _broken_run() -> None:
    state = new_run(7, "starblade", 0)
    state.pending = {"node": "zzz", "kind": "event", "event": "gibt_es_nicht"}
    save_run(state)


def test_resume_of_broken_run_clears_it():
    _broken_run()
    app = FakeApp()
    assert RunController.resume(app, app.meta) is None
    assert load_run() is None


def test_title_continue_with_broken_run_hides_continue():
    from orbitstrike.app import App
    from orbitstrike.scenes.title import TitleScene

    class ContinueApp(FakeApp):
        continue_run = App.continue_run

    _broken_run()
    app = ContinueApp()
    title = TitleScene(app)
    app.change(title)
    assert "CONTINUE RUN" in title.items
    app.step(frames=10)
    title.menu.index = title.items.index("CONTINUE RUN")
    app.step(InputState(confirm=True))
    assert isinstance(app.scene, TitleScene) and "CONTINUE RUN" not in app.scene.items


def test_abandon_in_combat_books_harvest_as_loss():
    from orbitstrike.enemies import Drifter

    app, ctrl = start()
    ctrl.choose_node(first_choice(ctrl))
    scene = app.scene
    world = scene.world
    world.add_enemy(Drifter(100, 40))
    world.update(InputState())
    world.kills = 4
    world.director.finished = True          # selbst ein fertiges Gefecht zählt beim Abbruch als verloren
    app.step(InputState(pause=True))
    scene.pause_menu.index = scene.PAUSE_ITEMS.index("ABANDON RUN")
    app.step(InputState(confirm=True))
    s = ctrl.state
    assert s.status == "lost" and isinstance(app.scene, RunSummaryScene)
    assert s.counters["kills"] == 4 and s.counters.get("combats", 0) == 0
    assert "drifter" in s.seen_enemies and "drifter" in ctrl.meta.seen_enemies


def test_abandon_without_result_still_ends_run():
    app, ctrl = start()
    ctrl.abandon(None)
    assert ctrl.state.status == "lost" and load_run() is None


def test_run_package_has_no_audio_calls():
    from pathlib import Path

    import orbitstrike.run as run_pkg

    root = Path(run_pkg.__file__).parent
    for path in root.rglob("*.py"):
        text = path.read_text(encoding="utf-8")
        assert "import audio" not in text and "audio." not in text, path.name


def test_title_daily_asks_before_overwriting_active_run():
    from orbitstrike.scenes.confirm import ConfirmScene
    from orbitstrike.scenes.title import TitleScene

    started = []
    app = FakeApp()
    app.start_run = started.append
    save_run(new_run(1, "starblade", 0))
    title = TitleScene(app)
    app.change(title)
    app.step(frames=10)
    title.menu.index = title.items.index("DAILY RUN")
    app.step(InputState(confirm=True))
    confirm = app.scene
    assert isinstance(confirm, ConfirmScene) and not started
    assert confirm.question == "OVERWRITE CURRENT RUN?"
    app.step(frames=10)
    confirm.menu.index = confirm.ITEMS.index("NO")
    app.step(InputState(confirm=True))
    assert app.scene is title and not started and load_run() is not None
    app.step(frames=2)
    title.menu.index = title.items.index("DAILY RUN")
    app.step(InputState(confirm=True))
    app.step(frames=10)
    app.scene.menu.index = app.scene.ITEMS.index("YES")
    app.step(InputState(confirm=True))
    assert len(started) == 1 and started[0].daily


def test_title_daily_without_active_run_starts_directly():
    from orbitstrike.scenes.title import TitleScene

    started = []
    app = FakeApp()
    app.start_run = started.append
    title = TitleScene(app)
    app.change(title)
    app.step(frames=10)
    title.menu.index = title.items.index("DAILY RUN")
    app.step(InputState(confirm=True))
    assert len(started) == 1
