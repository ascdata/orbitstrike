"""Wirkungstests der 43 Module: je Modul ein kleines Szenario, das genau die Wirkung prüft."""
from __future__ import annotations

from typing import Callable, Set

import pytest

from orbitstrike import config as C
from orbitstrike.entities import Bullet, Enemy, Rocket
from orbitstrike.enemies import Drifter, Gunship
from orbitstrike.input import InputState
from orbitstrike.run.items import all_items, get_item, make_module, run_effect
from orbitstrike.run.loadout import apply_loadout
from orbitstrike.run.modules import ALL_MODULE_IDS
from orbitstrike.run.state import RunState
from orbitstrike.world import World

TESTED_IDS: Set[str] = set()


def covers(*ids: str) -> Callable:
    """Markiert einen Test als Wirkungstest der genannten Module (füllt TESTED_IDS)."""
    TESTED_IDS.update(ids)

    def deco(fn: Callable) -> Callable:
        return fn

    return deco


class Dummy(Enemy):
    """Stillstehender Gegner ohne eigenes Verhalten."""

    name = "dummy"
    radius = 8.0
    score_value = 1

    def __init__(self, x: float, y: float, hp: float = 100.0, elite: bool = False) -> None:
        self.max_hp = float(hp)
        super().__init__(x, y)
        self.elite = elite


def arena(module_ids, seed: int = 1) -> World:
    w = World(seed=seed)
    w.director.update = lambda world: None
    apply_loadout(w, {}, list(module_ids))
    return w


def dummy(w: World, hp: float = 100.0, x: float = 240.0, y: float = 100.0, elite: bool = False) -> Dummy:
    e = Dummy(x, y, hp, elite)
    w.add_enemy(e)
    return e


def hit(w: World, e: Enemy, dmg: float, source: str = "weapon") -> float:
    """Ein Projektiltreffer wie in World._collide, ohne Bewegung."""
    b = Bullet(e.x, e.y, 0, 0, damage=dmg, source=source)
    d = w.hooks.filter("bullet_hit", dmg, w, bullet=b, enemy=e)
    w.damage_enemy(e, d, source="bullet" if source == "weapon" else source)
    return d


def events(w: World, name: str) -> list:
    return [d for n, d in w.events if n == name]


def triggers(w: World, module_id: str) -> int:
    return sum(1 for d in events(w, "module_trigger") if d.get("id") == module_id)


def spawn_wave(w: World, count: int) -> None:
    for i in range(count):
        x = 30 + (i * 37) % 420
        y = 30 + (i * 23) % 150
        if i % 3 == 0:
            w.add_enemy(Gunship(x, y, level=1.0, hold_y=y))
        else:
            w.add_enemy(Drifter(x, y, level=1.0))


# ---------------------------------------------------------------------- Registry


SPEC_COUNTS = {"heat": 6, "kinetic": 6, "rocket": 5, "drone": 5, "shield": 5, "volt": 4, "cryo": 4, "scrap": 4}


def test_all_43_registered_with_spec_tags():
    assert len(ALL_MODULE_IDS) == 43 and len(set(ALL_MODULE_IDS)) == 43
    registered = {d.id for d in all_items()}
    assert set(ALL_MODULE_IDS) <= registered
    counts: dict = {}
    for mid in ALL_MODULE_IDS:
        tags = get_item(mid).tags
        assert len(tags) <= 1
        key = tags[0] if tags else "none"
        counts[key] = counts.get(key, 0) + 1
    assert counts == dict(SPEC_COUNTS, none=4)
    rarities = [get_item(m).rarity for m in ALL_MODULE_IDS]
    assert rarities.count("legendary") == 2
    assert get_item("phoenix_core").rarity == "legendary" and get_item("singularity").rarity == "legendary"


def test_names_are_uppercase_and_short():
    for mid in ALL_MODULE_IDS:
        d = get_item(mid)
        assert d.name == d.name.upper() and d.desc == d.desc.upper()
        assert d.name.replace(" ", "_").lower() == mid
        assert 0 < len(d.desc) <= 40
    assert "SHOOTS DOWN" in get_item("interceptor").desc
    assert "LETHAL" in get_item("emergency_field").desc


# ---------------------------------------------------------------------- HEAT


@covers("thermal_core")
def test_thermal_core_bonus_only_when_hot():
    w = arena(["thermal_core"])
    e = dummy(w, hp=100)
    w.player.weapon.heat = 10
    hit(w, e, 1.0)
    low = 100 - e.hp
    w.player.weapon.heat = 20
    hit(w, e, 1.0)
    assert (100 - low - e.hp) == pytest.approx(low * 1.25)


