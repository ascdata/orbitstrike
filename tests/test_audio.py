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
