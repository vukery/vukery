"""How actors look as modes say: live numbers, opacity, sprite sheets, meters, turning, tints."""

import pytest

from tests.helpers import needs_a_screen
from tests.media.test_shaders import _brushes, _cleared, _pixel, _read
from vukery.core.errors import ConfigError
from vukery.mc.state import WHOLE, DrawImage, MediaState
from vukery.media.scenes import Image, Scene, Sheet, Text, Video
from vukery.testing import expect


class Clock:   # the media controller's, moved by hand
    time = 0.0

    def __call__(self):
        return self.time


def _state(*actors, values=None, width=800, height=400, clock=None):
    """A display showing these actors, over images of 200 by 100 pixels."""
    state = MediaState(now=clock or Clock())
    pictures = {"knight": {"file": "/m/knight.png", "width": 200, "height": 100}}
    state.apply(
        {
            "type": "welcome",
            "displays": {"main": {"width": width, "height": height}},
            "scenes": {"s": Scene(*actors).to_data()},
            "showing": {"main": "s"},
            "images": pictures | {"puff": {"file": "/m/puff.png", "width": 400, "height": 200}},
            "values": values or {},
        }
    )
    return state


def _publish(state, **values):
    state.apply({"type": "values", "mode": "battle", "values": values})


def _rounded(picture):
    numbers = (picture.x, picture.y, picture.width, picture.height, picture.angle)
    return tuple(round(number, 3) for number in numbers)


def describe_live_numbers():
    def it_places_an_actor_where_a_mode_says():
        state = _state(Image("knight", x="{battle.x}", width=0.25), values={"battle": {"x": 0.2}})
        expect(_rounded(state.pictures("main")[0])[:2]).to_equal((0.2, 0.5))

        _publish(state, x=0.7)
        expect(_rounded(state.pictures("main")[0])[:2]).to_equal((0.7, 0.5))

    def it_draws_nothing_until_the_value_is_a_number():
        state = _state(Image("knight", y="{battle.y}"))
        expect(state.pictures("main")).to_equal([])

        _publish(state, y="high")
        expect(state.pictures("main")).to_equal([])

        _publish(state, y=0.25)
        expect(len(state.pictures("main"))).to_equal(1)

    def it_sizes_an_actor_as_a_mode_says():
        state = _state(Image("knight", width="{battle.size}"), values={"battle": {"size": 0.5}})
        expect(_rounded(state.pictures("main")[0])[2:4]).to_equal((0.5, 0.5))

    def it_sizes_a_text_as_a_mode_says():
        state = _state(Text("HIT", size="{battle.size}"), values={"battle": {"size": 0.3}})
        expect(state.texts("main")[0].size).to_equal(0.3)

    def it_moves_a_scene_with_all_it_holds():  # a shake
        quake = Scene(Image("knight", x=0.25)).placed(x="{battle.shake}")
        state = _state(quake, values={"battle": {"shake": 0.55}})
        expect(_rounded(state.pictures("main")[0])[0]).to_equal(0.3)

    def it_moves_on_from_where_a_live_value_puts_it():
        bob = Image("knight", x="{battle.x}", y=0.5, width=0.25).moves(y=0.7, seconds=2)
        clock = Clock()
        state = _state(bob, values={"battle": {"x": 0.3}}, clock=clock)
        clock.time = 1.0
        expect(_rounded(state.pictures("main")[0])[:2]).to_equal((0.3, 0.6))

    def it_keeps_crossfading_a_picture_that_moves():
        clock = Clock()
        flag = Image("{battle.flag}", x="{battle.x}", crossfade=1)
        state = _state(flag, values={"battle": {"flag": "knight", "x": 0.5}}, clock=clock)
        state.pictures("main")
        _publish(state, flag="puff", x=0.6)
        state.pictures("main")
        clock.time = 0.2                           # drawn frame by frame
        state.pictures("main")
        clock.time = 0.4
        expect([p.image for p in state.pictures("main")]).to_equal(["knight", "puff"])

    @pytest.mark.parametrize(
        "make",
        [
            lambda: Image("knight", x="left"),
            lambda: Image("knight", rotation=True),
            lambda: Text("HIT", opacity="{battle.fade"),
            lambda: Image("knight", width="{battle.size:.2}"),
        ],
    )
    def it_refuses_what_isnt_a_number_or_a_live_value(make):
        with pytest.raises(ConfigError, match="a number, or a live value"):
            make()

    def it_still_refuses_a_size_of_0():
        with pytest.raises(ConfigError, match="width must be above 0"):
            Image("knight", width=0)


