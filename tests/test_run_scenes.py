"""Belohnungs-, Shop-, Ereignis- und Dock-Szene headless gegen einen Fake-Controller.

Der Fake-Controller hat genau das Protokoll aus dem Plan (Task 10): state, meta, draft_done(),
shop_done(), event_done(outcome), dock_done(). Jede Szene muss per Tastatur und per Maus
bedienbar sein und den passenden Callback genau einmal aufrufen.
"""
from __future__ import annotations

import inspect
import random

import pytest

from orbitstrike import audio
from orbitstrike import config as C
from orbitstrike import icons, run_hud
from orbitstrike.input import InputState
from orbitstrike.run import events as E
from orbitstrike.run import meta as M
from orbitstrike.run import rewards as R
from orbitstrike.run import shop as S
from orbitstrike.run import threat as T
from orbitstrike.run.items import get_item
from orbitstrike.run.state import RunState
from orbitstrike.scenes.dock import DockScene
from orbitstrike.scenes.draft import INPUT_DELAY, DraftScene, Hotspots, synergy_hints, wrap_text
from orbitstrike.scenes.event import EventScene
from orbitstrike.scenes.shop import ShopScene


class FakeApp:
    def __init__(self) -> None:
        self.scene = None

    def change(self, scene) -> None:
        self.scene = scene
        scene.enter()


class FakeController:
    def __init__(self, state: RunState = None, meta: M.MetaProgress = None) -> None:
        self.state = state or RunState(seed=7, ship_id="starblade", position="r1c0")
        self.meta = meta or M.MetaProgress()
        self.calls = []

    def draft_done(self) -> None:
        self.calls.append(("draft_done",))

    def shop_done(self) -> None:
        self.calls.append(("shop_done",))

    def event_done(self, outcome) -> None:
        self.calls.append(("event_done", outcome))

    def dock_done(self) -> None:
        self.calls.append(("dock_done",))


@pytest.fixture(autouse=True)
def quiet(monkeypatch, tmp_path):
    for name in ("play_music", "stop_music", "handle_events"):
        monkeypatch.setattr(audio, name, lambda *a, **k: None)
    monkeypatch.setenv("ORBITSTRIKE_HOME", str(tmp_path))


@pytest.fixture
def sfx(monkeypatch):
    played = []
    monkeypatch.setattr(audio, "play_sfx", lambda name: played.append(name) or False)
    return played


def start(scene_cls, *args, **kw):
    app = FakeApp()
    scene = scene_cls(app, *args, **kw)
    app.change(scene)
    for _ in range(INPUT_DELAY + 1):
        scene.update(InputState())
    return scene


def press(scene, **kw) -> None:
    scene.update(InputState(**kw))


def click_at(scene, rect) -> None:
    x, y, w, h = rect
    cx, cy = x + w / 2, y + h / 2
    scene.update(InputState(mouse_x=cx, mouse_y=cy))
    # Wie PyxelInput: ein Mausklick setzt click und confirm gleichzeitig
    scene.update(InputState(mouse_x=cx, mouse_y=cy, click=True, confirm=True))


# ---------------------------------------------------------------------- Helfer


def test_wrap_text_respects_width():
    lines = wrap_text("DRONES +50% DAMAGE, SHIP +5% PER DRONE", 12)
    assert all(len(line) <= 12 for line in lines)
    assert " ".join(lines) == "DRONES +50% DAMAGE, SHIP +5% PER DRONE"
    assert wrap_text("ABCDEFGHIJKLMNOP", 5) == ["ABCDE", "FGHIJ", "KLMNO", "P"]


def test_hotspots_rows_and_click():
    hs = Hotspots()
    hs.set([("a", (0, 0, 10, 10)), ("b", (20, 0, 10, 10)), ("c", (0, 30, 30, 10))])
    assert hs.update(InputState(right=True)) is None and hs.current() == "b"
    assert hs.update(InputState(down=True)) is None and hs.current() == "c"
    assert hs.update(InputState(up=True)) is None and hs.current() in ("a", "b")
    assert hs.update(InputState(confirm=True)) == hs.current()
    assert hs.update(InputState(mouse_x=200, mouse_y=200, click=True, confirm=True)) is None
    assert hs.update(InputState(mouse_x=5, mouse_y=35, click=True, confirm=True)) == "c"


# ---------------------------------------------------------------------- Draft


def draft_offers():
    return [R.module_offer(get_item("heat_sink")), R.stat_offer(("rockets", 3)),
            R.module_offer(get_item("tungsten_tips"))]


def test_draft_keyboard_takes_offer_once(sfx):
    ctrl = FakeController()
    offers = draft_offers()
    sc = start(DraftScene, ctrl, offers)
    assert "draft_open" in sfx
    press(sc, right=True)
    press(sc, right=True)
    press(sc, confirm=True)
    press(sc, confirm=True)
    assert ctrl.state.modules == ["tungsten_tips"]
    assert ctrl.calls == [("draft_done",)]


