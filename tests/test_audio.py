from __future__ import annotations

import pytest

from orbitstrike import audio

KNOWN = [
    ("shoot", {}), ("overheat", {}), ("rocket", {}), ("bomb", {}),
    ("explosion", {"size": 8}), ("explosion", {"size": 40}),
    ("enemy_hit", {"boss": False}), ("enemy_hit", {"boss": True}),
    ("enemy_killed", {"name": "x", "score": 10}), ("boss_defeated", {"name": "b", "score": 500}),
    ("player_hit", {"hp": 2}), ("player_dead", {}), ("shield_hit", {}),
    ("pickup", {"kind": "heal"}), ("pickup", {"kind": "weapon"}),
    ("stage_start", {"stage": 1}), ("wave_start", {}), ("boss_warning", {}),
    ("boss_spawn", {"name": "b"}), ("stage_clear", {"stage": 1}), ("boss_phase", {"phase": 2}),
    ("cooled", {}), ("weapon_upgrade", {}), ("weapon_switch", {}), ("weapon_max", {}),
    ("shoot", {"weapon": "laser"}), ("shoot", {"weapon": "spread"}), ("shoot", {"weapon": "wave"}),
    ("shoot", {"weapon": "swarm"}), ("shoot", {"weapon": "blaster"}), ("shoot", {"weapon": "neu"}),
]


class FakeBackend:
    def __init__(self) -> None:
        self.calls: list = []

    def play(self, ch, snd):
        self.calls.append(("play", ch, snd))

    def playm(self, msc, loop):
        self.calls.append(("playm", msc, loop))

    def stop(self, ch):
        self.calls.append(("stop", ch))

    def gain(self, ch, value):
        self.calls.append(("gain", ch, value))

    def played_sfx(self):
        names = list(audio._SFX_DEFS)
        return [names[c[2] - audio._SND_SFX_BASE] for c in self.calls if c[0] == "play"]

    def played_music(self):
        return [c[1] for c in self.calls if c[0] == "playm"]


@pytest.fixture(autouse=True)
def clean_state(monkeypatch):
    monkeypatch.setattr(audio, "_backend", None)
    monkeypatch.setattr(audio, "_ready", False)
    monkeypatch.setattr(audio, "_music_slots", None, raising=False)
    audio.reset()
    audio.set_enabled(True, True)
    audio.set_volume(1.0, 1.0)
    yield
    audio.reset()


@pytest.fixture
def fake(monkeypatch):
    fb = FakeBackend()
    monkeypatch.setattr(audio, "_backend", fb)
    return fb


def idle(frames: int) -> None:
    for _ in range(frames):
        audio.handle_events([])


def test_headless_all_events_do_not_crash():
    for ev in KNOWN:
        audio.handle_events([ev])
    audio.handle_events(KNOWN)
    audio.handle_events([("gibt_es_nicht", {}), ("explosion", {}), ("pickup", {}), ("kaputt",), None])
    for name in ("title", "stage", "boss", "gameover", "unbekannt"):
        audio.play_music(name)
    audio.stop_music()


def test_every_known_event_with_backend(fake):
    for ev in KNOWN:
        audio.reset()
        audio.handle_events([ev])
    played = set(fake.played_sfx())
    for sfx in ("shoot", "overheat", "rocket", "bomb", "explosion_small", "explosion_big",
                "enemy_hit", "enemy_hit_boss", "boss_defeated", "player_hit", "player_dead",
                "shield_hit", "pickup", "pickup_heal", "stinger", "cooled", "weapon_upgrade",
                "weapon_switch", "weapon_max", "shoot_laser", "shoot_spread", "shoot_wave",
                "shoot_swarm", "boss_phase"):
        assert sfx in played
    assert all(c[1] == audio.SFX_CHANNEL for c in fake.calls if c[0] == "play")


