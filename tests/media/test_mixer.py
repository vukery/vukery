"""The media controller's mixer: tracks, priorities, the queue, loops and ducking, on a
hand-moved clock."""

from vukery.mc.mixer import Mixer
from vukery.testing import expect

TRACKS = {
    "music": {"volume": 0.5, "simultaneous_sounds": 1},
    "sfx": {"volume": 1.0, "simultaneous_sounds": 2},
    "voice": {"volume": 1.0, "simultaneous_sounds": 1},
}
LENGTHS = {"song": 10.0, "ping": 1.0, "boom": 2.0, "callout": 3.0}


class Clock:
    def __init__(self):
        self.time = 0.0

    def __call__(self):
        return self.time


def _mixer():
    clock = Clock()
    return Mixer(TRACKS, clock, LENGTHS.get), clock


_ids = iter(range(1, 10_000))


def _play(mixer, sound, track="sfx", **options):
    message = {
        "action": "play",
        "id": next(_ids),
        "sound": sound,
        "track": track,
        "volume": 1.0,
        **options,
    }
    mixer.handle(message)
    return message["id"]


def _now(mixer, clock, at):
    clock.time = at
    mixer.update()
    return sorted(p.sound for p in mixer.playing)


def _loud(mixer, clock, at):
    """What's playing and how loud, at a moment."""
    clock.time = at
    mixer.update()
    return {p.sound: round(mixer.volume(p), 3) for p in mixer.playing}


def describe_fades():
    def it_comes_up_to_its_volume():
        mixer, clock = _mixer()
        _play(mixer, "boom", fade_in=1.0)
        expect(_loud(mixer, clock, 0)).to_equal({"boom": 0.0})
        expect(_loud(mixer, clock, 0.25)).to_equal({"boom": 0.125})     # slow, fast, slow
        expect(_loud(mixer, clock, 0.5)).to_equal({"boom": 0.5})
        expect(_loud(mixer, clock, 1.0)).to_equal({"boom": 1.0})

    def it_goes_quiet_when_its_stopped():
        mixer, clock = _mixer()
        sound = _play(mixer, "song", loops=-1)
        clock.time = 20
        mixer.handle({"action": "stop", "id": sound, "fade_out": 2.0})
        expect(_loud(mixer, clock, 20)).to_equal({"song": 1.0})
        expect(_loud(mixer, clock, 21)).to_equal({"song": 0.5})
        expect(_loud(mixer, clock, 22)).to_equal({})

    def it_fades_out_from_however_loud_it_was():
        mixer, clock = _mixer()
        sound = _play(mixer, "song", fade_in=2.0)
        clock.time = 1
        mixer.handle({"action": "stop", "id": sound, "fade_out": 2.0})
        expect(_loud(mixer, clock, 1)).to_equal({"song": 0.5})
        expect(_loud(mixer, clock, 2)).to_equal({"song": 0.25})

    def it_still_ends_when_the_file_does():
        mixer, clock = _mixer()
        sound = _play(mixer, "ping")
        clock.time = 0.5
        mixer.handle({"action": "stop", "id": sound, "fade_out": 5.0})
        expect(_now(mixer, clock, 1.0)).to_equal([])

    def it_crossfades_two_songs_on_a_track_for_one():
        mixer, clock = _mixer()
        song = _play(mixer, "song", "music", loops=-1)
        mixer.handle({"action": "stop", "id": song, "fade_out": 2.0})
        _play(mixer, "boom", "music", loops=-1, fade_in=2.0)
        expect(_loud(mixer, clock, 1.0)).to_equal({"song": 0.25, "boom": 0.25})
        expect(_loud(mixer, clock, 2.0)).to_equal({"boom": 0.5})

    def it_turns_the_music_back_up_as_it_fades():
        mixer, clock = _mixer()
        _play(mixer, "song", "music", loops=-1)
        ducking = {"target": "music", "attenuation": 0.0, "attack": 0, "release": 1.0}
        callout = _play(mixer, "callout", "voice", ducking=ducking)
        mixer.handle({"action": "stop", "id": callout, "fade_out": 1.0})
        expect(_loud(mixer, clock, 0.5)).to_equal({"song": 0.25, "callout": 0.5})