def test_draft_mouse_click_on_card():
    ctrl = FakeController()
    sc = start(DraftScene, ctrl, draft_offers())
    rockets = ctrl.state.rockets
    click_at(sc, sc.card_rect(1))
    assert ctrl.state.rockets == rockets + 3
    assert ctrl.calls == [("draft_done",)]


def test_draft_skip_gives_scrap_keyboard(sfx):
    ctrl = FakeController()
    sc = start(DraftScene, ctrl, draft_offers())
    press(sc, down=True)
    press(sc, confirm=True)
    assert ctrl.state.scrap == R.SKIP_SCRAP
    assert ctrl.state.counters["scrap_earned"] == R.SKIP_SCRAP
    assert ctrl.state.modules == []
    assert ctrl.calls == [("draft_done",)]
    assert "scrap" in sfx


def test_draft_skip_by_click():
    ctrl = FakeController()
    sc = start(DraftScene, ctrl, draft_offers())
    click_at(sc, sc.skip_rect())
    assert ctrl.state.scrap == R.SKIP_SCRAP and ctrl.calls == [("draft_done",)]


def test_draft_ignores_input_right_after_opening():
    ctrl = FakeController()
    app = FakeApp()
    sc = DraftScene(app, ctrl, draft_offers())
    app.change(sc)
    sc.update(InputState(confirm=True))
    assert ctrl.calls == []


def test_draft_click_into_empty_space_does_nothing():
    ctrl = FakeController()
    sc = start(DraftScene, ctrl, draft_offers())
    press(sc, mouse_x=2, mouse_y=C.HEIGHT - 2, click=True, confirm=True)
    assert ctrl.calls == []


def test_draft_cards_fit_screen_for_four_offers():
    ctrl = FakeController()
    offers = draft_offers() + [R.stat_offer(("bombs", 1))]
    sc = start(DraftScene, ctrl, offers)
    rects = [sc.card_rect(i) for i in range(4)]
    assert rects[0][0] >= 0 and rects[-1][0] + rects[-1][2] <= C.WIDTH
    for (x0, _, w0, _), (x1, _, _, _) in zip(rects, rects[1:]):
        assert x0 + w0 < x1


def test_synergy_hint_counts_towards_threshold():
    state = RunState(seed=1, ship_id="starblade", modules=["thermal_core"])
    hints = synergy_hints(state, R.module_offer(get_item("heat_sink")))
    assert hints == ["HEAT SYNERGY 2/3"]
    state.modules = ["thermal_core", "heat_sink", "coolant_loop"]
    assert synergy_hints(state, R.module_offer(get_item("overclock"))) == []
    assert synergy_hints(state, R.stat_offer(("rockets", 3))) == []


# ---------------------------------------------------------------------- Shop


def make_shop(state, threat_mult=1.0):
    return S.generate_shop(state, random.Random(3), M.unlocked_modules(M.MetaProgress()), threat_mult)


def test_shop_buys_by_click_and_charges_shop_price(sfx):
    ctrl = FakeController()
    ctrl.state.scrap = 500
    shop = make_shop(ctrl.state, threat_mult=1.25)
    sc = start(ShopScene, ctrl, shop)
    cost = S.shop_price(ctrl.state, shop, 0)
    assert sc.price(0) == cost
    click_at(sc, sc.offer_rect(0))
    assert shop.sold[0] and ctrl.state.scrap == 500 - cost
    assert "buy" in sfx
    assert ctrl.calls == []


def test_shop_rejects_unaffordable_purchase():
    ctrl = FakeController()
    ctrl.state.scrap = 5
    shop = make_shop(ctrl.state)
    sc = start(ShopScene, ctrl, shop)
    before = ctrl.state.to_dict()
    click_at(sc, sc.offer_rect(0))
    press(sc, confirm=True)
    assert not any(shop.sold)
    assert ctrl.state.to_dict() == before
    assert sc.status(0) == (False, "NO SCRAP")


def test_shop_leave_by_keyboard_calls_done_once():
    ctrl = FakeController()
    sc = start(ShopScene, ctrl, make_shop(ctrl.state))
    sc.hot.focus("leave")
    press(sc, confirm=True)
    press(sc, confirm=True)
    assert ctrl.calls == [("shop_done",)]


def test_shop_keyboard_buy():
    ctrl = FakeController()
    ctrl.state.scrap = 500
    shop = make_shop(ctrl.state)
    sc = start(ShopScene, ctrl, shop)
    press(sc, right=True)
    press(sc, confirm=True)
    assert shop.sold[1]