def test_all_tracks_have_whole_bars_and_valid_ranges():
    for name, (_, _, tracks) in audio._MUSIC_DEFS.items():
        assert len(tracks) == 3, name
        for (notes, tone, vol, eff), _speed in tracks:
            toks = notes.split()
            assert len(toks) % 16 == 0, name
            assert len(eff) in (1, len(toks)), name
            for t in toks:
                assert t == "r" or (t[0] in "abcdefg" and t[-1] in "01234"), (name, t)
    for name in ("title", "stage", "boss", "boss_fast"):
        lens = {len(t[0].split()) * s for t, s in audio._MUSIC_DEFS[name][2]}
        assert len(lens) == 1, name  # alle Kanäle gleich lang, damit der Loop synchron bleibt


def test_shoot_only_every_second_event(fake):
    for _ in range(10):
        idle(5)
        audio.handle_events([("shoot", {})])
    assert fake.played_sfx().count("shoot") == 5


def test_shoot_sound_per_weapon(fake):
    for weapon in ("laser", "laser", "laser", "blaster"):
        idle(5)
        audio.handle_events([("shoot", {"weapon": weapon})])
    assert fake.played_sfx() == ["shoot_laser", "shoot_laser"]


def test_sfx_slots_fit_into_pyxel():
    assert audio._SND_SFX_BASE >= 3 * len(audio._MUSIC_DEFS)
    assert audio._SND_SFX_BASE + len(audio._SFX_DEFS) <= 64


def test_important_sound_interrupts_unimportant(fake):
    audio.handle_events([("rocket", {})])
    audio.handle_events([("player_hit", {})])
    assert fake.played_sfx() == ["rocket", "player_hit"]


def test_unimportant_sound_does_not_interrupt_important(fake):
    audio.handle_events([("bomb", {})])
    for _ in range(5):
        audio.handle_events([("enemy_hit", {}), ("explosion", {"size": 8})])
    assert fake.played_sfx() == ["bomb"]
    idle(audio._sfx_frames("bomb"))
    audio.handle_events([("enemy_hit", {})])
    assert fake.played_sfx() == ["bomb", "enemy_hit"]


def test_same_priority_needs_minimum_duration(fake):
    audio.handle_events([("explosion", {"size": 8})])
    audio.handle_events([("shield_hit", {})])
    assert fake.played_sfx() == ["explosion_small"]
    idle(audio.MIN_SAME_PRIO_FRAMES)
    audio.handle_events([("shield_hit", {})])
    assert fake.played_sfx() == ["explosion_small", "shield_hit"]


def test_highest_priority_event_of_frame_wins(fake):
    audio.handle_events([("shoot", {}), ("enemy_hit", {}), ("player_dead", {}), ("bomb", {})])
    assert fake.played_sfx() == ["player_dead"]


def test_play_music_dedup(fake):
    audio.play_music("stage")
    audio.play_music("stage")
    assert fake.played_music() == [audio._MUSIC_DEFS["stage"][0]]
    assert audio.current_music() == "stage"
    audio.play_music("boss")
    audio.play_music("stage")
    assert len(fake.played_music()) == 3
    audio.stop_music()
    assert audio.current_music() is None
    audio.play_music("stage")
    assert len(fake.played_music()) == 4


def test_gameover_is_not_looping(fake):
    audio.play_music("gameover")
    assert ("playm", audio._MUSIC_DEFS["gameover"][0], False) in fake.calls
    audio.play_music("title")
    assert ("playm", audio._MUSIC_DEFS["title"][0], True) in fake.calls


def test_music_uses_only_channels_0_to_2(fake):
    audio.play_music("stage")
    audio.stop_music()
    assert {c[1] for c in fake.calls if c[0] == "stop"} <= set(audio.MUSIC_CHANNELS)


def test_jingle_then_background_resumes(fake):
    audio.play_music("stage")
    audio.handle_events([("stage_clear", {})])
    assert audio.current_music() == "stage_clear"
    idle(audio._music_frames("stage_clear") + 1)
    assert audio.current_music() == "stage"
    assert fake.played_music()[-1] == audio._MUSIC_DEFS["stage"][0]