@covers("heat_sink", "coolant_loop", "overclock")
def test_heat_stat_modules():
    assert arena(["heat_sink"]).stats.get("heat_gen") == pytest.approx(0.8)
    assert arena(["coolant_loop"]).stats.get("heat_cool") == pytest.approx(1.4)
    w = arena(["overclock"])
    assert w.stats.get("fire_rate") == pytest.approx(1.3) and w.stats.get("heat_gen") == pytest.approx(1.3)


@covers("vent_nova")
def test_vent_nova_shockwave_on_overheat():
    w = arena(["vent_nova"])
    p = w.player
    near = dummy(w, hp=10, x=p.x + 60, y=p.y)
    far = dummy(w, hp=10, x=p.x - 150, y=p.y - 100)
    w.add_enemy_bullet(Bullet(p.x - 50, p.y, 0, 0, kind="enemy"))
    w.add_enemy_bullet(Bullet(p.x - 150, p.y - 150, 0, 0, kind="enemy"))
    p.weapon.heat = C.MAX_HEAT - 0.1
    w.update(InputState(fire=True))
    assert p.weapon.overheated
    assert near.hp == pytest.approx(4)
    assert far.hp == pytest.approx(10)
    assert len(w.enemy_bullets) == 1
    assert triggers(w, "vent_nova") == 1


@covers("ember_rounds")
def test_ember_rounds_burn_only_above_70_percent():
    w = arena(["ember_rounds"])
    cold, hot = dummy(w, x=100), dummy(w, x=300)
    w.player.weapon.heat = C.MAX_HEAT * 0.6
    hit(w, cold, 1.0)
    w.player.weapon.heat = C.MAX_HEAT * 0.8
    hit(w, hot, 1.0)
    assert "burn" not in cold.status and "burn" in hot.status


# ---------------------------------------------------------------------- KINETIC


@covers("tungsten_tips", "targeting_lens", "hollow_point", "rail_accelerator")
def test_kinetic_stat_modules():
    assert arena(["tungsten_tips"]).stats.get("pierce") == 1
    assert arena(["targeting_lens"]).stats.get("crit_chance") == pytest.approx(0.1)
    assert arena(["hollow_point"]).stats.get("crit_mult") == pytest.approx(3.0)
    w = arena(["rail_accelerator"])
    assert w.stats.get("projectile_speed") == pytest.approx(1.4) and w.stats.get("damage") == pytest.approx(1.15)


@covers("twin_barrel")
def test_twin_barrel_adds_two_projectiles():
    base = arena([])
    base.update(InputState(fire=True))
    w = arena(["twin_barrel"])
    w.update(InputState(fire=True))
    assert len(w.volley) == len(base.volley) + 2
    assert w.stats.get("damage") == pytest.approx(0.85)


@covers("split_chamber")
def test_split_chamber_every_fourth_hit_and_splinters_do_not_split():
    w = arena(["split_chamber"])
    e = dummy(w, hp=1000)
    for _ in range(3):
        hit(w, e, 1.0)
    assert not [b for b in w.player_bullets if getattr(b, "source", "") == "split"]
    hit(w, e, 1.0)
    splits = [b for b in w.player_bullets if getattr(b, "source", "") == "split"]
    assert len(splits) == 3
    assert all(e.id in b.hit_ids for b in splits)
    for _ in range(12):
        hit(w, e, 1.0, source="split")
    assert len([b for b in w.player_bullets if b.source == "split"]) == 3
    assert triggers(w, "split_chamber") == 1


# ---------------------------------------------------------------------- ROCKET


@covers("ammo_printer")
def test_ammo_printer_adds_rocket_every_8_seconds():
    w = arena(["ammo_printer"])
    start = w.player.rockets
    for _ in range(8 * C.FPS - 1):
        w.update(InputState())
    assert w.player.rockets == start
    w.update(InputState())
    assert w.player.rockets == start + 1


@covers("payload_plus")
def test_payload_plus_stats():
    w = arena(["payload_plus"])
    assert w.stats.get("rocket_damage") == pytest.approx(1.5) and w.stats.get("rocket_radius") == pytest.approx(1.3)


