"""Shaders: ``Shader`` actors, GLSL files in ``assets/shaders/`` written as Shadertoy's are."""

import logging
from pathlib import Path

import pytest

from tests.helpers import basic_machine, needs_a_screen
from vukery.core.errors import ConfigError
from vukery.mc.state import DrawShader, MediaState
from vukery.media.scenes import Image, Scene, Shader, images_in, shaders_in
from vukery.testing import GameRig, expect

HALVES = """
uniform float brightness = 1.0;

void mainImage(out vec4 fragColor, in vec2 fragCoord) {
    vec2 uv = fragCoord / iResolution.xy;
    vec3 left = vec3(1.0, 0.0, 0.0);
    vec3 right = vec3(0.0, 1.0, 0.0);
    fragColor = vec4((uv.x < 0.5 ? left : right) * brightness, 1.0);
}
"""

MODE = """
from vukery import Mode

from .scenes import storm


class Storm(Mode):
    start_on = "storm_on"
    is_game = False
    scenes = (storm,)

    def mode_start(self):
        self.publish(flash=0.25)
        self.show_scene(storm)
"""


def _scenes(shader="halves", picture=None):
    return f"""
from vukery.media.scenes import Scene, Shader, scene


@scene
def storm():
    values = {{"brightness": "{{storm.flash}}"}}         # a published value, live
    return Scene(Shader({shader!r}, picture={picture!r}, values=values))
"""


def _game(tmp_path, shader="halves", source=HALVES, picture=None):
    files = {
        "modes/storm/mode.py": MODE,
        "modes/storm/scenes.py": _scenes(shader, picture),
        "assets/shaders/halves.frag": source,
    }
    return GameRig(basic_machine(tmp_path, files=files, example="display"))


def describe_a_shader_actor():
    def it_fills_its_scene_unless_its_given_a_size():
        data = Shader("storm").to_data()

        expect(data).to_equal(
            {"type": "shader", "shader": "storm", "x": 0.5, "y": 0.5, "width": 1.0, "height": 1.0},
        )

    def it_says_its_picture_and_its_own_uniforms():
        shader = Shader("burn", picture="nuke", values={"glow": 0.35, "focus": [0.5, 0.6]})

        expect(shader.to_data()["picture"]).to_equal("nuke")
        expect(shader.to_data()["values"]).to_equal({"glow": 0.35, "focus": [0.5, 0.6]})

    def it_finds_the_shaders_and_their_pictures_in_a_scene():
        inside = Scene(Shader("burn", picture="nuke"))
        data = Scene(Image("sky"), inside.placed(x=0.3, width=0.5)).to_data()

        expect(shaders_in(data)).to_equal({"burn"})
        expect(images_in(data)).to_equal({"sky", "nuke"})

    def it_refuses_what_isnt_a_name_a_size_or_a_uniform():
        with pytest.raises(ConfigError, match="A shader is a name"):
            Shader("")
        with pytest.raises(ConfigError, match="width must be above 0"):
            Shader("storm", width=0)
        with pytest.raises(ConfigError, match="picture is an image"):
            Shader("storm", picture="")
        with pytest.raises(ConfigError, match="isn't a uniform"):
            Shader("storm", values={"2x": 1})
        with pytest.raises(ConfigError, match="is a number"):
            Shader("storm", values={"on": True})
        with pytest.raises(ConfigError, match="2 to 4 numbers"):
            Shader("storm", values={"v": [1, 2, 3, 4, 5]})


def describe_a_machines_shaders():
    def it_tells_the_media_controllers_where_each_one_is(tmp_path):
        game = _game(tmp_path)

        shaders = game.machine.media.welcome()["shaders"]

        expect(list(shaders)).to_contain("halves")
        expect(shaders["halves"]["file"]).to_end_with("assets/shaders/halves.frag")
        game.stop()

    def it_refuses_a_scene_whose_shader_isnt_there(tmp_path):
        missing = "shows shader 'lightning', which isn't in assets/shaders/"

        with pytest.raises(ConfigError, match=missing):
            _game(tmp_path, shader="lightning")

    def it_refuses_a_shader_with_no_main_image(tmp_path):
        source = "void main() { gl_FragColor = vec4(1.0); }"

        with pytest.raises(ConfigError, match="has no mainImage"):
            _game(tmp_path, source=source)

    def it_stands_in_for_a_picture_that_isnt_there(tmp_path, caplog):
        with caplog.at_level(logging.WARNING):
            _game(tmp_path, picture="nuke").stop()
        expect(caplog.text).to_contain("shows image 'nuke'")

    def it_shows_on_the_display_with_its_uniforms_filled_in(tmp_path):
        game = _game(tmp_path)

        game.post("storm_on")
        game.advance(0.5)

        expect(game.shaders()).to_equal(["halves"])
        drawn = game.display.shaders_on("main")[0]
        expect(drawn.values).to_equal((("brightness", 0.25),))
        expect(drawn.seconds).to_be_greater_than(0.4)
        game.stop()