def test_boss_music_waits_for_warning_siren(fake):
    audio.play_music("stage")
    audio.handle_events([("boss_warning", {})])
    audio.play_music("boss")
    assert audio.current_music() == "boss_warning"
    assert audio.wanted_music() == "boss"
    idle(audio._music_frames("boss_warning") + 1)
    assert audio.current_music() == "boss"


def test_boss_phase_speeds_up_boss_music(fake):
    audio.play_music("boss")
    audio.handle_events([("boss_phase", {"phase": 2})])
    assert "boss_phase" in fake.played_sfx()
    assert audio.current_music() == "boss_fast"
    n = len(fake.played_music())
    audio.handle_events([("boss_phase", {"phase": 3})])  # kein erneuter Neustart
    assert len(fake.played_music()) == n
    audio.play_music("boss")  # neuer Boss: wieder normales Tempo
    assert audio.current_music() == "boss"


def test_boss_phase_outside_boss_music_keeps_music(fake):
    audio.play_music("stage")
    audio.handle_events([("boss_phase", {"phase": 2})])
    assert audio.current_music() == "stage"


def test_gameover_interrupts_jingle(fake):
    audio.play_music("stage")
    audio.handle_events([("boss_warning", {})])
    audio.play_music("gameover")
    assert audio.current_music() == "gameover"
    idle(audio._music_frames("boss_warning") + 5)
    assert fake.played_music()[-1] == audio._MUSIC_DEFS["gameover"][0]


def test_set_enabled_music_off_stops_and_on_resumes(fake):
    audio.play_music("stage")
    audio.set_enabled(False, True)
    assert audio.current_music() is None
    assert all(("stop", ch) in fake.calls for ch in audio.MUSIC_CHANNELS)
    audio.play_music("boss")  # nur vormerken
    assert audio.current_music() is None
    audio.handle_events([("stage_clear", {})])  # Jingles bleiben stumm
    assert audio.current_music() is None
    n = len(fake.played_music())
    audio.set_enabled(True, True)
    assert audio.current_music() == "boss"
    assert len(fake.played_music()) == n + 1
    audio.set_enabled(True, True)  # erneut an: kein Neustart
    assert len(fake.played_music()) == n + 1


def test_set_enabled_sfx_off(fake):
    audio.set_enabled(True, False)
    assert ("stop", audio.SFX_CHANNEL) in fake.calls
    audio.handle_events([("bomb", {}), ("player_hit", {})])
    assert fake.played_sfx() == []
    assert audio.is_enabled() == (True, False)
    audio.set_enabled(True, True)
    audio.handle_events([("bomb", {})])
    assert fake.played_sfx() == ["bomb"]


def test_set_enabled_headless():
    audio.play_music("title")
    audio.set_enabled(False, False)
    audio.set_enabled(True, True)
    assert audio.current_music() == "title"


def test_set_volume_clamps_and_applies(fake):
    audio.set_volume(music=2.0, sfx=-1.0)
    assert audio.get_volume() == (1.0, 0.0)
    gains = {c[1]: c[2] for c in fake.calls if c[0] == "gain"}
    assert gains[audio.SFX_CHANNEL] == 0.0
    assert gains[0] == pytest.approx(audio._base_gain)
    audio.set_volume(sfx=0.5)
    assert audio.get_volume() == (1.0, 0.5)


def test_mute_env_keeps_backend_off(monkeypatch):
    import sys
    import types

    from orbitstrike import audio

    fake = types.SimpleNamespace(
        sounds=[types.SimpleNamespace(set=lambda *a: None) for _ in range(64)],
        musics=[types.SimpleNamespace(set=lambda *a: None) for _ in range(8)],
        channels=[types.SimpleNamespace(gain=0.125) for _ in range(4)],
    )
    monkeypatch.setitem(sys.modules, "pyxel", fake)
    monkeypatch.setenv("ORBITSTRIKE_MUTE", "1")
    audio.setup()
    assert audio._backend is None
    audio.reset()