@covers("kill_reload")
def test_kill_reload_on_elite_kill_only():
    w = arena(["kill_reload"])
    start = w.player.rockets
    hit(w, dummy(w, hp=1), 5.0)
    assert w.player.rockets == start
    hit(w, dummy(w, hp=1, elite=True), 5.0)
    assert w.player.rockets == start + 2


@covers("micro_missiles")
def test_micro_missiles_split_player_rockets_only():
    w = arena(["micro_missiles"])
    w.update(InputState(rocket=True))
    rockets = [b for b in w.player_bullets if isinstance(b, Rocket)]
    assert len(rockets) == 3
    assert sorted(r.source for r in rockets) == ["micro", "micro", "player"]
    w.hooks.call("rocket", w, rocket=Rocket(100, 100, source="cluster"))
    assert len([b for b in w.player_bullets if isinstance(b, Rocket)]) == 3


@covers("cluster_bomb")
def test_cluster_bomb_releases_six_rockets_without_micro_split():
    w = arena(["cluster_bomb", "micro_missiles"])
    w.update(InputState(bomb=True))
    rockets = [b for b in w.player_bullets if isinstance(b, Rocket)]
    assert len(rockets) == 6 and all(r.source == "cluster" for r in rockets)


# ---------------------------------------------------------------------- DRONE


def _drone_bullets(w: World) -> list:
    return [b for b in w.player_bullets if getattr(b, "source", "") == "drone"]


def _weapon_bullet(w: World) -> Bullet:
    return [b for b in w.player_bullets if getattr(b, "source", "") == "weapon"][0]


@covers("wingman")
def test_wingman_drone_fires_with_quarter_damage():
    w = arena(["wingman"])
    assert len(w.allies) == 1
    w.update(InputState(fire=True))
    drone = _drone_bullets(w)
    assert len(drone) == 1
    assert drone[0].damage == pytest.approx(_weapon_bullet(w).damage * 0.25)


@covers("drone_link")
def test_drone_link_boosts_drones_and_ship():
    w = arena(["wingman", "drone_link"])
    w.update(InputState(fire=True))
    assert _drone_bullets(w)[0].damage == pytest.approx(_weapon_bullet(w).damage * 0.25 * 1.5)
    assert hit(w, dummy(w), 1.0) == pytest.approx(1.05)
    assert hit(w, dummy(w), 1.0, source="drone") == pytest.approx(1.0)


@covers("orbit_saw")
def test_orbit_saw_damages_on_contact():
    w = arena(["orbit_saw"])
    assert len(w.allies) == 1
    p = w.player
    e = dummy(w, hp=50, x=p.x + 30, y=p.y)
    for _ in range(60):
        w.update(InputState())
    assert e.hp < 50


@covers("interceptor")
def test_interceptor_shoots_enemy_bullet_every_two_seconds():
    w = arena(["interceptor"])
    p = w.player
    for i in range(2):
        w.add_enemy_bullet(Bullet(p.x + 60 + i * 10, p.y - 50, 0, 0, kind="enemy"))
    for _ in range(2 * C.FPS):
        w.update(InputState())
    assert len(w.enemy_bullets) == 1
    for _ in range(2 * C.FPS):
        w.update(InputState())
    assert len(w.enemy_bullets) == 0


@covers("repair_bot")
def test_repair_bot_heals_after_combat():
    state = RunState(seed=1, ship_id="starblade", hp=5.0, max_hp=10.0)
    bot = make_module("repair_bot")
    bot.on_combat_end(state)
    assert state.hp == 6.0
    state.hp = 10.0
    bot.on_combat_end(state)
    assert state.hp == 10.0


# ---------------------------------------------------------------------- SHIELD


@covers("capacitor")
def test_capacitor_starts_combat_with_shield():
    w = arena(["capacitor"])
    w.hooks.call("combat_start", w)
    assert w.player.shield == 1


@covers("overshield")
def test_overshield_raises_cap_and_recharges():
    w = arena(["overshield"])
    assert w.stats.get("shield_max") == 4
    for _ in range(20 * C.FPS - 1):
        w.update(InputState())
    assert w.player.shield == 0
    w.update(InputState())
    assert w.player.shield == 1


@covers("reflector")
def test_reflector_throws_bullets_back_on_shield_hit():
    w = arena(["reflector"])
    w.damage_player(1)
    assert not [b for b in w.player_bullets if b.source == "reflect"]
    w.player.invuln = 0
    w.player.shield = 1
    w.damage_player(1)
    assert len([b for b in w.player_bullets if b.source == "reflect"]) == 5
    assert w.player.shield == 0


