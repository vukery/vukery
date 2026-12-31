"""A mode's music: only the highest running mode's is heard."""

import shutil

import pytest

from tests.helpers import EXAMPLES, basic_machine
from vukery.testing import GameRig, expect

TRACKS = """
sound_system:
  tracks:
    music:
      simultaneous_sounds: 2
    ambience:
      simultaneous_sounds: 1
    sfx:
      simultaneous_sounds: 8
"""

RACE = """
from vukery import Mode, Music

MUSIC_START = {1: 0, 2: 50}


class Race(Mode):
    priority = 100
    start_on = "ball_started"

    music = Music(
        "race",
        after=2,
        start_at=lambda mode: MUSIC_START[mode.player.ball],
        resume_at=16,
    )

    def mode_start(self):
        self.play_sound("crowd", loops=-1)           # not music: nothing takes it over
"""

PARTY = """
from vukery import Mode, Music


class Party(Mode):
    priority = 300
    start_on = "party_on"
    stop_on = "party_over"

    music = Music("party", volume=0.3)       # times the sound's own
"""

HUSH = """
from vukery import Mode, Music


class Hush(Mode):
    priority = 400
    start_on = "hush_on"
    stop_on = "hush_over"

    music = Music()
"""

QUIET = """
from vukery import Mode, Music


class Quiet(Mode):
    priority = 50
    start_on = "quiet_on"

    music = Music("lullaby")
"""


@pytest.fixture
def game(tmp_path):
    files = {
        "config/media.yaml": TRACKS,
        "modes/race/mode.py": RACE,
        "modes/party/mode.py": PARTY,
        "modes/quiet/mode.py": QUIET,
        "modes/hush/mode.py": HUSH,
    }
    folder = basic_machine(tmp_path, files=files)
    sound = EXAMPLES / "display" / "assets" / "sounds" / "target_hit.wav"
    for name in ("music/race", "music/party", "music/lullaby", "ambience/crowd"):
        path = folder / "assets" / "sounds" / f"{name}.wav"
        path.parent.mkdir(parents=True, exist_ok=True)
        shutil.copy(sound, path)

    rig = GameRig(folder)
    rig.start_game()
    yield rig
    rig.stop()


def _playing(game, sound):
    return next(m for m in game.machine.media.playing() if m["sound"] == sound)


def describe_music():
    def it_plays_after_its_wait(game):
        expect(game).not_to_be_playing("race")

        game.advance(2.1)

        expect(game).to_be_playing("race")
        expect(_playing(game, "race")["loops"]).to_equal(-1)

    def it_plays_at_once_without_one(game):
        game.post("party_on")
        game.advance(0.1)
        expect(game).to_be_playing("party")

    def it_plays_at_its_own_volume(game):
        game.post("party_on")
        game.advance(0.1)
        expect(_playing(game, "party")["volume"]).to_equal(0.15)    # 0.3 of its own 0.5

    def it_explains_a_volume_too_loud():
        from vukery import Music

        with pytest.raises(ValueError, match="0.0 to 1.0"):
            Music("party", volume=2)

    def it_starts_where_the_mode_says(game):
        game.advance(2.1)
        expect(_playing(game, "race")["start_at"]).to_equal(0)

    def it_gives_way_to_a_higher_modes_music(game):
        game.advance(2.1)

        game.post("party_on")
        game.advance(0.1)

        expect(game).to_be_playing("party")
        expect(game).not_to_be_playing("race")

    def it_leaves_a_modes_other_sounds_alone(game):
        game.post("party_on")
        game.advance(0.1)
        expect(game).to_be_playing("crowd")

    def it_comes_back_when_the_higher_one_stops(game):
        game.advance(2.1)
        game.post("party_on")
        game.advance(0.1)

        game.post("party_over")
        game.advance(0.1)
        expect(game).not_to_be_playing("race")             # its wait, again
        game.advance(2.1)

        expect(game).to_be_playing("race")
        expect(game).not_to_be_playing("party")
        expect(_playing(game, "race")["start_at"]).to_equal(16)

    def it_waits_out_a_higher_mode_that_starts_during_its_wait(game):
        game.post("party_on")
        game.advance(3)
        expect(game).not_to_be_playing("race")

    def it_doesnt_give_way_to_a_lower_modes_music(game):
        game.advance(2.1)

        game.post("quiet_on")
        game.advance(0.1)

        expect(game).to_be_playing("race")
        expect(game).not_to_be_playing("lullaby")

    def it_stops_with_its_mode(game):
        game.advance(2.1)
        game.mode("race").stop()
        game.advance(0.1)
        expect(game).not_to_be_playing("race")

    def it_tells_the_mode_whether_its_heard(game):
        race = game.machine.modes["race"]
        expect(race.music.is_heard).to_be_true()
        game.post("party_on")
        game.advance(0.1)
        expect(race.music.is_heard).to_be_false()

    def it_is_quiet_with_no_sound(game):
        game.advance(2.1)

        game.post("hush_on")
        game.advance(0.1)
        expect(game).not_to_be_playing("race")
        expect(game).to_be_playing("crowd")

        game.post("hush_over")
        game.advance(2.2)
        expect(game).to_be_playing("race")