# ---------------------------------------------------------------- Roguelike-Klänge (Task 12)

RUN_EVENTS = {
    "crit": ("crit", {"x": 1, "y": 2, "amount": 3}),
    "chain": ("chain", {"points": [(1, 2), (3, 4)]}),
    "synergy": ("synergy", {"tag": "heat"}),
    "elite_spawn": ("elite_spawn", {"name": "fighter", "affixes": ("swift",), "x": 1, "y": 2}),
    "encounter_clear": ("encounter_clear", {"sector": 1, "kind": "combat"}),
    "module_trigger": ("module_trigger", {"id": "wingman"}),
    "scrap": ("pickup", {"kind": "scrap"}),
}
SCENE_SFX = ("draft_open", "buy", "scrap")
NEW_SFX = ("crit", "chain", "synergy", "elite_spawn", "encounter_clear", "module_trigger",
           "draft_open", "buy", "scrap")
FREQUENT_SFX = ("crit", "chain", "module_trigger", "scrap")


@pytest.mark.parametrize("sfx", sorted(RUN_EVENTS))
def test_run_events_play_their_sound(fake, sfx):
    audio.handle_events([RUN_EVENTS[sfx]])
    assert fake.played_sfx() == [sfx]
    assert all(c[1] == audio.SFX_CHANNEL for c in fake.calls if c[0] == "play")


@pytest.mark.parametrize("name", SCENE_SFX)
def test_scene_sounds_via_play_sfx(fake, name):
    assert audio.play_sfx(name) is True
    assert fake.played_sfx() == [name]


def test_new_sounds_are_well_formed():
    for name in NEW_SFX:
        prio, notes, tone, vol, eff, speed = audio._SFX_DEFS[name]
        toks = notes.split()
        assert toks, name
        for t in toks:
            assert t == "r" or (t[0] in "abcdefg" and t[-1] in "01234"), (name, t)
        for field in (tone, vol, eff):
            assert len(field) in (1, len(toks)), name
        assert set(tone) <= set("tspn") and set(eff) <= set("nsvf"), name
        assert all(v in "01234567" for v in vol), name
        assert max(int(v) for v in vol) <= 6, name   # nie lauter als die lautesten Bestandseffekte
        assert 1 <= audio._sfx_frames(name) <= 30, name   # höchstens eine Sekunde
        assert 0 <= prio <= 5, name


def test_frequent_sounds_are_short_quiet_and_unimportant():
    for name in FREQUENT_SFX:
        prio, _, _, vol, _, _ = audio._SFX_DEFS[name]
        assert audio._sfx_frames(name) <= 6, name
        assert max(int(v) for v in vol) <= 5, name
        assert prio <= audio._SFX_DEFS["player_hit"][0] - 2, name


def test_crit_beats_plain_hit_in_same_frame(fake):
    audio.handle_events([("enemy_hit", {"boss": False}), RUN_EVENTS["crit"]])
    assert fake.played_sfx() == ["crit"]


def test_frequent_sounds_do_not_interrupt_player_hit(fake):
    audio.handle_events([("player_hit", {"hp": 3})])
    audio.handle_events([RUN_EVENTS["crit"], RUN_EVENTS["chain"], RUN_EVENTS["module_trigger"]])
    assert fake.played_sfx() == ["player_hit"]


def test_arcade_events_keep_their_sounds(fake):
    # Bestandsereignisse klingen wie bisher, Streifschuss bleibt stumm (Arcade unverändert)
    audio.handle_events([("pickup", {"kind": "weapon"})])
    idle(20)
    audio.handle_events([("graze", {"x": 1, "y": 2})])
    idle(20)
    audio.handle_events([("ward_block", {"x": 1, "y": 2}), ("player_saved", {})])
    assert fake.played_sfx() == ["pickup"]