@covers("graze_core")
def test_graze_core_cools_and_gives_scrap():
    w = arena(["graze_core"])
    p = w.player
    p.weapon.heat = 10.0
    w.add_enemy_bullet(Bullet(p.x + 12, p.y, 0, 0, kind="enemy"))
    w.update(InputState())
    assert w.scrap == 1
    assert p.weapon.heat == pytest.approx(10.0 - C.HEAT_COOLDOWN - 2.0)


@covers("emergency_field")
def test_emergency_field_once_below_30_percent():
    w = arena(["emergency_field"])
    p = w.player
    w.add_enemy_bullet(Bullet(100, 100, 0, 0, kind="enemy"))
    w.damage_player(p.max_hp * 0.8)
    w.update(InputState())
    assert p.invuln >= 80 and not w.enemy_bullets
    assert triggers(w, "emergency_field") == 1
    p.invuln = 0
    w.update(InputState())
    assert p.invuln == 0


def test_emergency_field_saves_from_lethal_hit_once():
    w = arena(["emergency_field"])
    p = w.player
    w.damage_player(p.max_hp + 5)
    assert not w.game_over and p.hp == 1 and p.invuln >= 80
    p.invuln = 0
    w.damage_player(p.max_hp + 5)
    assert w.game_over


# ---------------------------------------------------------------------- VOLT


def _ring(w: World, n: int, hp: float = 100.0) -> list:
    """n Gegner im Abstand 30 nebeneinander, alle in Blitzreichweite des Nachbarn."""
    return [dummy(w, hp=hp, x=60 + i * 30, y=100) for i in range(n)]


@covers("arc_emitter")
def test_arc_emitter_sometimes_chains_but_never_from_splinters():
    w = arena(["arc_emitter"])
    es = _ring(w, 5, hp=10000)
    for _ in range(60):
        hit(w, es[0], 1.0)
    chains = events(w, "chain")
    assert 1 <= len(chains) <= 30
    assert all(len(c["points"]) == 4 for c in chains)
    assert es[3].hp < 10000 and es[4].hp == 10000
    w2 = arena(["arc_emitter"])
    es2 = _ring(w2, 5, hp=10000)
    for _ in range(60):
        hit(w2, es2[0], 1.0, source="split")
    assert not events(w2, "chain")


@covers("static_build")
def test_static_build_every_tenth_hit():
    w = arena(["static_build"])
    es = _ring(w, 4)
    for _ in range(9):
        hit(w, es[0], 1.0)
    assert not events(w, "chain")
    hit(w, es[0], 1.0)
    assert len(events(w, "chain")) == 1
    assert [e.hp for e in es[1:]] == [98.0, 98.0, 98.0]


@covers("tesla_hull")
def test_tesla_hull_contact_lightning_and_halved_contact_damage():
    w = arena(["tesla_hull"])
    assert w.stats.get("contact_damage_taken") == pytest.approx(0.5)
    p = w.player
    near = dummy(w, x=p.x + 40, y=p.y - 20)
    w.damage_player(2, contact=True)
    assert p.hp == pytest.approx(C.PLAYER_MAX_HP - 1)
    assert near.hp == pytest.approx(98)
    assert len(events(w, "chain")) == 1


@covers("storm_cell")
def test_storm_cell_two_more_targets():
    w = arena(["static_build", "storm_cell"])
    es = _ring(w, 8)
    for _ in range(10):
        hit(w, es[0], 1.0)
    damaged = [e for e in es[1:] if e.hp < 100]
    assert len(damaged) == 5


# ---------------------------------------------------------------------- CRYO


@covers("cryo_rounds")
def test_cryo_rounds_twenty_percent_slow():
    w = arena(["cryo_rounds"])
    es = [dummy(w, x=10 + i * 9, y=50 + (i % 5) * 20) for i in range(50)]
    for e in es:
        hit(w, e, 1.0)
    slowed = sum(1 for e in es if "slow" in e.status)
    assert 3 <= slowed <= 20


@covers("shatter")
def test_shatter_bonus_on_slowed():
    w = arena(["shatter"])
    a, b = dummy(w, x=100), dummy(w, x=300)
    w.apply_status(b, "slow", 60)
    assert hit(w, a, 1.0) == pytest.approx(1.0)
    assert hit(w, b, 1.0) == pytest.approx(1.4)


@covers("frost_wake")
def test_frost_wake_bomb_freezes_survivors():
    w = arena(["frost_wake"])
    e = dummy(w, hp=5000)
    w.update(InputState(bomb=True))
    assert "freeze" in e.status and e.status["freeze"] >= 80