def _state(actor, values=None, seconds=0.0):
    """A media controller showing a scene of one actor, ``seconds`` after it was shown."""
    clock = [10.0]
    state = MediaState(now=lambda: clock[0])
    state.apply(
        {
            "type": "welcome",
            "displays": {"main": {"width": 200, "height": 100}},
            "scenes": {"storm": {"actors": [actor]}},
            "showing": {"main": "storm"},
            "shaders": {"halves": {"file": "halves.frag"}},
            "images": {"nuke-2": {"file": "nuke-2.png", "width": 10, "height": 10}},
            "values": values or {},
            "started": True,
        }
    )
    clock[0] += seconds
    return state


def describe_a_shader_in_the_media_controller():
    def it_fills_in_numbers_vectors_and_live_values():
        actor = Shader("halves", values={"a": 1, "b": [0.5, 1], "c": "{storm.flash}"}).to_data()

        drawn = _state(actor, {"storm": {"flash": "0.75"}}).shaders_on("main")

        expect(drawn[0].values).to_equal((("a", 1.0), ("b", (0.5, 1.0)), ("c", 0.75)))

    def it_leaves_the_shaders_default_for_a_value_that_isnt_a_number_yet():
        actor = Shader("halves", values={"c": "{storm.flash}"}).to_data()

        expect(_state(actor).shaders_on("main")[0].values).to_equal(())

    def it_reads_a_picture_named_by_a_live_value():
        actor = Shader("halves", picture="nuke-{storm.stage}").to_data()

        drawn = _state(actor, {"storm": {"stage": 2}}).shaders_on("main")

        expect(drawn[0].picture).to_equal("nuke-2")

    def it_draws_nothing_while_its_picture_names_no_image():
        actor = Shader("halves", picture="{storm.picture}").to_data()

        expect(_state(actor, {"storm": {"picture": ""}}).shaders_on("main")).to_equal([])

    def it_draws_nothing_for_a_shader_it_doesnt_know():
        expect(_state(Shader("lightning").to_data()).draws("main")).to_equal([])


@pytest.fixture
def window():
    needs_a_screen()
    import pyglet

    window = pyglet.window.Window(200, 100, visible=False)
    yield window
    window.close()


def _drawn(window, tmp_path, source, seconds=0.0, shader=None, brushes=None, **actor):
    """The shader (the halves', with ``actor``'s options, unless it's given) drawn in a scene
    filling the window: its pixels, as (width, height, RGBA bytes). ``brushes``: kept from an
    earlier frame."""
    from vukery.mc.app import draw_scene
    from vukery.mc.paint import Box

    path = tmp_path / "shader.frag"
    path.write_text(source)
    shown = shader or Shader("halves", **actor)
    state = _state(shown.to_data(), seconds=seconds)
    state.shaders = {"halves": {"file": str(path)}}
    state.images = {"nuke-2": {"file": str(_picture(tmp_path)), "width": 4, "height": 4}}
    brushes = brushes or _brushes(window)
    _cleared(window)
    draw_scene(state, "main", Box(0, 0, window.width, window.height), brushes)
    return _read()


def _brushes(window):
    from vukery.mc.app import Brushes, FontBook, ImageBook, pixel_ratio

    return Brushes(FontBook(), ImageBook(), pixel_ratio=pixel_ratio(window))


def _cleared(window):
    """The window, ready to draw on, its whole framebuffer cleared."""
    from pyglet import gl
    from pyglet.math import Mat4

    window.dispatch_events()
    window.switch_to()
    # as a shown window's resize sets them: a hidden window's may not be set yet
    gl.glViewport(0, 0, *window.get_framebuffer_size())
    window.projection = Mat4.orthogonal_projection(0, window.width, 0, window.height, -255, 255)
    window.clear()