def test_unknown_names_still_ignored(fake):
    assert audio.play_sfx("gibt_es_nicht") is False
    audio.handle_events([("gibt_es_nicht", {}), ("draft_open", {}), ("buy", {})])
    # draft_open und buy sind keine World-Ereignisse, nur Szenen rufen play_sfx
    assert fake.played_sfx() == []


@pytest.mark.parametrize("name", ("map", "shop"))
def test_run_music_loops_in_sync(fake, name):
    assert name in audio.BACKGROUND_MUSIC
    idx, loop, tracks = audio._MUSIC_DEFS[name]
    assert loop is True
    lens = {len(t[0].split()) * s for t, s in tracks}
    assert len(lens) == 1
    for (notes, tone, vol, eff), _speed in tracks:
        assert all(v in "01234567" for v in vol)
    audio.play_music(name)
    assert ("playm", idx, True) in fake.calls
    assert audio.current_music() == name


def test_map_music_is_calmer_than_shop_and_stage():
    def tempo(name):
        return min(speed for _, speed in audio._MUSIC_DEFS[name][2])

    assert tempo("map") > tempo("shop") > tempo("stage")


def test_music_indices_unique_and_sound_slots_disjoint():
    idxs = [d[0] for d in audio._MUSIC_DEFS.values()]
    assert len(idxs) == len(set(idxs))
    assert max(idxs) * 3 + 2 < audio._SND_SFX_BASE


def test_setup_registers_extra_music_slots(monkeypatch):
    import sys
    import types

    registered = {"sounds": set(), "musics": 0}

    class FakeSound:
        def __init__(self, i):
            self.i = i

        def set(self, *a):
            registered["sounds"].add(self.i)

    class FakeMusic:
        def set(self, *seqs):
            registered["musics"] += 1

    musics = [FakeMusic() for _ in range(8)]
    fake_pyxel = types.SimpleNamespace(
        sounds=[FakeSound(i) for i in range(64)],
        musics=musics,
        channels=[types.SimpleNamespace(gain=0.125) for _ in range(4)],
        Music=FakeMusic,
    )
    monkeypatch.setitem(sys.modules, "pyxel", fake_pyxel)
    monkeypatch.setenv("ORBITSTRIKE_MUTE", "1")
    audio.setup()
    assert len(musics) == max(d[0] for d in audio._MUSIC_DEFS.values()) + 1
    assert registered["musics"] == len(audio._MUSIC_DEFS)
    assert max(registered["sounds"]) < 64
    audio.reset()


def test_music_beyond_pyxel_slots_is_skipped(monkeypatch, fake):
    """Pyxel mit fester Musikliste (kein append): shop bleibt stumm statt zu stürzen."""
    import sys
    import types

    class FakeMusic:
        def set(self, *seqs):
            pass

    fake_pyxel = types.SimpleNamespace(
        sounds=[types.SimpleNamespace(set=lambda *a: None) for _ in range(64)],
        musics=tuple(FakeMusic() for _ in range(8)),     # Tupel: lässt sich nicht verlängern
        channels=[types.SimpleNamespace(gain=0.125) for _ in range(4)],
        Music=FakeMusic,
    )
    monkeypatch.setitem(sys.modules, "pyxel", fake_pyxel)
    monkeypatch.setenv("ORBITSTRIKE_MUTE", "1")
    monkeypatch.setattr(audio, "_music_slots", None)
    audio.setup()
    monkeypatch.setattr(audio, "_backend", fake)
    assert audio._MUSIC_DEFS["shop"][0] >= 8
    audio.play_music("shop")
    assert fake.played_music() == []
    audio.play_music("map")
    assert fake.played_music() == [audio._MUSIC_DEFS["map"][0]]
    audio.reset()