def test_frost_wake_field_freezes_enemies_arriving_after_bomb():
    w = arena(["frost_wake"])
    w.update(InputState(bomb=True))
    late = Drifter(200, 60, level=1.0)
    w.add_enemy(late)
    w.update(InputState())
    assert "freeze" in late.status
    y = late.y
    for _ in range(20):
        w.update(InputState())
    assert late.y == y                      # eingefroren bewegt er sich nicht
    for _ in range(3 * C.FPS):
        w.update(InputState())
    after = Drifter(300, 60, level=1.0)
    w.add_enemy(after)
    w.update(InputState())
    assert "freeze" not in after.status     # Frostfeld ist nach 3 s vorbei
    w2 = arena([])
    w2.update(InputState(bomb=True))
    plain = Drifter(200, 60, level=1.0)
    w2.add_enemy(plain)
    w2.update(InputState())
    assert "freeze" not in plain.status


@covers("absolute_zero")
def test_absolute_zero_spreads_slow_on_kill():
    w = arena(["absolute_zero"])
    victim = dummy(w, hp=1, x=200)
    near = dummy(w, x=240)
    far = dummy(w, x=400)
    w.apply_status(victim, "slow", 60)
    hit(w, victim, 5.0)
    assert "slow" in near.status and "slow" not in far.status


# ---------------------------------------------------------------------- SCRAP


@covers("salvage_magnet")
def test_salvage_magnet_stats():
    w = arena(["salvage_magnet"])
    assert w.stats.get("pickup_radius") == pytest.approx(1.6) and w.stats.get("scrap_gain") == pytest.approx(1.2)


@covers("bounty_chip")
def test_bounty_chip_doubles_elite_scrap():
    w = arena(["bounty_chip"])
    w.scrap_drops = True
    hit(w, dummy(w, hp=1), 5.0)
    assert len(w.pickups) == 1
    hit(w, dummy(w, hp=1, elite=True), 5.0)
    assert len(w.pickups) == 3


@covers("compound_interest")
def test_compound_interest_ten_percent_capped():
    m = make_module("compound_interest")
    for before, after in ((100, 110), (400, 425), (5, 5)):
        s = RunState(seed=1, ship_id="starblade", scrap=before)
        m.on_combat_end(s)
        assert s.scrap == after


@covers("blood_contract", "lucky_star")
def test_run_wide_module_effects():
    assert run_effect(["blood_contract"], "hp_payment", 0) == 1
    assert run_effect(["lucky_star"], "draft_size", 3) == 4
    assert make_module("blood_contract").run_effects == {"hp_payment": 1}
    assert make_module("lucky_star").run_effects == {"draft_size": 1}


# ---------------------------------------------------------------------- Ohne Tag


@covers("glass_cannon")
def test_glass_cannon_damage_up_hp_down_once():
    w = arena(["glass_cannon"])
    assert w.stats.get("damage") == pytest.approx(1.5)
    assert w.player.max_hp == pytest.approx(6.0) and w.player.hp <= 6.0
    apply_loadout(w, {}, ["glass_cannon"])
    assert w.player.max_hp == pytest.approx(6.0)


@covers("phoenix_core")
def test_phoenix_core_once_per_run():
    w = arena(["phoenix_core"])
    p = w.player
    w.damage_player(99)
    assert not w.game_over and p.hp == pytest.approx(p.max_hp * 0.5)
    assert w.flags["phoenix_used"] is True
    p.invuln = 0
    w.damage_player(99)
    assert w.game_over


def test_phoenix_core_not_after_earlier_use():
    w = World(seed=1)
    w.flags["phoenix_used_before"] = True
    apply_loadout(w, {}, ["phoenix_core"])
    w.damage_player(99)
    assert w.game_over


@covers("singularity")
def test_singularity_adds_black_hole_to_normal_bomb():
    w = arena(["singularity"])
    boss_like = dummy(w, hp=5000, x=200, y=150)
    bombs = w.player.bombs
    w.update(InputState(bomb=True))
    assert w.player.bombs == bombs - 1
    assert boss_like.hp == pytest.approx(5000 - 999)       # normale Bombe wirkt weiter
    holes = [a for a in w.allies if type(a).__name__ == "BlackHole"]
    assert len(holes) == 1
    hole = holes[0]
    w.add_enemy_bullet(Bullet(hole.x + 60, hole.y, 0, 0, kind="enemy"))
    d0 = abs(boss_like.x - hole.x) + abs(boss_like.y - hole.y)
    for _ in range(40):
        w.update(InputState())
    assert not w.enemy_bullets
    assert abs(boss_like.x - hole.x) + abs(boss_like.y - hole.y) < d0
    for _ in range(4 * C.FPS):
        w.update(InputState())
    assert not [a for a in w.allies if type(a).__name__ == "BlackHole"]


