"""Sounds: assets/sounds/ files, MPF's sounds:, sound_pools: and sound_system:, played by modes."""

from dataclasses import replace
from itertools import pairwise
from types import SimpleNamespace

import pytest

from tests.helpers import basic_machine
from vukery.core.errors import ConfigError
from vukery.media.sounds import Sounds
from vukery.testing import GameRig, expect

FILES = {f"assets/sounds/{name}": "not really audio: the engine only needs the file"
         for name in ("ping_1.ogg", "ping_2.ogg", "music.ogg", "callout.wav", "boom.ogg")}


def _sound_config(config):
    config["sound_system"] = {"tracks": {"music": {"volume": 0.4, "simultaneous_sounds": 1},
                                         "sfx": {"volume": 0.6, "simultaneous_sounds": 6},
                                         "voice": {"volume": 0.8, "simultaneous_sounds": 1}}}
    config["sounds"] = {
        "base_bgm": {
            "file": "music.ogg",
            "track": "music",
            "volume": 0.7,
            "loops": -1,
            "priority": 100,
            "mode_end_action": "stop",
        },
        "callout": {
            "track": "voice",
            "volume": 0.9,
            "max_queue_time": "500ms",
            "ducking": {
                "target": "music",
                "attenuation": "-6db",
                "release_point": "1s",
                "release": 6,
            },
        },
    }
    config["sounds"] |= {
        "engine": {
            "file": "boom.ogg",
            "fade_in": "200ms",
            "fade_out": 2,
            "mode_end_action": "stop",
        },
        "jackpot": {
            "file": "boom.ogg",
            "events_when_played": "jackpot_heard",
            "events_when_stopped": "jackpot_over",
        },
        "theme": {
            "file": "boom.ogg",
            "markers": [                                    # MPF's markers
                {"time": 2, "events": "theme_drop"},
                {"time": "4.5s", "events": "theme_bridge, theme_lights"},
            ],
            "events_when_about_to_finish": "theme_ending",        # MPF's names
            "about_to_finish_time": 3,
        },
    }
    config["sound_pools"] = {
        "pings": {"type": "random", "sounds": ["ping_1|3", "ping_2"]},
        "in_turn": {"type": "sequence", "sounds": "ping_1, ping_2"},
        "not_again": {"type": "random_force_next", "sounds": "ping_1, ping_2, boom"},
        "all_of_them": {"type": "random_force_all", "sounds": "ping_1, ping_2, boom"},
        "ping": {"type": "random_force_all"},
    }


@pytest.fixture
def game(tmp_path):
    rig = GameRig(basic_machine(tmp_path, edit=_sound_config, files=FILES))
    rig.messages = []
    rig.machine.media.attach(rig.messages.append)
    rig.start_game()
    yield rig
    rig.stop()


def _config(tmp_path, sounds, environment):
    sections = {
        "sound_system": {"tracks": {"music": {}, "sfx": {}}},
        "sounds": sounds,
        "sound_pools": {},
    }
    return SimpleNamespace(
        game_dir=tmp_path,
        environment=environment,
        section=lambda name: sections.get(name, {}),
    )


def _base(game):
    return game.mode("base")


def _sent(game, action):
    return [m for m in game.messages if m.get("type") == "sound" and m["action"] == action]