def test_shop_reroll_grey_without_scrap_and_works_with_scrap():
    ctrl = FakeController()
    shop = make_shop(ctrl.state)
    sc = start(ShopScene, ctrl, shop)
    assert not sc.reroll_ready()
    click_at(sc, sc.button_rect("reroll"))
    assert shop.rerolls == 0
    ctrl.state.scrap = 100
    assert sc.reroll_ready()
    click_at(sc, sc.button_rect("reroll"))
    assert shop.rerolls == 1 and ctrl.state.scrap == 100 - S.REROLL_BASE


def test_shop_pay_with_hp_only_with_blood_contract():
    ctrl = FakeController()
    sc = start(ShopScene, ctrl, make_shop(ctrl.state))
    assert "pay_hp" not in sc.hot.keys()

    ctrl = FakeController()
    ctrl.state.modules = ["blood_contract"]
    ctrl.state.hp = ctrl.state.max_hp = 20
    shop = make_shop(ctrl.state)
    sc = start(ShopScene, ctrl, shop)
    assert "pay_hp" in sc.hot.keys()
    click_at(sc, sc.button_rect("pay_hp"))
    assert sc.pay_hp
    i = next(k for k, o in enumerate(shop.offers) if o.kind == "rockets")
    cost = S.hp_cost(S.shop_price(ctrl.state, shop, i))
    click_at(sc, sc.offer_rect(i))
    assert shop.sold[i] and ctrl.state.hp == 20 - cost and ctrl.state.scrap == 0


class SavingController(FakeController):
    """Mit den optionalen Controller-Methoden save_shop, reroll_rng und event_rng."""

    def __init__(self) -> None:
        super().__init__()
        self.saved = []
        self.rng_calls = []

    def save_shop(self, shop) -> None:
        self.saved.append((list(shop.sold), shop.rerolls, self.state.scrap))

    def reroll_rng(self, shop):
        self.rng_calls.append(("reroll", shop.rerolls))
        return random.Random(99)

    def event_rng(self, event):
        self.rng_calls.append(("event", event.id))
        return random.Random(5)


def test_shop_saves_after_buy_and_reroll_only_on_success():
    ctrl = SavingController()
    ctrl.state.scrap = 500
    shop = make_shop(ctrl.state)
    sc = start(ShopScene, ctrl, shop)
    click_at(sc, sc.offer_rect(0))
    assert len(ctrl.saved) == 1 and ctrl.saved[0][0][0] is True
    click_at(sc, sc.offer_rect(0))                 # schon verkauft: kein Speichern
    assert len(ctrl.saved) == 1
    click_at(sc, sc.button_rect("reroll"))
    assert len(ctrl.saved) == 2 and ctrl.saved[1][1] == 1
    assert ctrl.rng_calls == [("reroll", 0)]        # Zufall kommt vom Controller


def test_shop_without_save_shop_still_works():
    ctrl = FakeController()
    ctrl.state.scrap = 500
    shop = make_shop(ctrl.state)
    sc = start(ShopScene, ctrl, shop)
    click_at(sc, sc.offer_rect(0))
    click_at(sc, sc.button_rect("reroll"))
    assert shop.sold.count(True) <= 1 and shop.rerolls == 1


def test_shop_enter_plays_shop_music(monkeypatch):
    played = []
    monkeypatch.setattr(audio, "play_music", played.append)
    ctrl = FakeController()
    start(ShopScene, ctrl, make_shop(ctrl.state))
    assert played == ["shop"]


def test_event_rng_comes_from_controller():
    ctrl = SavingController()
    sc = start(EventScene, ctrl, event_by_id("derelict_freighter"))
    sc.rng()
    sc.rng()
    assert ctrl.rng_calls == [("event", "derelict_freighter")]


# ---------------------------------------------------------------------- Ereignis


def event_by_id(eid):
    return next(e for e in E.EVENTS if e.id == eid)


def finish_typing(sc) -> None:
    for _ in range(400):
        if not sc.typing():
            return
        sc.update(InputState())
    raise AssertionError("Text tippt endlos")


def test_event_keyboard_choice_then_continue():
    ctrl = FakeController()
    sc = start(EventScene, ctrl, event_by_id("derelict_freighter"))
    finish_typing(sc)
    press(sc, down=True)            # SALVAGE SCRAP
    press(sc, confirm=True)
    assert ctrl.state.scrap == 30 and sc.outcome is not None
    assert ctrl.calls == []
    finish_typing(sc)
    press(sc, confirm=True)
    press(sc, confirm=True)
    assert len(ctrl.calls) == 1
    name, outcome = ctrl.calls[0]
    assert name == "event_done" and outcome is sc.outcome