def test_singularity_pulls_enemies_arriving_after_bomb():
    def run(ids):
        w = arena(ids)
        w.update(InputState(bomb=True))
        e = Drifter(120, 100, level=1.0)
        w.add_enemy(e)
        for _ in range(30):
            w.update(InputState())
        hx, hy = w.player.x, max(60.0, w.player.y - 120)
        return abs(e.x - hx) + abs(e.y - hy), e.alive

    with_hole, _ = run(["singularity"])
    without, _ = run([])
    assert with_hole < without - 20


# ---------------------------------------------------------------------- Zusammenspiel


@pytest.mark.parametrize("order", [["emergency_field", "phoenix_core"], ["phoenix_core", "emergency_field"]])
def test_emergency_field_saves_before_phoenix_in_any_order(order):
    w = arena(order)
    p = w.player
    w.damage_player(99)
    assert p.hp == 1 and not w.flags.get("phoenix_used")
    p.invuln = 0
    w.damage_player(99)
    assert not w.game_over and w.flags["phoenix_used"] is True
    assert p.hp == pytest.approx(p.max_hp * 0.5)
    p.invuln = 0
    w.damage_player(99)
    assert w.game_over


def test_phoenix_not_reattached_after_use_in_same_world():
    w = arena(["phoenix_core"])
    w.damage_player(99)
    apply_loadout(w, {}, ["phoenix_core"])
    w.player.invuln = 0
    w.damage_player(99)
    assert w.game_over


def test_glass_cannon_rounds_max_hp():
    w = World(seed=1)
    w.player.hp = w.player.max_hp = 9.0
    apply_loadout(w, {}, ["glass_cannon"])
    assert w.player.max_hp == 5.0 and w.player.hp == 5.0


def test_static_build_no_trigger_without_target():
    w = arena(["static_build"])
    e = dummy(w)
    for _ in range(10):
        hit(w, e, 1.0)
    assert not events(w, "chain") and triggers(w, "static_build") == 0


def test_drone_link_counts_interceptor():
    w = arena(["interceptor", "drone_link"])
    assert hit(w, dummy(w), 1.0) == pytest.approx(1.05)


def test_apply_loadout_twice_with_all_modules_is_idempotent():
    w = arena(ALL_MODULE_IDS)

    def snap() -> tuple:
        return ({k: len(v) for k, v in w.hooks._hooks.items()}, len(w.allies), len(w.stats.mods), w.player.max_hp)

    before = snap()
    apply_loadout(w, {}, list(ALL_MODULE_IDS))
    assert snap() == before


def test_ally_limit_32_is_reached_and_held():
    w = arena(["singularity", "wingman", "orbit_saw", "interceptor"])
    before = len(w.allies)                  # 3 Drohnen plus Wingman der DRONE-Synergie
    w.player.bombs = 50
    for _ in range(40):
        w.use_bomb()
    assert len(w.allies) == 32
    assert triggers(w, "singularity") == 32 - before
    w.update(InputState(fire=True))
    assert len(w.allies) <= 32


# ---------------------------------------------------------------------- Gesamt


def test_every_module_has_a_test():
    assert set(ALL_MODULE_IDS) <= TESTED_IDS


def test_all_modules_together_stay_bounded():
    w = arena(ALL_MODULE_IDS)
    w.player.hp = w.player.max_hp = 10_000
    w.player.rockets = 30
    w.player.bombs = 5
    spawn_wave(w, 30)
    max_bullets = max_allies = max_effects = 0
    for _ in range(1800):
        w.update(InputState(fire=True, rocket=w.frame % 20 == 0, bomb=w.frame % 300 == 0))
        if w.frame % 300 == 150:
            spawn_wave(w, 30)
            w.player.bombs = 5
        max_bullets = max(max_bullets, len(w.player_bullets))
        max_allies = max(max_allies, len(w.allies))
        max_effects = max(max_effects, len(w.effects))
    assert max_bullets < 600 and max_allies <= 32 and max_effects <= 600
    assert w.kills > 30