def describe_sounds():
    def it_makes_every_file_in_assets_sounds_a_sound(game):
        expect(sorted(game.machine.sounds.sounds)).to_equal(
            [
                "base_bgm",
                "boom",
                "callout",
                "engine",
                "jackpot",
                "music",
                "ping_1",
                "ping_2",
                "theme",
            ]
        )

    def it_tells_media_controllers_the_tracks_and_files(game):
        welcome = game.messages[0]
        expect(welcome["tracks"]["sfx"]).to_equal(
            {"name": "sfx", "volume": 0.6, "simultaneous_sounds": 6, "is_preloaded": True}
        )
        expect(welcome["sounds"]["base_bgm"]["file"]).to_contain("music.ogg")

    def it_tells_a_media_controller_that_connects_late_whats_playing(game):
        _base(game).play_sound("base_bgm")
        game.advance(3)
        playing = game.machine.media.welcome()["playing"]
        expect([(p["sound"], round(p["elapsed"], 3)) for p in playing]).to_equal(
            [("base_bgm", 3.0)]
        )

    def it_forgets_what_a_mode_played_when_it_stops(game):
        _base(game).play_sound("base_bgm")
        game.drain()
        expect([p["sound"] for p in game.machine.media.welcome()["playing"]]).not_to_contain(
            "base_bgm"
        )

    def it_plays_a_sound_with_its_settings(game):
        _base(game).play_sound("base_bgm", start_at=50)
        played = game.display.played[-1]
        expect(
            {k: played[k] for k in ("sound", "track", "volume", "loops", "priority", "start_at")}
        ).to_equal(
            {
                "sound": "base_bgm",
                "track": "music",
                "volume": 0.7,
                "loops": -1,
                "priority": 100,
                "start_at": 50,
            }
        )
        expect(game).to_have_played("base_bgm", times=1)

    def it_takes_mpfs_sound_player_options(game):
        _base(game).play_sound("boom", volume=0.2, loops=2, priority=5, max_queue_time=0)
        played = game.display.played[-1]
        expect(
            (played["volume"], played["loops"], played["priority"], played["max_queue_time"])
        ).to_equal((0.1, 2, 5, 0))     # its own 0.5, times 0.2

    def it_ducks_several_tracks_as_mpf_lists_them(tmp_path):
        def two(config):
            _sound_config(config)
            config["sounds"]["callout"]["ducking"]["target"] = "music, sfx"

        rig = GameRig(basic_machine(tmp_path, edit=two, files=FILES))
        try:
            expect(rig.machine.sounds.sounds["callout"].ducking.target).to_equal(("music", "sfx"))
        finally:
            rig.stop()

    def it_refuses_ducking_a_track_it_doesnt_have(tmp_path):
        def wrong(config):
            _sound_config(config)
            config["sounds"]["callout"]["ducking"]["target"] = "music, levelup"

        with pytest.raises(ConfigError, match="target must be tracks"):
            GameRig(basic_machine(tmp_path, edit=wrong, files=FILES))

    def it_reads_decibels_and_ducking(game):
        played = game.machine.sounds.sounds["callout"]
        expect(played.max_queue_time).to_equal(0.5)
        expect(played.ducking.attenuation).to_be_close_to(0.501, within=0.001)   # -6 dB
        expect((played.ducking.release_point, played.ducking.release)).to_equal((1.0, 6.0))

    def it_sends_mpfs_simultaneous_limit_only_when_a_sound_has_one(game):
        _base(game).play_sound("boom")
        expect(game.display.played[-1]).not_to_contain("simultaneous_limit")
        game.machine.sounds.sounds["boom"] = replace(
            game.machine.sounds.sounds["boom"],
            simultaneous_limit=2,
            stealing_method="skip",
        )
        _base(game).play_sound("boom")
        played = game.display.played[-1]
        expect((played["simultaneous_limit"], played["stealing_method"])).to_equal((2, "skip"))

    def it_tells_the_mixer_what_was_played(game):   # a pool's sounds count as one for stealing
        _base(game).play_sound("pings")
        expect(game.display.played[-1]["name"]).to_equal("pings")

    def it_waits_for_a_delay(game):
        _base(game).play_sound("callout", delay=0.5)
        expect(game).not_to_have_played("callout")
        game.advance(0.5)
        expect(game).to_have_played("callout")

    def describe_pools():
        def it_plays_one_of_a_pools_sounds(game):
            game.machine.media.random.seed(2)   # the same picks every run
            for _ in range(20):
                _base(game).play_sound("pings")
            expect(game).to_have_played("pings", times=20)
            expect(set(game.sounds())).to_equal({"ping_1", "ping_2"})

        def it_weighs_a_random_pick(game):
            game.machine.media.random.seed(1)
            for _ in range(400):
                _base(game).play_sound("pings")
            expect(game.times_played("ping_1")).to_be_greater_than(250)   # 3 to 1: about 300

        def it_plays_a_sequence_in_turn(game):
            for _ in range(3):
                _base(game).play_sound("in_turn")
            expect(game.sounds()).to_equal(["ping_1", "ping_2", "ping_1"])

        def it_never_plays_the_same_one_twice_in_a_row(game):      # random_force_next
            for _ in range(30):
                _base(game).play_sound("not_again")
            picks = game.sounds()
            expect(any(a == b for a, b in pairwise(picks))).to_be_false()

        def it_plays_every_one_before_any_again(game):              # random_force_all
            for _ in range(12):
                _base(game).play_sound("all_of_them")
            picks = game.sounds()
            for start in range(0, 12, 3):
                expect(sorted(picks[start : start + 3])).to_equal(["boom", "ping_1", "ping_2"])

        def it_changes_how_numbered_files_are_picked(game):         # no need to list them
            for _ in range(4):
                _base(game).play_sound("ping")
            picks = game.sounds()
            expect(sorted(picks[:2])).to_equal(["ping_1", "ping_2"])
            expect(sorted(picks[2:])).to_equal(["ping_1", "ping_2"])

    def describe_a_list_of_sounds():                  # MPF's pools with conditions
        def it_plays_one_of_them(game):
            played = set()
            for _ in range(20):
                _base(game).play_sound(["ping_1", "boom"])
                played.add(game.sounds()[-1])
            expect(sorted(played)).to_equal(["boom", "ping_1"])

        def it_leaves_the_rules_picks_alone(game):       # game.random(...) is for the game's rules
            game.random("extra_ball")
            _base(game).play_sound(["ping_1", "boom"])
            expect(game.machine.random.choice(["points", "extra_ball"])).to_equal("extra_ball")

        def it_weighs_them_as_a_pool_does(game):
            choices = []
            game.machine.media.random.choice = lambda seq: choices.append(list(seq)) or seq[0]
            _base(game).play_sound(["ping_1|3", "boom"])
            expect(choices).to_equal([["ping_1", "ping_1", "ping_1", "boom"]])

        def it_explains_a_mistake(game):
            with pytest.raises(ConfigError, match="a weight is a whole number"):
                _base(game).play_sound(["ping_1|lots"])
            with pytest.raises(ConfigError, match="an empty list"):
                _base(game).play_sound([])

    def describe_stopping_a_track():
        def it_stops_every_sound_on_it_whichever_mode_played_it(game):
            game.mode("attract")
            _base(game).play_sound("callout")
            _base(game).play_sound("boom")
            _base(game).play_sound("callout", delay=1)
            _base(game).stop_sound(track="voice", fade_out=0.5)
            game.advance(1.5)
            stopped = [m["id"] for m in _sent(game, "stop")]
            played = {m["id"]: m["sound"] for m in _sent(game, "play")}
            expect([played[each] for each in stopped]).to_equal(["callout"])
            expect(list(played.values())).to_equal(["callout", "boom"])  # the delayed one never

        def it_stops_every_sound_on_every_track(game):  # MPF: __all__, stop_all_sounds
            _base(game).play_sound("callout")
            _base(game).play_sound("boom")
            _base(game).stop_sound(track="__all__")
            stopped = [m["id"] for m in _sent(game, "stop")]
            played = {m["id"]: m["sound"] for m in _sent(game, "play")}
            expect(sorted(played[each] for each in stopped)).to_equal(["boom", "callout"])

        def it_refuses_a_track_it_doesnt_have(game):
            with pytest.raises(ConfigError, match="no sound track named 'levelup'"):
                _base(game).stop_sound(track="levelup")

        def it_takes_a_sound_or_a_track(game):
            with pytest.raises(ConfigError, match="a sound, or track="):
                _base(game).stop_sound("boom", track="sfx")

    def describe_fades():
        def it_sends_a_sounds_own(game):
            _base(game).play_sound("engine")
            _base(game).stop_sound("engine")
            expect(_sent(game, "play")[-1]["fade_in"]).to_equal(0.2)
            expect(_sent(game, "stop")[-1]["fade_out"]).to_equal(2)

        def it_takes_others_as_its_played_and_stopped(game):
            _base(game).play_sound("engine", fade_in=0.75, fade_out=0.5)
            _base(game).stop_sound("engine")
            _base(game).play_sound("engine")
            _base(game).stop_sound("engine", fade_out=0)
            expect([m["fade_in"] for m in _sent(game, "play")[-2:]]).to_equal([0.75, 0.2])
            expect([m["fade_out"] for m in _sent(game, "stop")[-2:]]).to_equal([0.5, 0])

        def it_fades_out_as_its_mode_stops(game):
            _base(game).play_sound("engine")
            _base(game).stop()
            game.advance()
            expect(_sent(game, "stop")[-1]["fade_out"]).to_equal(2)

    def describe_events():
        def it_posts_them_as_a_sound_plays_and_ends(game):
            _base(game).play_sound("jackpot")
            game.advance()
            expect(game).to_have_posted("jackpot_heard", times=1)
            expect(game).not_to_have_posted("jackpot_over")
            game.finish_sound("jackpot")
            expect(game).to_have_posted("jackpot_over", times=1)

        def describe_markers():
            def it_posts_each_markers_events_as_the_sound_gets_there(game):
                _base(game).play_sound("theme")
                game.advance(2.1)
                expect(game).to_have_posted("theme_drop", times=1)
                expect(game).not_to_have_posted("theme_bridge")
                game.advance(2.5)
                expect(game).to_have_posted("theme_bridge", times=1)
                expect(game).to_have_posted("theme_lights", times=1)

            def it_posts_its_about_to_finish_events_before_it_ends(game):
                media = game.machine.media
                media._clients.remove(game._receive)              # a real mixer's report
                _base(game).play_sound("theme")
                sound = _sent(game, "play")[-1]["id"]
                played = {"type": "sound", "action": "played", "id": sound, "ends_in": 10}
                media.handle(played, False)
                game.advance(6.9)
                expect(game).not_to_have_posted("theme_ending")
                game.advance(0.2)
                expect(game).to_have_posted("theme_ending", times=1)

            def it_posts_none_once_its_over(game):
                _base(game).play_sound("theme")
                game.advance(1)
                _base(game).stop_sound("theme")
                game.advance(5)
                expect(game).not_to_have_posted("theme_drop")

            @pytest.mark.parametrize(
                ("markers", "problem"),
                [
                    ("drop", "markers is a list"),
                    ([{"time": 2}], "a time and its events"),
                    ([{"events": "drop"}], "a time and its events"),
                    ([{"time": 2, "events": "drop", "at": 1}], "at"),
                ],
            )
            def it_explains_a_mistake(tmp_path, markers, problem):
                from vukery.media.sounds import _markers

                with pytest.raises(ConfigError, match=problem):
                    _markers(markers, "sounds: theme")

        def it_takes_them_as_its_played(game):
            _base(game).play_sound("ping_1", events_when_stopped=("ping_over",))
            _base(game).stop_sound("ping_1")
            game.advance()
            expect(game).to_have_posted("ping_over", times=1)

        def it_posts_them_after_the_mode_is_gone(game):      # it finishes: stop_looping
            _base(game).play_sound("jackpot")
            _base(game).stop()
            game.advance()
            game.finish_sound("jackpot")
            expect(game).to_have_posted("jackpot_over", times=1)

        def it_posts_nothing_for_one_that_never_played(game):
            media = game.machine.media
            media._clients.remove(game._receive)             # heard by nobody yet
            _base(game).play_sound("jackpot")
            sound = _sent(game, "play")[-1]["id"]
            media.handle({"type": "sound", "action": "stopped", "id": sound}, False)
            media.handle({"type": "sound", "action": "played", "id": sound}, False)   # too late
            game.advance()
            expect(game).not_to_have_posted("jackpot_heard")
            expect(game).not_to_have_posted("jackpot_over")

        def it_posts_them_once_when_the_display_restarts(game):
            _base(game).play_sound("jackpot")
            sound = _sent(game, "play")[-1]["id"]
            game.machine.media.handle({"type": "sound", "action": "played", "id": sound}, False)
            game.advance()
            expect(game).to_have_posted("jackpot_heard", times=1)

        def it_explains_finishing_one_that_isnt_playing(game):
            with pytest.raises(AssertionError, match="isn't playing"):
                game.finish_sound("jackpot")

    def describe_changing_the_volume():
        def it_changes_what_the_mode_is_playing(game):
            _base(game).play_sound("base_bgm", loops=-1)
            _base(game).play_sound("boom")
            _base(game).set_sound_volume("base_bgm", 0.5)
            expect([m["volume"] for m in _sent(game, "set_volume")]).to_equal([0.35])   # of 0.7
            # for a media controller that connects late
            bgm = next(m for m in game.machine.media.playing() if m["sound"] == "base_bgm")
            expect(bgm["volume"]).to_equal(0.35)

        def it_stops_at_full(game):
            _base(game).play_sound("base_bgm", volume=2)
            _base(game).set_sound_volume("base_bgm", 3)
            expect(game.display.played[-1]["volume"]).to_equal(1.0)
            expect([m["volume"] for m in _sent(game, "set_volume")]).to_equal([1.0])

        def it_changes_nothing_that_isnt_playing(game):
            _base(game).set_sound_volume("base_bgm", 0.9)
            expect(_sent(game, "set_volume")).to_equal([])

    def describe_stopping():
        def it_still_stops_a_loop_after_hundreds_of_sounds(game):
            _base(game).play_sound("base_bgm", loops=-1)
            for _ in range(300):
                _base(game).play_sound("boom")
            _base(game).stop_sound("base_bgm")
            expect(len(_sent(game, "stop"))).to_equal(1)

        def it_stops_a_sound_or_a_pools_by_name(game):
            _base(game).play_sound("pings")
            _base(game).play_sound("base_bgm")
            _base(game).stop_sound("pings")
            expect(len(_sent(game, "stop"))).to_equal(1)

        def it_stops_or_finishes_a_modes_sounds_when_it_stops(game):  # mode_end_action
            _base(game).play_sound("base_bgm")      # mode_end_action: stop
            _base(game).play_sound("boom")          # the default: stop_looping
            game.drain()
            expect(len(_sent(game, "stop"))).to_equal(1)
            expect(len(_sent(game, "stop_looping"))).to_equal(1)

        def it_takes_one_plays_own_mode_end_action(game):  # MPF: sound_player's
            _base(game).play_sound("boom", mode_end_action="stop")
            game.drain()
            expect(len(_sent(game, "stop"))).to_equal(1)
            expect(len(_sent(game, "stop_looping"))).to_equal(0)

        def it_explains_a_mode_end_action_it_doesnt_know(game):
            with pytest.raises(ConfigError, match="mode_end_action is stop or stop_looping"):
                _base(game).play_sound("boom", mode_end_action="fade")

        def it_stops_a_sound_still_waiting_on_its_delay(game):
            _base(game).play_sound("callout", delay=2)
            _base(game).play_sound("boom", delay=2)
            _base(game).stop_sound("callout")
            game.advance(3)
            expect(game).not_to_have_played("callout")
            expect(game).to_have_played("boom")

        def it_stops_a_delayed_pool_by_its_name(game):
            _base(game).play_sound("pings", delay=1)
            _base(game).stop_sound("pings")
            game.advance(2)
            expect(game).not_to_have_played("pings")

        def it_forgets_a_delayed_sound_when_the_mode_stops(game):
            _base(game).play_sound("callout", delay=2)
            game.drain()
            game.advance(3)
            expect(game).not_to_have_played("callout")