def _read():
    """What's drawn: (width, height, RGBA bytes)."""
    import pyglet

    image = pyglet.image.get_buffer_manager().get_color_buffer().get_image_data()
    return image.width, image.height, image.get_data("RGBA", image.width * 4)


def _picture(tmp_path):
    """A picture red over blue: its top half red."""
    from PIL import Image as Picture

    picture = Picture.new("RGBA", (4, 4), (0, 0, 255, 255))
    picture.paste((255, 0, 0, 255), (0, 0, 4, 2))
    path = tmp_path / "nuke-2.png"
    picture.save(path)
    return path


def _pixel(drawn, x, y):
    """The color at a point, in fractions of the window from its bottom left."""
    width, height, data = drawn
    at = (int(y * height) * width + int(x * width)) * 4
    return tuple(data[at : at + 4])


def describe_drawing_a_shader():
    def it_colors_each_pixel_of_its_box_from_the_bottom_left(window, tmp_path):
        drawn = _drawn(window, tmp_path, HALVES)

        expect(_pixel(drawn, 0.25, 0.5)).to_equal((255, 0, 0, 255))
        expect(_pixel(drawn, 0.75, 0.5)).to_equal((0, 255, 0, 255))

    def it_sets_its_own_uniforms_from_its_values(window, tmp_path):
        drawn = _drawn(window, tmp_path, HALVES, values={"brightness": 0.5})

        expect(_pixel(drawn, 0.25, 0.5)[0]).to_be_close_to(127, 1)

    def it_gives_an_actor_without_a_value_the_shaders_own_not_the_last_ones(window, tmp_path):
        dimmed = Shader("halves", values={"brightness": 0.5})
        brushes = _brushes(window)
        _drawn(window, tmp_path, HALVES, shader=dimmed, brushes=brushes)

        drawn = _drawn(window, tmp_path, HALVES, shader=Shader("halves"), brushes=brushes)

        expect(_pixel(drawn, 0.25, 0.5)).to_equal((255, 0, 0, 255))   # its brightness = 1.0

    def it_gives_a_vectors_own_back_whole(window, tmp_path):
        source = """
uniform vec2 tint = vec2(1.0, 0.5);

void mainImage(out vec4 fragColor, in vec2 fragCoord) {
    fragColor = vec4(tint, 0.0, 1.0);
}
"""
        brushes = _brushes(window)
        tinted = Shader("halves", values={"tint": (0.0, 0.0)})
        _drawn(window, tmp_path, source, shader=tinted, brushes=brushes)

        drawn = _drawn(window, tmp_path, source, shader=Shader("halves"), brushes=brushes)

        expect(_pixel(drawn, 0.5, 0.5)[:2]).to_equal((255, 128))

    def it_reads_its_picture_the_right_way_up(window, tmp_path):
        source = """
void mainImage(out vec4 fragColor, in vec2 fragCoord) {
    fragColor = texture(iChannel0, fragCoord / iResolution.xy);
}
"""

        drawn = _drawn(window, tmp_path, source, picture="nuke-2")

        expect(_pixel(drawn, 0.5, 0.75)).to_equal((255, 0, 0, 255))
        expect(_pixel(drawn, 0.5, 0.25)).to_equal((0, 0, 255, 255))

    def it_gives_shadertoys_arrays_and_its_frame(window, tmp_path):
        source = """
void mainImage(out vec4 fragColor, in vec2 fragCoord) {
    float shown = iChannelTime[0] / 2.0;
    float frame = float(iFrame) / 120.0 + iChannelResolution[0].z;
    fragColor = vec4(shown, frame, iDate.x > 2000.0 ? 1.0 : 0.0, 1.0);
}
"""
        drawn = _drawn(window, tmp_path, source, seconds=1.0)     # frame 60, as it's shown

        expect(_pixel(drawn, 0.5, 0.5)).to_equal((128, 128, 255, 255))

    def it_runs_a_shadertoy_shader_that_declares_its_uniforms_itself(window, tmp_path):
        source = f"#version 300 es\nuniform vec3 iResolution;\nuniform float iTime;\n{HALVES}"

        drawn = _drawn(window, tmp_path, source)

        expect(_pixel(drawn, 0.75, 0.5)).to_equal((0, 255, 0, 255))

    def it_says_a_value_a_uniform_cant_take_and_draws_the_rest(window, tmp_path, caplog):
        with caplog.at_level(logging.WARNING):
            drawn = _drawn(window, tmp_path, HALVES, values={"brightness": [0.5, 0.5]})

        expect(caplog.text).to_contain("brightness can't be set")
        expect(_pixel(drawn, 0.25, 0.5)).to_equal((255, 0, 0, 255))     # its default, 1.0

    def it_keeps_its_quad_from_frame_to_frame_and_moves_it(window, tmp_path):
        whole = Shader("halves")
        left_half = Shader("halves", x=0.25, width=0.5)
        brushes = _brushes(window)

        for shader in (whole, whole, left_half):
            drawn = _drawn(window, tmp_path, HALVES, shader=shader, brushes=brushes)

        expect(_pixel(drawn, 0.3, 0.5)).to_equal((0, 255, 0, 255))   # its right half, now
        expect(_pixel(drawn, 0.75, 0.5)).to_equal((0, 0, 0, 255))    # where it was: the black

    def it_draws_nothing_for_a_shader_the_machine_hasnt_got(window, caplog):
        from vukery.mc.paint import Box
        from vukery.mc.shading import ShaderBook

        lightning = DrawShader("lightning", 0.5, 0.5, 1.0, 1.0, 0.0)

        with caplog.at_level(logging.WARNING):
            ShaderBook().draw({}, lightning, Box(0, 0, 1, 1), None)

        expect(caplog.text).to_contain("Shader 'lightning' isn't in assets/shaders/")

    def it_says_why_a_shader_didnt_compile_and_draws_nothing(window, tmp_path, caplog):
        broken = "void mainImage(out vec4 fragColor, in vec2 fragCoord) { fragColor = nope; }"

        with caplog.at_level(logging.ERROR):
            drawn = _drawn(window, tmp_path, broken)

        expect(caplog.text).to_contain("Shader 'halves'")
        expect(caplog.text).to_contain("didn't compile")
        expect(_pixel(drawn, 0.5, 0.5)).to_equal((0, 0, 0, 255))     # only the scene's black