def describe_opacity():
    def it_fades_an_actor():
        state = _state(Text("HIT", opacity=0.25))
        expect(state.texts("main")[0].opacity).to_equal(0.25)

    def it_fades_what_a_scene_holds_with_it():
        faded = Scene(Text("HIT", opacity=0.5)).placed(opacity="{battle.fade}")
        state = _state(faded, values={"battle": {"fade": 0.5}})
        expect(state.texts("main")[0].opacity).to_equal(0.25)

    def it_hides_one_at_0():
        state = _state(Image("knight", opacity="{battle.fade}"), values={"battle": {"fade": 0}})
        expect(state.pictures("main")).to_equal([])

    def it_is_data_only_when_its_not_1():
        expect("opacity" in Text("HIT").to_data()).to_be_false()
        expect(Scene().placed(opacity=0.5).to_data()["opacity"]).to_equal(0.5)
        expect(Video("intro", opacity=0.5).to_data()["opacity"]).to_equal(0.5)


def describe_a_sprite_sheet():
    def _part(clock, seconds, sheet):
        clock.time = seconds
        return sheet.pictures("main")[0].part

    def it_plays_its_frames_left_to_right_then_down_and_stays_on_the_last():
        clock = Clock()
        sheet = _state(Image("puff", width=0.5).plays(columns=2, rows=2, rate=10), clock=clock)
        expect(_part(clock, 0.0, sheet)).to_equal((0.0, 0.5, 0.5, 0.5))
        expect(_part(clock, 0.15, sheet)).to_equal((0.5, 0.5, 0.5, 0.5))
        expect(_part(clock, 0.25, sheet)).to_equal((0.0, 0.0, 0.5, 0.5))
        expect(_part(clock, 9.0, sheet)).to_equal((0.5, 0.0, 0.5, 0.5))

    def it_plays_only_the_frames_it_has():
        clock = Clock()
        sheet = _state(Image("puff").plays(columns=2, rows=2, frames=3, rate=10), clock=clock)
        expect(_part(clock, 9.0, sheet)).to_equal((0.0, 0.0, 0.5, 0.5))

    def it_repeats():
        clock = Clock()
        sheet = _state(Image("puff").plays(columns=4, rate=10, will_repeat=True), clock=clock)
        expect(_part(clock, 0.45, sheet)[0]).to_equal(0.0)

    def it_goes_there_and_back():
        clock = Clock()
        bird = Image("puff").plays(columns=4, rate=10, will_return=True)
        sheet = _state(bird, clock=clock)
        expect([_part(clock, t, sheet)[0] for t in (0.35, 0.55, 0.65, 9.0)]).to_equal(
            [0.75, 0.25, 0.0, 0.0],
        )

    def it_repeats_there_and_back():
        clock = Clock()
        bird = Image("puff").plays(columns=4, rate=10, will_repeat=True, will_return=True)
        sheet = _state(bird, clock=clock)
        expect([_part(clock, t, sheet)[0] for t in (0.35, 0.45, 0.65)]).to_equal([0.75, 0.5, 0.0])

    def it_holds_the_frame_a_value_names():
        clock = Clock()
        meter = Image("puff").plays(columns=4, frame="{battle.count}")
        sheet = _state(meter, values={"battle": {"count": 2}}, clock=clock)
        expect(_part(clock, 9.0, sheet)[0]).to_equal(0.5)          # the third, however long
        _publish(sheet, count=7)
        expect(_part(clock, 9.0, sheet)[0]).to_equal(0.75)         # past the last: the last

    def it_takes_a_frame_as_a_number_or_a_value():
        with pytest.raises(ConfigError, match="frame is a number"):
            Image("puff").plays(columns=4, frame="third")

    def it_is_sized_as_one_frame():   # 200 by 100 pixels each: the shape of the display
        sheet = _state(Image("puff").plays(columns=2, rows=2))
        expect(_rounded(sheet.pictures("main")[0])[2:4]).to_equal((1.0, 1.0))

    def it_is_data():
        data = Image("puff").plays(columns=6, rate=12, will_repeat=True).to_data()
        expect(data["sheet"]).to_equal(
            {
                "columns": 6,
                "rows": 1,
                "frames": None,
                "rate": 12,
                "will_repeat": True,
                "will_return": False,
            },
        )

    @pytest.mark.parametrize(
        ("make", "message"),
        [
            (lambda: Sheet(0), "1 or more columns and rows"),
            (lambda: Sheet(2, frames=5), "has 1 to 2 frames"),
            (lambda: Sheet(2, rate=0), "some pictures a second"),
        ],
    )
    def it_refuses_one_that_makes_no_sense(make, message):
        with pytest.raises(ConfigError, match=message):
            make()