def describe_reporting_back():
    def _told():
        mixer, clock = _mixer()
        told = []
        mixer.tell = lambda message: told.append((message["action"], message["id"]))
        return mixer, clock, told

    def it_says_when_a_sound_starts_and_ends():
        mixer, clock, told = _told()
        sound = _play(mixer, "ping", report=True)
        expect(told).to_equal([("played", sound)])
        _now(mixer, clock, 1.0)
        expect(told).to_equal([("played", sound), ("stopped", sound)])

    def it_says_how_long_until_it_ends_by_itself():          # for its about_to_finish
        mixer, _ = _mixer()
        told = []
        mixer.tell = told.append
        _play(mixer, "ping", report=True, loops=1)
        _play(mixer, "song", "music", report=True, loops=-1)
        expect([message.get("ends_in") for message in told]).to_equal([2.0, None])

    def it_says_so_once_its_faded_out():
        mixer, clock, told = _told()
        sound = _play(mixer, "song", report=True)
        mixer.handle({"action": "stop", "id": sound, "fade_out": 1.0})
        expect(told).to_equal([("played", sound)])
        _now(mixer, clock, 1.0)
        expect(told[1:]).to_equal([("stopped", sound)])

    def it_waits_for_its_turn():
        mixer, clock, told = _told()
        _play(mixer, "callout", "voice")
        sound = _play(mixer, "ping", "voice", report=True)
        expect(told).to_equal([])
        _now(mixer, clock, 3.0)
        expect(told).to_equal([("played", sound)])

    def it_says_one_that_never_played_is_over():
        mixer, clock, told = _told()
        _play(mixer, "callout", "voice")
        now_or_never = _play(mixer, "ping", "voice", report=True, max_queue_time=0)
        late = _play(mixer, "boom", "voice", report=True, max_queue_time=1)
        _now(mixer, clock, 1.5)
        expect(told).to_equal([("stopped", now_or_never), ("stopped", late)])

    def it_says_nothing_about_the_others():
        mixer, clock, told = _told()
        _play(mixer, "ping")
        _now(mixer, clock, 1.0)
        expect(told).to_equal([])


