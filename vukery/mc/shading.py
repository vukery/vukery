"""Shaders on the displays: a scene's ``Shader`` actors, drawn by the graphics card.

A shader is a GLSL file in ``assets/shaders/``, written as Shadertoy's are: a ``mainImage``
function that colors each pixel of its box::

    void mainImage(out vec4 fragColor, in vec2 fragCoord) {
        // 0 to 1 across its box, from the bottom left
        vec2 uv = fragCoord / iResolution.xy;
        fragColor = vec4(uv, 0.5 + 0.5 * sin(iTime), 1.0);
    }

Each file is wrapped in Shadertoy's uniforms (``iResolution``, ``iTime``, ``iTimeDelta``,
``iFrameRate``, ``iFrame``, ``iChannelTime``, ``iChannelResolution``, ``iMouse``, ``iDate``,
``iSampleRate``, ``iChannel0`` to ``iChannel3``), so a Shadertoy shader runs as it is; one that
declares them itself has those lines left out. ``iChannel0`` is the actor's ``picture``, the others
are empty, and ``iMouse`` is always 0. Its own uniforms are set from the actor's ``values``; one the
shader doesn't use is left out (the graphics card drops it), and one the actor doesn't give is the
shader's own (``uniform float brightness = 1.0;``, or 0), not what another actor drawn with the
same shader gave it. Its color's alpha is how solid it
is, times the actor's opacity.

A shader that doesn't compile is logged once, with what the graphics card said, and isn't drawn:
the display goes on.
"""

from __future__ import annotations

import datetime
import re
from pathlib import Path
from typing import TYPE_CHECKING, Any, cast

from vukery.core.log import get_logger

if TYPE_CHECKING:
    from vukery.mc.paint import Box
    from vukery.mc.state import DrawShader

log = get_logger("mc.shaders")

FRAME_RATE = 60.0               # what iFrameRate says, and iFrame counts in
SAMPLE_RATE = 44100.0

SHADERTOYS = (
    ("vec3", "iResolution"),
    ("float", "iTime"),
    ("float", "iTimeDelta"),
    ("float", "iFrameRate"),
    ("int", "iFrame"),
    ("float", "iChannelTime[4]"),
    ("vec3", "iChannelResolution[4]"),
    ("vec4", "iMouse"),
    ("vec4", "iDate"),
    ("float", "iSampleRate"),
    ("sampler2D", "iChannel0"),
    ("sampler2D", "iChannel1"),
    ("sampler2D", "iChannel2"),
    ("sampler2D", "iChannel3"),
)
NAMES = "|".join(name.split("[")[0] for _, name in SHADERTOYS)
GIVEN = {*NAMES.split("|"), "vukery_opacity"}   # every frame: the rest are the shader's own
# a line of the shader's own that declares one of Shadertoy's (an export that includes them)
DECLARED = re.compile(rf"^\s*uniform\s+\w+\s+({NAMES})\b[^;]*;\s*$", re.MULTILINE)
VERSION = re.compile(r"^\s*#version\b.*$", re.MULTILINE)

VERTEX = """#version 330 core
in vec2 position;
in vec2 vukery_corner;
out vec2 vukery_uv;

uniform WindowBlock
{
    mat4 projection;
    mat4 view;
} window;

void main()
{
    gl_Position = window.projection * window.view * vec4(position, 0.0, 1.0);
    vukery_uv = vukery_corner;
}
"""

FRAGMENT = """#version 330 core
in vec2 vukery_uv;
out vec4 vukery_color;
uniform float vukery_opacity;
{uniforms}
#line 1
{source}

void main()
{{
    vec4 color = vec4(0.0, 0.0, 0.0, 1.0);
    mainImage(color, vukery_uv * iResolution.xy);
    vukery_color = vec4(color.rgb, clamp(color.a, 0.0, 1.0) * vukery_opacity);
}}
"""

CORNERS = (0.0, 0.0, 1.0, 0.0, 1.0, 1.0, 0.0, 0.0, 1.0, 1.0, 0.0, 1.0)   # two triangles


def fragment(source: str) -> str:
    """A shader's file, as the graphics card is given it: in Shadertoy's uniforms."""
    own = VERSION.sub("", DECLARED.sub("", source))
    uniforms = "\n".join(f"uniform {kind} {name};" for kind, name in SHADERTOYS)
    return FRAGMENT.format(uniforms=uniforms, source=own)


class ShaderBook:
    """The machine's shaders, compiled the first time each is shown, and each one's quad on each
    display (a window's own can't be drawn in another). One that doesn't compile is None."""

    def __init__(self) -> None:
        self._programs: dict[str, Any] = {}
        self._own: dict[str, dict[str, Any]] = {}
        self._quads: dict[tuple[str, str, int], Any] = {}
        self._used: dict[tuple[str, str], int] = {}
        self._display, self._pixel_ratio = "", 1.0

    def start(self, display: str, pixel_ratio: float) -> None:
        """A new frame on ``display``, with framebuffer pixels per window unit."""
        self._display, self._pixel_ratio = display, pixel_ratio
        for key in [key for key in self._used if key[0] == display]:
            del self._used[key]

    def draw(self, files: dict[str, Any], item: DrawShader, box: Box, picture: Any) -> None:
        """The shader, filling ``box`` (window units), with ``picture`` as ``iChannel0``."""
        program = self._program(files, item.shader)
        if program is None:
            return

        quad = self._quad(program, item.shader, box)
        size = (box.width * self._pixel_ratio, box.height * self._pixel_ratio, 1.0)
        _blending()
        program.use()
        try:
            _draw(program, quad, self._own[item.shader] | _uniforms(item, size, picture), picture)
        finally:
            program.stop()

    def _program(self, files: dict[str, Any], name: str) -> Any:
        if name not in self._programs:
            program = _compiled(name, files.get(name))
            self._programs[name] = program
            self._own[name] = _own(program) if program is not None else {}
        return self._programs[name]

    def _quad(self, program: Any, name: str, box: Box) -> Any:
        """The kept quad for this shader's next actor on the display, moved to ``box``."""
        display = self._display
        number = self._used.get((display, name), 0)
        self._used[display, name] = number + 1
        key = (display, name, number)
        corners = _corners(box)
        if key not in self._quads:
            self._quads[key] = program.vertex_list(
                6,
                _triangles(),
                position=("f", corners),
                vukery_corner=("f", CORNERS),
            )
        elif tuple(self._quads[key].position) != corners:
            self._quads[key].position[:] = corners
        return self._quads[key]