def describe_a_meter():
    def it_shows_part_of_its_picture_from_the_left():
        meter = Image("knight", shown="{battle.health}")
        state = _state(meter, values={"battle": {"health": 0.25}})
        picture = state.pictures("main")[0]
        expect(picture.part).to_equal((0.0, 0.0, 0.25, 1.0))
        expect(_rounded(picture)[:4]).to_equal((0.125, 0.5, 0.25, 1.0))   # its left end stays put

    @pytest.mark.parametrize(
        ("side", "part", "at"),
        [
            ("right", (0.75, 0.0, 0.25, 1.0), (0.875, 0.5)),
            ("bottom", (0.0, 0.0, 1.0, 0.25), (0.5, 0.125)),
            ("top", (0.0, 0.75, 1.0, 0.25), (0.5, 0.875)),
        ],
    )
    def it_shows_it_from_a_side(side, part, at):
        state = _state(Image("knight", shown=0.25, shown_from=side))
        picture = state.pictures("main")[0]
        expect(picture.part).to_equal(part)
        expect(_rounded(picture)[:2]).to_equal(at)

    def it_shows_nothing_when_empty():
        state = _state(Image("knight", shown=0))
        expect(state.pictures("main")).to_equal([])

    def it_shows_part_of_a_sheets_frame():
        state = _state(Image("puff", shown=0.5).plays(columns=2, rows=2))
        expect(state.pictures("main")[0].part).to_equal((0.0, 0.5, 0.25, 0.5))

    def it_refuses_a_side_it_doesnt_have():
        with pytest.raises(ConfigError, match="shown_from is a side"):
            Image("knight", shown_from="middle")


def describe_turning():
    def it_turns_about_its_middle():
        state = _state(Image("knight", width=0.5, rotation=30))
        expect(_rounded(state.pictures("main")[0])).to_equal((0.5, 0.5, 0.5, 0.5, 30.0))

    def it_turns_about_its_pivot():   # half the display wide: its left end is a quarter in
        state = _state(Image("knight", width=0.5, rotation=180, pivot=(0.0, 0.5)))
        expect(_rounded(state.pictures("main")[0])[:2]).to_equal((0.0, 0.5))

    def it_turns_as_it_looks_on_a_display_thats_not_square():
        # 800 by 400: a quarter turn about its left end stands it up from there
        state = _state(Image("knight", width=0.5, rotation=90, pivot=(0.0, 0.5)))
        expect(_rounded(state.pictures("main")[0])[:2]).to_equal((0.25, 1.0))

    def it_turns_with_where_its_going():
        clock = Clock()
        thrown = Image("knight", width=0.1, rotation=10).moves(x=0.9, seconds=1, will_turn=True)
        state = _state(thrown, clock=clock)
        expect(_rounded(state.pictures("main")[0])[4]).to_equal(10.0)

    def it_turns_a_meter_about_its_pivot():
        state = _state(Image("knight", width=0.5, shown=0.5, rotation=180, pivot=(0.0, 0.5)))
        expect(_rounded(state.pictures("main")[0])[:2]).to_equal((0.125, 0.5))

    def it_refuses_a_pivot_that_isnt_a_point():
        with pytest.raises(ConfigError, match="pivot is a point"):
            Image("knight", pivot=(0.5,))


