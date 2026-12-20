"""What keeps a game's code from drifting: endings that outlast their mode, and tags for the modes
that share something."""

import sys

import pytest

from tests.helpers import basic_machine
from vukery.core.errors import ConfigError
from vukery.testing import GameRig, expect

HUNT = """
from vukery import Mode, on
from vukery.media.scenes import Scene, Text, scene
from vukery.shows import show, step


@scene
def hunting():
    return Scene(Text("HUNTING"))


@scene
def killed():
    return Scene(Text("KILLED"))


@show
def flash():
    yield step(1, lights={{"l_frenzy": "red"}})


@show
def held():
    yield step(-1, lights={{"l_frenzy": "red"}})


class Hunt(Mode):
    start_on = "hunt"
    stop_on = "creature_killed"
    scenes = (hunting, killed)

    def mode_start(self):
        self.show_scene(hunting)

    @on.event("creature_killed")
    def kill(self):
        {kill}

    def mode_stop(self):
        {mode_stop}
"""


@pytest.fixture
def hunt(tmp_path):
    """The display example with a hunt in it, on, that does this as the creature's killed, or as
    the mode stops."""
    rigs = []

    def light(config):
        config["lights"] = {"l_frenzy": {"number": 0}}

    def start(kill="pass", mode_stop="pass"):
        files = {"modes/hunt/mode.py": HUNT.format(kill=kill, mode_stop=mode_stop)}
        folder = basic_machine(tmp_path, edit=light, example="display", files=files)
        rig = GameRig(folder)
        rigs.append(rig)
        rig.start_game()
        rig.post("hunt")
        return rig

    yield start
    for rig in rigs:
        rig.stop()


def describe_a_scene_that_outlasts_its_mode():
    def it_stays_for_its_seconds_after_the_mode_stops(hunt):
        game = hunt("self.show_scene(killed, seconds=3, does_outlast_mode=True)")
        expect(game.scene()).to_equal("hunting")

        game.post("creature_killed")
        expect(game.mode("hunt")).to_be_stopped()
        expect(game.scene()).to_equal("killed")

        game.advance(2.9)
        expect(game.scene()).to_equal("killed")
        game.advance(0.2)
        expect(game.scene()).not_to_equal("killed")

    def it_goes_with_the_mode_otherwise(hunt):
        game = hunt("self.show_scene(killed, seconds=3)")
        game.post("creature_killed")
        expect(game.scene()).not_to_equal("killed")

    def it_can_be_shown_from_mode_stop(hunt):
        game = hunt(mode_stop="self.show_scene(killed, seconds=3, does_outlast_mode=True)")
        game.post("creature_killed")
        expect(game.scene()).to_equal("killed")

    def it_can_be_taken_down_early(hunt):
        game = hunt("self.show_scene(killed, seconds=3, does_outlast_mode=True)")
        game.post("creature_killed")
        game.mode("hunt").remove_scene("killed")
        expect(game.scene()).not_to_equal("killed")

    def it_gives_way_to_the_same_scene_shown_the_ordinary_way(hunt):
        game = hunt("self.show_scene(killed, seconds=3, does_outlast_mode=True)")
        game.post("creature_killed")
        game.post("hunt")                                # the next hunt
        game.mode("hunt").show_scene("killed", priority=5)
        game.advance(5)
        expect(game.scene()).to_equal("killed")          # the old one's 3 seconds don't end it

    def it_has_to_say_for_how_long(hunt):
        game = hunt()
        with pytest.raises(ValueError, match="seconds="):
            game.mode("hunt").show_scene("killed", does_outlast_mode=True)


def describe_a_show_that_outlasts_its_mode():
    def it_plays_to_its_end(hunt):
        game = hunt("self.play_show(flash, loops=1, does_outlast_mode=True)")
        game.post("creature_killed")
        expect(game.mode("hunt")).to_be_stopped()

        game.advance(1.9)
        expect(game.lights("l_frenzy")).to_have_color("red")
        game.advance(0.2)
        expect(game.lights("l_frenzy")).to_be_off()

    def it_stops_with_the_mode_otherwise(hunt):
        game = hunt("self.play_show(flash, loops=1)")
        game.post("creature_killed")
        expect(game.lights("l_frenzy")).to_be_off()

    def it_needs_an_end(hunt):
        game = hunt()
        mode = game.mode("hunt")
        show = {name: getattr(_module(mode), name) for name in ("flash", "held")}

        with pytest.raises(ValueError, match="needs an end"):
            mode.play_show(show["flash"], does_outlast_mode=True)
        with pytest.raises(ValueError, match="no step that holds"):
            mode.play_show(show["held"], loops=0, does_outlast_mode=True)


def _module(mode):
    return sys.modules[type(mode).__module__]


TAGGED = """
from vukery import Mode, on


class {name}(Mode):
    start_on = "start_{event}"
    stop_on = "stop_{event}"
    tags = {tags}
"""


def _tagged(name, tags='("big_modes",)'):
    return TAGGED.format(name=name.capitalize(), event=name, tags=tags)


@pytest.fixture
def tagged(tmp_path):
    files = {
        "modes/war/mode.py": _tagged("war"),
        "modes/dam/mode.py": _tagged("dam", '"big_modes"'),
    }
    rig = GameRig(basic_machine(tmp_path, files=files))
    rig.start_game()
    yield rig
    rig.stop()


def describe_tags():
    def it_is_running_while_any_mode_with_the_tag_is(tagged):
        base = tagged.mode("base")
        expect(base.is_running("big_modes")).to_be_false()

        tagged.post("start_dam")
        expect(base.is_running("big_modes")).to_be_true()
        expect(base.is_running("war")).to_be_false()

        tagged.post("stop_dam")
        expect(base.is_running("big_modes")).to_be_false()

    def it_posts_the_tags_events_with_the_modes_own(tagged):
        tagged.post("start_war")
        expect(tagged.last_posted("mode_big_modes_started")).to_equal({"mode": "war"})
        tagged.post("stop_war")
        expect(tagged.last_posted("mode_big_modes_stopped")).to_equal({"mode": "war"})

    def it_says_when_nothing_has_the_name(tagged):
        with pytest.raises(ConfigError, match="none has it in its tags"):
            tagged.mode("base").is_running("bigmodes")

    def it_refuses_a_tag_thats_a_modes_name(tmp_path):
        files = {"modes/war/mode.py": _tagged("war", '"base"')}
        with pytest.raises(ConfigError, match="the tag 'base' is a mode's name"):
            GameRig(basic_machine(tmp_path, files=files))
