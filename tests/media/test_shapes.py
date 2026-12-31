"""Shapes (lines, polygons, circles, arcs) and actors that appear, last and fade."""

import pytest

from tests.helpers import needs_a_screen
from vukery.core.errors import ConfigError
from vukery.mc.state import DrawShape, MediaState
from vukery.media.scenes import Arc, Circle, Line, Polygon, Scene, Text
from vukery.testing import expect


def describe_shapes_as_data():
    def it_says_a_lines_points_color_and_width():
        line = Line((0.1, 0.2), (0.3, 0.4), (0.5, 0.2), color="96ff3c40", width=0.02)

        expect(line.to_data()).to_equal(
            {
                "type": "line",
                "x": 0.5,
                "y": 0.5,
                "points": [[0.1, 0.2], [0.3, 0.4], [0.5, 0.2]],
                "color": "96ff3c40",
                "width": 0.02,
            },
        )

    def it_says_a_polygons_points():
        data = Polygon((0, 0), (1, 0), (1, 1), color="#FFFFFF").to_data()

        expect(data["type"]).to_equal("polygon")
        expect(data["points"]).to_equal([[0.0, 0.0], [1.0, 0.0], [1.0, 1.0]])
        expect(data["color"]).to_equal("ffffff")

    def it_says_where_a_circle_and_an_arc_are_and_how_big():
        circle = Circle(0.25, 0.75, 0.1, color="ff0000").to_data()
        arc = Arc(0.5, 0.5, 0.2, start=90, end=180, width=0.01).to_data()

        expect((circle["type"], circle["x"], circle["y"], circle["radius"])).to_equal(
            ("circle", 0.25, 0.75, 0.1),
        )
        expect((arc["type"], arc["start"], arc["end"], arc["width"])).to_equal(
            ("arc", 90, 180, 0.01),
        )

    def it_says_when_an_actor_appears():
        data = Text("ZAP").appears(after=0.1, seconds=0.5, fade=0.2).to_data()

        expect(data["appear"]).to_equal({"after": 0.1, "seconds": 0.5, "fade": 0.2})

    def it_says_when_a_scene_appears():
        data = Scene(Circle()).appears(after=0.2).to_data()

        expect(data["appear"]).to_equal({"after": 0.2, "seconds": None, "fade": 0.0})

    def it_takes_a_live_value_for_a_size():
        expect(Circle(radius="{timer.size}").to_data()["radius"]).to_equal("{timer.size}")

    def it_refuses_shapes_it_cant_draw():
        with pytest.raises(ConfigError, match="2 points or more, not 1"):
            Line((0, 0))
        with pytest.raises(ConfigError, match="3 points or more"):
            Polygon((0, 0), (1, 1))
        with pytest.raises(ConfigError, match=r"\(x, y\) fractions"):
            Line((0, 0), "middle")
        with pytest.raises(ConfigError, match="width must be above 0"):
            Line((0, 0), (1, 1), width=0)
        with pytest.raises(ConfigError, match="radius must be above 0"):
            Circle(radius=-0.1)
        with pytest.raises(ConfigError, match="to a different end"):
            Arc(start=45, end=45)
        with pytest.raises(ConfigError, match="Not a color"):
            Circle(color="greenish")

    def it_takes_a_color_name_as_lights_do():
        expect(Circle(color="White").to_data()["color"]).to_equal("ffffff")
        expect(Text("hi", color="orange").to_data()["color"]).to_equal("ffa500")

    def it_refuses_appearing_it_cant_do():
        with pytest.raises(ConfigError, match="after 0 seconds or more"):
            Text("X").appears(after=-1)
        with pytest.raises(ConfigError, match="for some time"):
            Text("X").appears(seconds=0)
        with pytest.raises(ConfigError, match="needs seconds= at least as long"):
            Text("X").appears(fade=0.5)
        with pytest.raises(ConfigError, match="needs seconds= at least as long"):
            Text("X").appears(seconds=0.2, fade=0.5)


def _state(*actors, region=None):
    """A media controller showing a scene of ``actors``, with a clock to move on."""
    clock = [10.0]
    state = MediaState(now=lambda: clock[0])
    scene = Scene(*actors)
    if region:
        scene = Scene(scene.placed(*region))
    state.apply(
        {
            "type": "welcome",
            "displays": {"main": {"width": 200, "height": 100}},
            "scenes": {"shapes": scene.to_data()},
            "showing": {"main": "shapes"},
            "started": True,
        }
    )
    return state, clock