def test_event_click_on_unavailable_choice_is_ignored():
    ctrl = FakeController()
    ctrl.state.scrap = 0
    event = event_by_id("smuggler")
    sc = start(EventScene, ctrl, event)
    finish_typing(sc)
    assert not sc.choice_available(0)
    click_at(sc, sc.choice_rect(0))
    assert sc.outcome is None and ctrl.state.scrap == 0
    click_at(sc, sc.choice_rect(2))    # LEAVE
    assert sc.outcome is not None
    finish_typing(sc)
    click_at(sc, sc.continue_rect())
    assert [c[0] for c in ctrl.calls] == ["event_done"]


def test_event_confirm_while_typing_only_skips_text():
    ctrl = FakeController()
    sc = start(EventScene, ctrl, event_by_id("derelict_freighter"))
    assert sc.typing()
    press(sc, confirm=True)
    assert not sc.typing() and sc.outcome is None


# ---------------------------------------------------------------------- Dock


def test_dock_repair_by_keyboard_uses_threat_ratio():
    state = RunState(seed=1, ship_id="starblade", threat=3, hp=2, max_hp=10)
    ctrl = FakeController(state)
    sc = start(DockScene, ctrl)
    assert sc.hot.current() == "repair"
    press(sc, confirm=True)
    press(sc, confirm=True)
    assert state.hp == pytest.approx(2 + 10 * T.dock_repair_ratio(3))
    assert ctrl.calls == [("dock_done",)]


def test_dock_upgrade_by_click():
    ctrl = FakeController()
    sc = start(DockScene, ctrl)
    click_at(sc, sc.option_rect("upgrade_weapon"))
    assert ctrl.state.weapon_level == 2 and ctrl.calls == [("dock_done",)]


def test_dock_remove_module_selection():
    state = RunState(seed=1, ship_id="starblade", modules=["heat_sink", "tungsten_tips"])
    ctrl = FakeController(state)
    sc = start(DockScene, ctrl)
    click_at(sc, sc.option_rect("remove_module"))
    assert sc.removing and ctrl.calls == []
    press(sc, back=True)               # zurück zur Auswahl
    assert not sc.removing and sc.hot.current() == "remove_module"
    press(sc, confirm=True)
    assert sc.removing
    click_at(sc, sc.module_rect(1))
    assert state.modules == ["heat_sink"] and ctrl.calls == [("dock_done",)]


def test_dock_unavailable_option_ignored():
    ctrl = FakeController()            # keine Module
    sc = start(DockScene, ctrl)
    click_at(sc, sc.option_rect("remove_module"))
    assert not sc.removing and ctrl.calls == []


# ---------------------------------------------------------------------- Icons und Run-HUD


def test_icon_style_by_tag_and_rarity():
    style = icons.icon_style(get_item("heat_sink"))
    assert style.letter == "H"
    assert style.border == icons.RARITY_COLORS[get_item("heat_sink").rarity]
    assert style.shape == icons.TAG_SHAPES["heat"]
    assert icons.RARITY_COLORS == {"common": C.GRAY, "rare": C.CYAN, "epic": C.PINK, "legendary": C.YELLOW}
    params = list(inspect.signature(icons.draw_item_icon).parameters)
    assert params == ["x", "y", "item", "frame"]


def test_run_hud_module_layout_caps_at_sixteen():
    ids = [f"m{i}" for i in range(20)]
    visible, extra = run_hud.module_layout(ids)
    assert len(visible) == run_hud.MAX_ICONS == 16 and extra == 4
    assert run_hud.module_layout(ids[:3]) == (ids[:3], 0)


class FakeWorld:
    def __init__(self) -> None:
        self.frame = 0
        self.events = []
        self.flags = {}


def test_run_hud_flashes_on_module_trigger():
    world = FakeWorld()
    flash = run_hud.TriggerFlash()
    world.frame = 1
    world.events = [("module_trigger", {"id": "heat_sink"})]
    flash.update(world)
    assert flash.level("heat_sink") > 0 and flash.level("tungsten_tips") == 0
    flash.update(world)                # gleicher Frame zählt nicht doppelt
    first = flash.level("heat_sink")
    world.events = []
    for f in range(2, 2 + run_hud.FLASH_FRAMES):
        world.frame = f
        flash.update(world)
    assert first == run_hud.FLASH_FRAMES and flash.level("heat_sink") == 0


def test_run_hud_synergies_from_world_flags():
    world = FakeWorld()
    assert run_hud.active_synergies(world) == []
    world.flags["synergies"] = ["heat", "volt"]
    assert run_hud.active_synergies(world) == ["heat", "volt"]


def test_buttons_have_rects_before_first_update():
    # App.update wechselt die Szene, danach zeichnet Pyxel sie vor ihrem ersten update
    draft = DraftScene(FakeApp(), FakeController(), draft_offers())
    assert draft.hot_rect("skip") == draft.skip_rect()
    state = RunState(seed=7, ship_id="starblade", position="r1c0", scrap=100)
    shop = ShopScene(FakeApp(), FakeController(state), make_shop(state))
    assert shop.button_rect("leave")[2] > 0