def describe_sounds_by_where_they_are():
    def _rig(tmp_path, *names):
        files = {f"assets/sounds/{name}": "not really audio" for name in names}
        return GameRig(basic_machine(tmp_path, edit=_tracks_only, files=files))

    def _tracks_only(config):
        config["sound_system"] = {"tracks": {"music": {}, "sfx": {}, "voice": {}}}

    # an MPF game's tracks: sfx is where a sound with no track goes
    def it_takes_the_track_from_the_folder(tmp_path):
        game = _rig(tmp_path, "music/theme.ogg", "boom.ogg")
        sounds = game.machine.sounds.sounds
        expect(sounds["theme"].track).to_equal("music")
        expect(sounds["boom"].track).to_equal("sfx")
        game.stop()

    def it_plays_the_rest_on_the_first_track_without_effects_or_sfx(tmp_path):
        def tracks(config):
            config["sound_system"] = {"tracks": {"voice": {}, "music": {}}}

        files = {"assets/sounds/boom.ogg": "x"}
        game = GameRig(basic_machine(tmp_path, edit=tracks, files=files))
        expect(game.machine.sounds.sounds["boom"].track).to_equal("voice")
        game.stop()

    def it_ducks_for_a_whole_track(tmp_path):
        def ducking(config):
            duck = {"target": "music", "attenuation": 0.2}
            tracks = {"music": {}, "sfx": {}, "voice": {"ducking": duck}}
            config["sound_system"] = {"tracks": tracks}

        files = {"assets/sounds/voice/hi.ogg": "x", "assets/sounds/boom.ogg": "x"}
        game = GameRig(basic_machine(tmp_path, edit=ducking, files=files))
        sounds = game.machine.sounds.sounds
        expect(sounds["hi"].ducking.attenuation).to_equal(0.2)
        expect(sounds["boom"].ducking).to_be_none()
        game.stop()

    def it_makes_a_pool_of_numbered_files(tmp_path):
        game = _rig(tmp_path, "rev1.ogg", "rev2.ogg", "lap-1.ogg", "lap-2.ogg", "intro1.ogg")
        pools = game.machine.sounds.pools
        expect(pools["rev"].sounds).to_equal(("rev1", "rev2"))
        expect(pools["lap"].sounds).to_equal(("lap-1", "lap-2"))
        expect(list(pools)).not_to_contain("intro")          # one isn't a pool
        game.stop()

    def it_leaves_a_sound_with_the_pools_name_alone(tmp_path):
        game = _rig(tmp_path, "rev.ogg", "rev1.ogg", "rev2.ogg")
        expect(list(game.machine.sounds.pools)).not_to_contain("rev")
        game.stop()

    def it_refuses_a_folder_that_isnt_a_track(tmp_path):
        with pytest.raises(ConfigError, match="a folder there is a track's"):
            _rig(tmp_path, "loud/boom.ogg")

    def it_refuses_two_sounds_by_one_name(tmp_path):
        with pytest.raises(ConfigError, match="two sounds named boom"):
            _rig(tmp_path, "voice/boom.ogg", "sfx/boom.ogg")