def _compiled(name: str, known: Any) -> Any:
    """The shader's program, or None (logged) if its file can't be read or doesn't compile."""
    from pyglet.graphics.shader import Shader, ShaderException, ShaderProgram

    if not known:
        log.warning("Shader %r isn't in assets/shaders/", name)
        return None
    try:
        source = Path(str(known["file"])).read_text()
        return ShaderProgram(Shader(VERTEX, "vertex"), Shader(fragment(source), "fragment"))
    except (OSError, ShaderException) as e:
        log.error("Shader %r (%s) didn't compile, so it isn't drawn: %s", name, known["file"], e)
        return None


def _own(program: Any) -> dict[str, Any]:
    """The shader's own uniforms (not arrays), as it starts them: it keeps the last values it was
    given, so each actor without one is given these again."""
    own = {
        name: program[name]
        for name, uniform in program.uniforms.items()
        if name not in GIVEN and uniform["size"] == 1
    }
    # a vector reads back as a list, which would be taken for an array
    return {name: _whole(value) for name, value in own.items()}


def _whole(value: Any) -> Any:
    return tuple(cast(list[Any], value)) if isinstance(value, list) else value


def _draw(program: Any, quad: Any, uniforms: dict[str, Any], picture: Any) -> None:
    """The quad, with the shader's uniforms set (each only if the shader uses it) and its
    picture bound."""
    for name, value in uniforms.items():
        _set(program, name, value)
    _bind(picture)
    quad.draw(_triangles())


def _uniforms(item: DrawShader, size: tuple[float, ...], picture: Any) -> dict[str, Any]:
    """Shadertoy's, then the actor's own. ``size``: its box's, in the framebuffer's pixels."""
    now = datetime.datetime.now()
    seconds = now.hour * 3600 + now.minute * 60 + now.second + now.microsecond / 1e6
    channel = (float(picture.width), float(picture.height), 1.0) if picture else (0.0, 0.0, 0.0)
    return {
        "iResolution": size,
        "iTime": item.seconds,
        "iTimeDelta": 1 / FRAME_RATE,
        "iFrameRate": FRAME_RATE,
        "iFrame": int(item.seconds * FRAME_RATE),
        "iChannelTime": [item.seconds, 0.0, 0.0, 0.0],            # a list: a GLSL array
        "iChannelResolution": [channel, *[(0.0, 0.0, 0.0)] * 3],
        "iMouse": (0.0, 0.0, 0.0, 0.0),
        "iDate": (float(now.year), float(now.month - 1), float(now.day), seconds),
        "iSampleRate": SAMPLE_RATE,
        "iChannel0": 0,
        "vukery_opacity": item.opacity,
        **dict(item.values),
    }


def _set(program: Any, name: str, value: Any) -> None:
    """A uniform, if the shader uses it; an array (a list) cut to as much of it as it uses."""
    if name not in program.uniforms:
        return             # not in the shader, or not used: the graphics card dropped it
    if isinstance(value, list):
        used = cast(list[Any], value)[: program.uniforms[name]["size"]]
        value = used[0] if len(used) == 1 else used
    try:
        program[name] = value
    except Exception as e:  # noqa: BLE001  pyglet's errors for a value that doesn't fit
        log.warning("Shader uniform %s can't be set to %r: %s", name, value, e)


def _bind(picture: Any) -> None:
    """``picture`` on the texture unit ``iChannel0`` reads (none: nothing there)."""
    from pyglet import gl as typed

    gl = cast(Any, typed)            # glBindTexture has no types in pyglet

    gl.glActiveTexture(gl.GL_TEXTURE0)
    if picture is None:
        gl.glBindTexture(gl.GL_TEXTURE_2D, 0)
        return
    texture = picture.get_texture()
    gl.glBindTexture(texture.target, texture.id)


def _blending() -> None:
    """Drawn over what's under it, as solid as its alpha says (pyglet's own drawing sets this for
    each of its groups; a shader is drawn on its own)."""
    from pyglet import gl

    gl.glEnable(gl.GL_BLEND)
    gl.glBlendFunc(gl.GL_SRC_ALPHA, gl.GL_ONE_MINUS_SRC_ALPHA)


def _corners(box: Box) -> tuple[float, ...]:
    left, bottom = box.x - box.width / 2, box.y - box.height / 2
    right, top = left + box.width, bottom + box.height
    return (left, bottom, right, bottom, right, top, left, bottom, right, top, left, top)


def _triangles() -> int:
    from pyglet import gl

    return gl.GL_TRIANGLES