def _seen(state):
    return [round(shape.opacity, 3) for shape in state.shapes_on("main")]


def describe_shapes_in_the_media_controller():
    def it_places_a_shapes_points_in_its_scene():
        state, _ = _state(Line((0.0, 0.0), (1.0, 1.0)), region=(0.75, 0.5, 0.5, 1.0))

        expect(state.shapes_on("main")[0].points).to_equal(((0.5, 0.0), (1.0, 1.0)))

    def it_gives_sizes_as_fractions_of_the_displays_height():
        state, _ = _state(Arc(radius=0.2, width=0.1, start=0, end=90), region=(0.5, 0.5, 1.0, 0.5))

        drawn = state.shapes_on("main")[0]

        expect((drawn.radius, drawn.width, drawn.start, drawn.end)).to_equal((0.1, 0.05, 0.0, 90.0))

    def it_reads_live_values_as_its_drawn():           # a ring that runs down with a timer
        ring = Arc(radius="{timer.size}", start=90, end="{timer.left}", width=0.1)
        state, _ = _state(ring, Circle(x="{timer.x}", radius=0.1))
        values = {"left": 180, "size": 0.4, "x": 0.25}
        state.apply({"type": "values", "mode": "timer", "values": values})

        arc, circle = state.shapes_on("main")

        expect((arc.radius, arc.start, arc.end)).to_equal((0.4, 90.0, 180.0))
        expect(circle.points).to_equal(((0.25, 0.5),))

    def it_moves_a_shape_with_its_moves():
        state, clock = _state(Circle(0.2, 0.5).moves(x=0.4, seconds=1.0))

        clock[0] += 1.0

        expect(state.shapes_on("main")[0].points[0][0]).to_be_close_to(0.4)

    def it_sees_through_a_shape_as_its_color_says():
        state, _ = _state(Circle(color="ffffff80"))

        drawn = state.shapes_on("main")[0]

        expect((drawn.color, round(drawn.opacity, 2))).to_equal(("ffffff", 0.5))

    def it_slides_a_shape_with_its_scene_as_another_pushes_it_out():
        state, clock = _state(Circle(0.5, 0.5))
        enter = {"side": "right", "seconds": 1}
        state.apply({"type": "show", "display": "main", "scene": "shapes", "enter": enter})

        clock[0] += 0.5

        # the scene as it was goes left; itself again, from the right
        going, coming = (drawn.points[0][0] for drawn in state.draws("main"))
        expect(going).to_be_less_than(0.5)
        expect(coming).to_be_greater_than(0.5)


def describe_appearing():
    def it_waits_until_its_time():
        state, clock = _state(Circle().appears(after=0.5))

        expect(state.shapes_on("main")).to_equal([])
        clock[0] += 0.5
        expect(_seen(state)).to_equal([1.0])

    def it_goes_once_its_seconds_are_up():
        state, clock = _state(Circle().appears(seconds=0.3))

        clock[0] += 0.3

        expect(state.shapes_on("main")).to_equal([])

    def it_fades_over_the_last_of_its_seconds():
        state, clock = _state(Circle().appears(after=0.1, seconds=1.0, fade=0.4))

        clock[0] += 0.1 + 0.6
        expect(_seen(state)).to_equal([1.0])
        clock[0] += 0.2
        expect(_seen(state)).to_equal([0.5])

    def it_blinks_from_when_it_appears():
        state, clock = _state(Circle().appears(after=1.0).blinks(every=0.1, times=1))

        clock[0] += 1.05
        expect(_seen(state)).to_equal([1.0])
        clock[0] += 0.1
        expect(_seen(state)).to_equal([])

    def it_times_what_is_inside_a_scene_from_when_the_scene_appears():
        flash = Polygon((0, 0), (1, 0), (1, 1)).appears(seconds=0.1)
        bolt = Scene(flash, Line((0, 1), (1, 0))).appears(after=0.5, seconds=1.0, fade=0.5)
        state, clock = _state(bolt)

        clock[0] += 0.55
        expect([shape.shape for shape in state.shapes_on("main")]).to_equal(["polygon", "line"])
        clock[0] += 0.7
        expect(_seen(state)).to_equal([0.5])