def describe_sound_config():
    @pytest.mark.parametrize(
        ("edit", "message"),
        [
            (lambda c: c["sounds"].update(boom={"key": "x"}), "not supported yet: key"),
            (lambda c: c["sounds"].update(boom={"track": "drums"}), "no track named 'drums'"),
            (lambda c: c["sounds"].update(boom={"volume": 2}), "from 0.0 to 1.0"),
            (lambda c: c["sounds"].update(boom={"volume": "loud"}), "isn't a volume"),
            (
                lambda c: c["sounds"].update(boom={"mode_end_action": "fade"}),
                "stop or stop_looping",
            ),
            (
                lambda c: c["sounds"].update(boom={"simultaneous_limit": 0}),
                "simultaneous_limit must be 1 or more",
            ),
            (
                lambda c: c["sounds"].update(boom={"stealing_method": "random"}),
                "stealing_method is oldest, newest, skip",
            ),
            (
                lambda c: c["sounds"].update(boom={"ducking": {"target": "drums"}}),
                "target must be tracks",
            ),
            (lambda c: c["sound_pools"].update(bad={"sounds": ["nope"]}), "no sound named 'nope'"),
            (
                lambda c: c["sound_pools"].update(
                    bad={"type": "shuffle", "sounds": ["boom"]}
                ),
                "isn't supported",
            ),
            (lambda c: c["sound_pools"].update(bad={"sounds": []}), "list its sounds"),
            (
                lambda c: c["sound_system"]["tracks"]["sfx"].update(events_when_played="x"),
                "not supported yet",
            ),
            (
                lambda c: c["sound_system"]["tracks"]["sfx"].update(simultaneous_sounds=0),
                "1 or more",
            ),
        ],
    )
    def it_explains_a_mistake(tmp_path, edit, message):
        def change(config):
            _sound_config(config)
            edit(config)

        with pytest.raises(ConfigError, match=message):
            GameRig(basic_machine(tmp_path, edit=change, files=FILES))

    @pytest.mark.parametrize(
        ("entry", "message"),
        [
            ({"nope": {"track": "sfx"}}, "no file named nope"),
            ({"boom": {"file": "missing.ogg"}}, "no file 'missing.ogg'"),
        ],
    )
    def it_stands_in_for_a_file_that_isnt_there_outside_production(tmp_path, entry, message):
        loaded = Sounds.load(_config(tmp_path, entry, "development"))
        name = next(iter(entry))
        expect(loaded.sounds[name].track).to_equal("sfx")
        with pytest.raises(ConfigError, match=message):
            Sounds.load(_config(tmp_path, entry, "production"))

    def it_explains_a_sound_that_doesnt_exist(tmp_path):
        rig = GameRig(basic_machine(tmp_path, edit=_sound_config, files=FILES))
        try:
            rig.start_game()
            with pytest.raises(ConfigError, match="No sound or sound pool named 'nope'"):
                rig.mode("base").play_sound("nope")
        finally:
            rig.stop()

    def it_has_music_and_effects_when_no_tracks_are_configured(tmp_path):
        files = {"assets/sounds/boom.ogg": "x", "assets/sounds/music/theme.ogg": "x"}
        rig = GameRig(basic_machine(tmp_path, files=files))
        try:
            sounds = rig.machine.sounds
            expect(list(sounds.tracks)).to_equal(["music", "effects"])
            expect(sounds.sounds["boom"].track).to_equal("effects")
            expect(sounds.sounds["theme"].track).to_equal("music")
            expect(rig.machine.media).not_to_be_none()   # sounds alone bring the media server up
        finally:
            rig.stop()

    def it_has_nothing_to_play_without_sounds(tmp_path):
        rig = GameRig(basic_machine(tmp_path))
        try:
            rig.start_game()
            expect(rig.machine.will_play_sound()).to_be_false()
            with pytest.raises(ConfigError, match="No sound or sound pool named 'boom'"):
                rig.mode("base").play_sound("boom")
        finally:
            rig.stop()