def describe_mixer():
    def it_plays_a_sound_until_it_ends():
        mixer, clock = _mixer()
        _play(mixer, "ping")
        expect(_now(mixer, clock, 0.5)).to_equal(["ping"])
        expect(_now(mixer, clock, 1.0)).to_equal([])

    def describe_loops():
        def it_plays_loops_plus_one_times():
            mixer, clock = _mixer()
            _play(mixer, "ping", loops=2)
            expect(_now(mixer, clock, 2.9)).to_equal(["ping"])
            expect(_now(mixer, clock, 3.0)).to_equal([])

        def it_loops_forever_until_stopped():
            mixer, clock = _mixer()
            sound = _play(mixer, "song", "music", loops=-1)
            expect(_now(mixer, clock, 1000)).to_equal(["song"])
            mixer.handle({"action": "stop", "id": sound})
            expect(_now(mixer, clock, 1000)).to_equal([])

        # mode_end_action: stop_looping
        def it_finishes_the_pass_its_on_when_told_to_stop_looping():
            mixer, clock = _mixer()
            sound = _play(mixer, "boom", loops=-1)
            clock.time = 4.5                       # on its third pass
            mixer.handle({"action": "stop_looping", "id": sound})
            expect(_now(mixer, clock, 5.9)).to_equal(["boom"])
            expect(_now(mixer, clock, 6.0)).to_equal([])

        def it_starts_partway_in_the_first_time():  # start_at
            mixer, clock = _mixer()
            _play(mixer, "song", "music", start_at=8)
            expect(_now(mixer, clock, 2.0)).to_equal([])

        def it_goes_back_to_where_the_loop_starts():   # loop_start_at
            mixer, clock = _mixer()
            _play(mixer, "song", "music", loops=1, loop_start_at=4)
            song = mixer.playing[0]
            clock.time = 9
            expect(mixer.position(song)).to_be_close_to(9)
            clock.time = 11
            expect(mixer.position(song)).to_be_close_to(5)
            expect(_now(mixer, clock, 15.9)).to_equal(["song"])   # 10 seconds, then 6
            expect(_now(mixer, clock, 16.0)).to_equal([])

        def it_finishes_a_shorter_loop_when_told_to_stop_looping():
            mixer, clock = _mixer()
            sound = _play(mixer, "song", "music", loops=-1, loop_start_at=4)
            clock.time = 17                        # on its third pass, which began at 16
            mixer.handle({"action": "stop_looping", "id": sound})
            expect(_now(mixer, clock, 21.9)).to_equal(["song"])
            expect(_now(mixer, clock, 22.0)).to_equal([])

        def it_loops_the_whole_sound_if_the_loop_would_start_past_its_end():
            mixer, clock = _mixer()
            _play(mixer, "ping", loops=1, loop_start_at=4)
            expect(_now(mixer, clock, 1.9)).to_equal(["ping"])
            expect(_now(mixer, clock, 2.0)).to_equal([])

    def describe_tracks():
        def it_plays_as_many_at_once_as_the_track_allows_and_queues_the_rest():
            mixer, clock = _mixer()
            for sound in ("boom", "callout", "ping"):
                _play(mixer, sound)
            expect(len(mixer.playing)).to_equal(2)
            expect(len(mixer.queued)).to_equal(1)
            # the queued one, once there's room
            expect(_now(mixer, clock, 2.0)).to_equal(["callout", "ping"])

        # pop bumpers: each ping on time, the oldest one cut off
        def it_never_waits_behind_itself():
            mixer, clock = _mixer()
            first = _play(mixer, "ping")
            _play(mixer, "ping")
            clock.time = 0.2
            _play(mixer, "ping")
            expect([p.id for p in mixer.playing]).not_to_contain(first)
            expect(len(mixer.playing)).to_equal(2)
            expect(mixer.queued).to_equal([])

        def it_counts_a_pools_sounds_as_itself():
            mixer, _ = _mixer()
            first = _play(mixer, "ping", name="pings")
            _play(mixer, "boom", name="pings")
            _play(mixer, "callout", name="pings")
            expect([p.id for p in mixer.playing]).not_to_contain(first)
            expect(sorted(p.sound for p in mixer.playing)).to_equal(["boom", "callout"])

        def it_still_queues_behind_other_sounds():
            mixer, _ = _mixer()
            _play(mixer, "boom")
            _play(mixer, "callout")
            _play(mixer, "ping")
            expect([q.sound for q in mixer.queued]).to_equal(["ping"])

        def it_lets_a_higher_priority_sound_stop_the_lowest():
            mixer, clock = _mixer()
            _play(mixer, "song", "music", priority=100, loops=-1)
            # MPF: multiball music over base music
            _play(mixer, "boom", "music", priority=200)
            expect(_now(mixer, clock, 0.1)).to_equal(["boom"])

        def it_drops_a_sound_that_waits_longer_than_its_max_queue_time():
            mixer, clock = _mixer()
            _play(mixer, "callout", "voice")
            _play(mixer, "ping", "voice", max_queue_time=0.5)
            expect(_now(mixer, clock, 3.0)).to_equal([])

        def it_drops_a_sound_that_may_not_wait_at_all():
            mixer, _ = _mixer()
            _play(mixer, "callout", "voice")
            _play(mixer, "ping", "voice", max_queue_time=0)
            expect(mixer.queued).to_equal([])

        def it_takes_the_highest_priority_from_the_queue_first():
            mixer, clock = _mixer()
            _play(mixer, "callout", "voice", priority=10)   # higher than both: neither stops it
            _play(mixer, "ping", "voice")
            _play(mixer, "boom", "voice", priority=5)
            expect(_now(mixer, clock, 3.0)).to_equal(["boom"])

        def it_forgets_a_stopped_sound_still_in_the_queue():
            mixer, clock = _mixer()
            _play(mixer, "callout", "voice")
            waiting = _play(mixer, "ping", "voice")
            mixer.handle({"action": "stop", "id": waiting})
            expect(_now(mixer, clock, 3.0)).to_equal([])

    def describe_volume():
        def it_multiplies_the_sounds_by_the_tracks():
            mixer, _ = _mixer()
            _play(mixer, "song", "music", volume=0.8)
            expect(mixer.volume(mixer.playing[0])).to_be_close_to(0.4)

        def it_multiplies_them_by_the_machines():
            clock, volume = Clock(), [0.5]
            mixer = Mixer(TRACKS, clock, LENGTHS.get, lambda: volume[0])
            _play(mixer, "song", "music", volume=0.8)
            expect(mixer.volume(mixer.playing[0])).to_be_close_to(0.2)
            volume[0] = 0.0                                     # the operator turned it down
            expect(mixer.volume(mixer.playing[0])).to_equal(0.0)

        def it_ducks_the_target_track_while_a_sound_plays():
            mixer, clock = _mixer()
            _play(mixer, "song", "music", loops=-1)
            _play(
                mixer,
                "callout",
                "voice",
                ducking={
                    "target": "music",
                    "attack": 1,
                    "attenuation": 0.5,
                    "release_point": 1,
                    "release": 2,
                },
            )
            song = next(p for p in mixer.playing if p.sound == "song")
            expect(mixer.volume(song)).to_be_close_to(0.5)          # not yet
            clock.time = 0.5
            expect(mixer.volume(song)).to_be_close_to(0.375)        # halfway down
            clock.time = 1.5
            expect(mixer.volume(song)).to_be_close_to(0.25)         # down: half of the track's 0.5
            # release_point: 1 s before the callout ends
            clock.time = 2.0
            expect(mixer.volume(song)).to_be_close_to(0.25)
            clock.time = 3.0
            expect(mixer.volume(song)).to_be_close_to(0.375)        # halfway back up
            _now(mixer, clock, 4.0)
            expect(mixer.volume(song)).to_be_close_to(0.5)

        def it_ducks_several_tracks():
            mixer, clock = _mixer()
            _play(mixer, "song", "music", loops=-1)
            _play(mixer, "boom", "sfx", loops=-1)
            ducking = {"target": ["music", "sfx"], "attenuation": 0.5, "attack": 0}
            _play(mixer, "callout", "voice", ducking=ducking)
            expect(_loud(mixer, clock, 0.5)).to_equal({"song": 0.25, "boom": 0.5, "callout": 1.0})

        def it_turns_the_target_back_up_when_the_ducking_sound_is_stopped():
            mixer, clock = _mixer()
            _play(mixer, "song", "music", loops=-1)
            callout = _play(
                mixer,
                "callout",
                "voice",
                ducking={"target": "music", "attack": 0, "attenuation": 0.5, "release": 1},
            )
            mixer.handle({"action": "stop", "id": callout})
            clock.time = 0.5
            song = next(p for p in mixer.playing if p.sound == "song")
            expect(mixer.volume(song)).to_be_close_to(0.375)

    def describe_joining_late():  # a media controller that connected after the sound started
        def it_starts_a_sound_partway():
            mixer, clock = _mixer()
            _play(mixer, "song", "music", elapsed=4, start_at=1)
            expect(mixer.position(mixer.playing[0])).to_equal(5.0)
            expect(_now(mixer, clock, 4.9)).to_equal(["song"])
            # 9 s from 1 s in, and it started 4 s before we joined
            expect(_now(mixer, clock, 5.0)).to_equal([])

        def it_finds_its_place_in_a_loop():
            mixer, _ = _mixer()
            _play(mixer, "boom", loops=-1, elapsed=5.5)
            expect(mixer.position(mixer.playing[0])).to_be_close_to(1.5)

        def it_skips_a_sound_thats_already_over():
            mixer, clock = _mixer()
            _play(mixer, "ping", elapsed=3)
            expect(_now(mixer, clock, 0)).to_equal([])

    def it_waits_for_a_stop_when_it_doesnt_know_a_sounds_length():
        clock = Clock()
        mixer = Mixer(TRACKS, clock)
        sound = _play(mixer, "mystery")
        expect(_now(mixer, clock, 100)).to_equal(["mystery"])
        # without a length, it can't tell where a pass ends
        mixer.handle({"action": "stop_looping", "id": sound})
        mixer.handle({"action": "stop", "id": sound})
        expect(_now(mixer, clock, 100)).to_equal([])

    def it_changes_a_sounds_volume_as_it_plays():
        mixer, clock = _mixer()
        song = _play(mixer, "song", "music", loops=-1, volume=0.5)
        waiting = _play(mixer, "callout", "music", volume=0.5)
        for sound in (song, waiting):
            mixer.handle({"action": "set_volume", "id": sound, "volume": 0.8})
        expect(_now(mixer, clock, 12)).to_equal(["song"])            # and it keeps looping
        expect(mixer.volume(mixer.playing[0])).to_equal(0.8 * 0.5)   # times its track's
        expect(mixer.queued[0].volume).to_equal(0.8)

    def it_ignores_messages_it_doesnt_know():
        mixer, _ = _mixer()
        mixer.handle({"action": "pause", "id": 1})
        expect(mixer.playing).to_equal([])


def describe_simultaneous_limit():   # MPF's: how many of one sound play at once
    def _limit(mixer, method=None):
        options = {"simultaneous_limit": 1} | ({"stealing_method": method} if method else {})
        first = _play(mixer, "ping", **options)
        second = _play(mixer, "ping", **options)
        return first, second

    def it_stops_the_oldest_by_default():
        mixer, _ = _mixer()
        _, second = _limit(mixer)
        expect([p.id for p in mixer.playing]).to_equal([second])

    def it_can_stop_the_newest_instead():
        mixer, _ = _mixer()
        first = _play(mixer, "ping", simultaneous_limit=2, stealing_method="newest")
        _play(mixer, "ping", simultaneous_limit=2, stealing_method="newest")
        third = _play(mixer, "ping", simultaneous_limit=2, stealing_method="newest")
        expect(sorted(p.id for p in mixer.playing)).to_equal([first, third])

    def it_can_skip_the_new_one():
        mixer, _ = _mixer()
        first, _ = _limit(mixer, "skip")
        expect([p.id for p in mixer.playing]).to_equal([first])
        expect(mixer.queued).to_equal([])