def describe_a_tint():
    def it_colors_a_picture():
        state = _state(Image("knight", tint="red"))
        expect(state.pictures("main")[0].tint).to_equal("ff0000")

    def it_follows_a_value():
        state = _state(Image("knight", tint="{battle.tint}"), values={"battle": {"tint": "00ff00"}})
        expect(state.pictures("main")[0].tint).to_equal("00ff00")

    def it_leaves_a_picture_be_by_default():
        state = _state(Image("knight"))
        expect(state.pictures("main")).to_equal([DrawImage("knight", 0.5, 0.5, 1.0, 1.0)])
        expect(state.pictures("main")[0].part).to_equal(WHOLE)
        expect(Image("knight").to_data()).to_equal(
            {"type": "image", "image": "knight", "x": 0.5, "y": 0.5},
        )


@pytest.fixture
def window():
    needs_a_screen()
    import pyglet

    window = pyglet.window.Window(200, 100, visible=False)
    yield window
    window.close()


def _halves(tmp_path):
    """A picture of 200 by 100: red on the left, blue on the right."""
    from PIL import Image as Picture

    picture = Picture.new("RGBA", (200, 100), (0, 0, 255, 255))
    picture.paste((255, 0, 0, 255), (0, 0, 100, 100))
    path = tmp_path / "halves.png"
    picture.save(path)
    return path


def _painted(window, tmp_path, image):
    """The image drawn in a scene filling the window: its pixels."""
    from vukery.mc.app import draw_scene
    from vukery.mc.paint import Box

    state = MediaState(now=Clock())
    state.apply(
        {
            "type": "welcome",
            "displays": {"main": {"width": 200, "height": 100}},
            "scenes": {"s": Scene(image).to_data()},
            "showing": {"main": "s"},
            "images": {"halves": {"file": str(_halves(tmp_path)), "width": 200, "height": 100}},
        }
    )
    _cleared(window)
    draw_scene(state, "main", Box(0, 0, window.width, window.height), _brushes(window))
    return _read()


def describe_drawing_an_image():
    def it_draws_the_part_a_meter_shows(window, tmp_path):
        drawn = _painted(window, tmp_path, Image("halves", shown=0.75, shown_from="right"))
        expect(_pixel(drawn, 0.1, 0.5)).to_equal((0, 0, 0, 255))           # not shown
        expect(_pixel(drawn, 0.4, 0.5)).to_equal((255, 0, 0, 255))
        expect(_pixel(drawn, 0.9, 0.5)).to_equal((0, 0, 255, 255))

    def it_draws_a_frame_of_a_sheet(window, tmp_path):
        drawn = _painted(window, tmp_path, Image("halves", width=1.0, height=1.0).plays(columns=2))
        expect(_pixel(drawn, 0.1, 0.5)).to_equal((255, 0, 0, 255))         # the first: all red
        expect(_pixel(drawn, 0.9, 0.5)).to_equal((255, 0, 0, 255))

    def it_tints_and_fades_it(window, tmp_path):
        drawn = _painted(window, tmp_path, Image("halves", tint="808080", opacity=0.5))
        red = _pixel(drawn, 0.25, 0.5)
        expect(red[0]).to_be_greater_than(50)
        expect(red[0]).to_be_less_than(80)          # a half, of a half: a quarter of the red
        expect(red[1:3]).to_equal((0, 0))

    def it_turns_it(window, tmp_path):
        drawn = _painted(window, tmp_path, Image("halves", rotation=180))
        expect(_pixel(drawn, 0.25, 0.5)).to_equal((0, 0, 255, 255))         # blue's on the left
        expect(_pixel(drawn, 0.75, 0.5)).to_equal((255, 0, 0, 255))