@pytest.fixture
def window():
    needs_a_screen()
    import pyglet

    window = pyglet.window.Window(200, 100, visible=False)
    yield window
    window.close()


def _drawn(window, *shapes, brushes=None):
    """Shapes drawn in a scene filling the window, over the scene's black: (width, height,
    RGBA bytes)."""
    import pyglet
    from pyglet import gl
    from pyglet.math import Mat4

    from vukery.mc.app import Brushes, FontBook, ImageBook, draw_scene, pixel_ratio
    from vukery.mc.paint import Box

    state, _ = _state(*shapes)
    brushes = brushes or Brushes(FontBook(), ImageBook(), pixel_ratio=pixel_ratio(window))
    window.dispatch_events()
    window.switch_to()
    # as a shown window's resize sets them: a hidden window's may not be set yet
    gl.glViewport(0, 0, *window.get_framebuffer_size())
    window.projection = Mat4.orthogonal_projection(0, window.width, 0, window.height, -255, 255)
    window.clear()
    draw_scene(state, "main", Box(0, 0, window.width, window.height), brushes)
    image = pyglet.image.get_buffer_manager().get_color_buffer().get_image_data()
    return image.width, image.height, image.get_data("RGBA", image.width * 4)


def _pixel(drawn, x, y):
    """The color at a point, in fractions of the window from its bottom left."""
    width, height, data = drawn
    at = (int(y * height) * width + int(x * width)) * 4
    return tuple(data[at : at + 4])


RED, BLACK = (255, 0, 0, 255), (0, 0, 0, 255)


def describe_drawing_shapes():
    def it_draws_a_line_through_its_points(window):
        drawn = _drawn(window, Line((0.0, 0.5), (0.5, 0.5), (0.5, 1.0), color="ff0000", width=0.1))

        expect(_pixel(drawn, 0.25, 0.5)).to_equal(RED)
        expect(_pixel(drawn, 0.5, 0.75)).to_equal(RED)
        expect(_pixel(drawn, 0.75, 0.25)).to_equal(BLACK)

    def it_fills_a_polygon_even_a_concave_one(window):
        arrow = Polygon((0.1, 0.1), (0.9, 0.5), (0.1, 0.9), (0.4, 0.5), color="ff0000")

        drawn = _drawn(window, arrow)

        expect(_pixel(drawn, 0.6, 0.5)).to_equal(RED)
        expect(_pixel(drawn, 0.2, 0.5)).to_equal(BLACK)          # the notch

    def it_fills_a_circle_and_draws_an_arcs_edge(window):
        circle = Circle(0.25, 0.5, 0.3, color="ff0000")
        arc = Arc(0.75, 0.5, 0.3, start=0, end=360, color="ff0000", width=0.1)

        drawn = _drawn(window, circle, arc)

        expect(_pixel(drawn, 0.25, 0.5)).to_equal(RED)
        expect(_pixel(drawn, 0.75, 0.5)).to_equal(BLACK)          # inside the ring
        expect(_pixel(drawn, 0.75, 0.8)).to_equal(RED)            # on it

    def it_draws_a_see_through_shape_over_what_is_under_it(window):
        drawn = _drawn(window, Circle(radius=0.4, color="ff000080"))

        expect(_pixel(drawn, 0.5, 0.5)[0]).to_be_close_to(128, 1)

    def it_keeps_a_shape_from_frame_to_frame_and_remakes_one_that_changes(window):
        from vukery.mc.app import Brushes, FontBook, ImageBook, pixel_ratio

        brushes = Brushes(FontBook(), ImageBook(), pixel_ratio=pixel_ratio(window))

        _drawn(window, Circle(0.25, 0.5, 0.2, color="ff0000"), brushes=brushes)
        _drawn(window, Circle(0.25, 0.5, 0.2, color="00ff00"), brushes=brushes)
        drawn = _drawn(window, Circle(0.75, 0.5, 0.2, color="00ff00"), brushes=brushes)

        expect(_pixel(drawn, 0.75, 0.5)).to_equal((0, 255, 0, 255))
        expect(_pixel(drawn, 0.25, 0.5)).to_equal(BLACK)


def describe_its_draw_item():
    def it_has_no_width_or_radius_unless_given():
        drawn = DrawShape("polygon", ((0.0, 0.0),), "ffffff")

        expect((drawn.width, drawn.radius, drawn.start, drawn.end)).to_equal((0.0, 0.0, 0.0, 360.0))