def describe_its_draw_item():
    def it_is_placed_as_a_picture_is():
        drawn = DrawShader("halves", 0.5, 0.5, 1.0, 1.0, 0.0)

        expect((drawn.picture, drawn.values, drawn.opacity)).to_equal((None, (), 1.0))


PORTED = Path(__file__).parent / "shaders"     # Fallout's two Godot shaders, ported


def describe_shaders_ported_from_godot():
    def it_draws_the_radstorm_in_the_sky_and_not_down_by_the_horizon(window, tmp_path):
        source = (PORTED / "radstorm_sky.frag").read_text()

        drawn = _drawn(window, tmp_path, source, seconds=2.0)

        sky, horizon = _pixel(drawn, 0.5, 0.9), _pixel(drawn, 0.5, 0.1)
        expect(sky[1]).to_be_greater_than(sky[0])           # toxic green, over the black
        expect(sky[1]).to_be_greater_than(10)
        expect(horizon).to_equal((0, 0, 0, 255))            # only the scene's black

    def it_lights_the_clouds_up_with_a_flash(window, tmp_path):
        source = (PORTED / "radstorm_sky.frag").read_text()

        calm = _pixel(_drawn(window, tmp_path, source, seconds=2.0), 0.5, 0.9)
        lit = _drawn(window, tmp_path, source, seconds=2.0, values={"flash": 1.0})

        expect(_pixel(lit, 0.5, 0.9)[1]).to_be_greater_than(calm[1] + 40)

    def it_reads_the_nukes_picture_the_right_way_up(window, tmp_path):
        source = (PORTED / "nuke_burn.frag").read_text()

        drawn = _drawn(window, tmp_path, source, picture="nuke-2")

        top, bottom = _pixel(drawn, 0.5, 0.75), _pixel(drawn, 0.5, 0.25)
        expect(top[0]).to_be_greater_than(200)                 # the red half, glowing
        expect(bottom[2]).to_be_greater_than(200)              # the blue half
