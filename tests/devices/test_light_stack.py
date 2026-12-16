"""The light stack (MPF's priorities and keys) and light groups."""

import pytest

from tests.helpers import basic_machine
from vukery.core.errors import ConfigError
from vukery.testing import GameRig, expect

RED, GREEN, BLUE, BLACK = (255, 0, 0), (0, 255, 0), (0, 0, 255), (0, 0, 0)


def _lights(config):
    config["lights"] = {f"l_lane_{i}": {"number": str(10 + i)} for i in range(1, 4)} | config[
        "lights"
    ]
    config["light_groups"] = {"lanes": "l_lane_1, l_lane_2, l_lane_3"}


@pytest.fixture
def rig(tmp_path):
    game = GameRig(basic_machine(tmp_path, edit=_lights))
    yield game
    game.stop()


def describe_the_light_stack():
    def it_shows_the_highest_priority(rig):
        light = rig.machine.lights["l_lane_1"]
        light.color("ff0000")                           # priority 0, no key
        light.color("00ff00", priority=10, key="show")
        expect(light.current_color()).to_equal(GREEN)
        light.color("0000ff", priority=5, key="mode")  # lower: saved, not shown
        expect(light.current_color()).to_equal(GREEN)

    def it_reveals_whats_underneath_when_a_key_is_removed(rig):
        light = rig.machine.lights["l_lane_1"]
        light.color("ff0000")
        light.color("00ff00", priority=10, key="show")
        light.color("0000ff", priority=5, key="mode")
        light.remove("show")
        expect(light.current_color()).to_equal(BLUE)
        light.remove("mode")
        expect(light.current_color()).to_equal(RED)

    def it_replaces_an_entry_with_the_same_key(rig):
        light = rig.machine.lights["l_lane_1"]
        light.color("ff0000", priority=10, key="show")
        light.color("00ff00", priority=10, key="show")
        expect((light.current_color(), len(light.stack))).to_equal((GREEN, 1))

    def it_shows_the_latest_on_a_tie(rig):
        light = rig.machine.lights["l_lane_1"]
        light.color("ff0000", priority=10, key="a")
        light.color("00ff00", priority=10, key="b")
        expect(light.current_color()).to_equal(GREEN)

    def it_is_off_with_nothing_on_the_stack(rig):
        light = rig.machine.lights["l_lane_1"]
        light.color("ff0000", key="only")
        light.remove("only")
        expect(light.current_color()).to_equal(BLACK)

    def it_fades_to_whats_underneath(rig):
        light = rig.machine.lights["l_lane_1"]
        light.color("000000")
        light.color("ffffff", priority=10, key="show")
        light.remove("show", fade_ms=1000)
        rig.advance(0.5)
        expect(light.current_color()).to_equal((128, 128, 128))

    def it_ignores_removing_a_key_that_isnt_there(rig):
        light = rig.machine.lights["l_lane_1"]
        light.color("ff0000")
        light.remove("nothing")
        expect(light.current_color()).to_equal(RED)


def describe_light_groups():
    def it_keeps_its_lights_in_order(rig):
        group = rig.machine.light_groups["lanes"]
        expect([light.name for light in group]).to_equal(["l_lane_1", "l_lane_2", "l_lane_3"])
        expect((len(group), group[1].name)).to_equal((3, "l_lane_2"))

    def it_colors_every_light_in_it(rig):
        group = rig.machine.light_groups["lanes"]
        group.color("ff0000", priority=10, key="show")
        expect([light.current_color() for light in group]).to_equal([RED, RED, RED])
        group.remove("show")
        expect([light.current_color() for light in group]).to_equal([BLACK, BLACK, BLACK])

    def it_turns_them_on_and_off(rig):
        group = rig.machine.light_groups["lanes"]
        group.on()
        expect(group[0].current_color()).to_equal((255, 255, 255))
        group.off()
        expect(group[2].current_color()).to_equal(BLACK)

    @pytest.mark.parametrize(
        ("groups", "message"),
        [
            ({"lanes": "l_lane_1, l_nope"}, "no light named l_nope"),
            ({"l_frenzy": "l_lane_1"}, "already a light with that name"),
            ({"lanes": []}, "list its lights"),
        ],
    )
    def it_explains_a_group_it_cant_make(tmp_path, groups, message):
        def edit(config):
            _lights(config)
            config["light_groups"] = groups

        with pytest.raises(ConfigError, match=message):
            GameRig(basic_machine(tmp_path, edit=edit))


def describe_its_log():
    def it_logs_a_color_a_mode_puts_on_and_takes_off(rig, caplog):
        caplog.set_level("DEBUG", logger="vukery.devices.light")
        light = rig.machine.lights["l_lane_1"]
        light.color("ff0000", priority=50, key="backbox_lights")
        light.remove("backbox_lights")

        expect(caplog.text).to_contain("ff0000 from backbox_lights, priority 50")
        expect(caplog.text).to_contain("backbox_lights's color taken off: showing off")

    def it_logs_only_what_a_shows_frame_changes(rig, caplog):
        rig.start_game()
        caplog.set_level("DEBUG", logger="vukery.devices.light")
        rig.machine.lights["l_lane_1"].color("ff0000", key="show:attract:1")

        expect(caplog.text).to_contain("now ff0000 (was 000000)")
        expect(caplog.text).not_to_contain("show:attract:1")

    def it_logs_what_a_light_shows_only_when_it_changes(rig, caplog):
        rig.start_game()
        caplog.set_level("DEBUG", logger="vukery.devices.light")
        light = rig.machine.lights["l_lane_1"]
        light.color("ff0000", priority=50, key="backbox_lights")
        light.color("00ff00", priority=10, key="base")         # under it: still red
        light.remove("backbox_lights")

        expect(caplog.text.count("now ff0000 (was 000000)")).to_equal(1)
        expect(caplog.text.count("now 00ff00 (was ff0000)")).to_equal(1)
        expect(caplog.text.count("(was")).to_equal(2)

    def it_leaves_out_what_a_light_shows_between_games(rig, caplog):
        caplog.set_level("DEBUG", logger="vukery.devices.light")
        rig.machine.lights["l_lane_1"].color("ff0000", key="show:attract:1")

        expect(caplog.text).to_equal("")

    def it_logs_nothing_more_at_info(rig, caplog):
        caplog.set_level("INFO", logger="vukery.devices.light")
        rig.machine.lights["l_lane_1"].color("ff0000", priority=50, key="backbox_lights")

        expect(caplog.text).to_equal("")
