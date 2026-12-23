"""vuk what weighs: about how much memory a game takes on vukery-os, what computer that wants, and
what would make it lighter. ``vuk what weighs --trim`` makes it so.

The game's own part is from its assets, held as the media controller holds them:

- A picture, decoded (four bytes a pixel), twice: pyglet keeps it, and the graphics, which share
  the computer's memory, have it as a texture.
- A sound, decoded (``vukery.mc.decode``'s 16-bit stereo), but music: a file over
  ``STREAM_BYTES`` streams, as does a track's with ``is_preloaded: false`` until it's played.
- A video, its ``ffmpeg`` (each is opened ahead of its showing, so always there), with its
  decoding at the video's own size, and the pictures read ahead at the size it's drawn.

The rest is the same for every game: measured on Grand Prix, vukery-os on a Celeron N3350.

A picture bigger than the largest display (twice its size, for one that ``is_hidpi``) is only
drawn smaller: at that size it's as sharp, and lighter. So is a video.
"""

import subprocess
from collections.abc import Iterable
from dataclasses import dataclass
from pathlib import Path

from vukery.core.assets import ARTWORK
from vukery.core.config import GameConfig, load_game_config
from vukery.mc import decode
from vukery.mc.audio import STREAM_BYTES
from vukery.mc.video import AHEAD
from vukery.media import images, videos
from vukery.media.server import DisplayConfig
from vukery.media.sounds import Sounds, Track

MB = 1024 * 1024
GB = 1024 * MB
# measured on Grand Prix, December 2026
SYSTEM = 255 * MB  # Linux, vukery-os's services, and the kernel's own
X = 86 * MB  # the X server the displays are drawn in
UV = 42 * MB  # uv run, waiting on the game: vukery-os's session starts it so
ENGINE = 43 * MB  # vuk us, the machine
SCREEN = 140 * MB  # the media controller's Python, pyglet and fonts, before any asset
FFMPEG = 20 * MB  # a video's ffmpeg, before its pictures
FFMPEG_PIXEL = 100  # bytes for each pixel of the video's own size: its decoding
PICTURE = 4 * 2  # bytes a pixel: decoded, and a texture
VIDEO_PIXEL = 3  # the pictures read ahead are RGB
HIDPI = 2  # a HiDPI display's pixels, along each side, for each of its own
MEMORY = (1, 2, 4, 8)  # GB: what computers come with
ROOM = 0.75  # of it, to be comfortable: the rest for the kernel's caches, and luck
SHOWN = 5  # the biggest few of each

Size = tuple[int, int]  # pixels across, and up


@dataclass(frozen=True)
class Part:
    """Something that takes memory: ``size`` bytes."""

    name: str
    size: int
    says: str = ""


@dataclass(frozen=True)
class Lighter:
    """A picture or video bigger than it's drawn: ``now`` pixels, ``to`` at the largest display."""

    path: Path
    now: Size
    to: Size
    saves: int

    @property
    def is_video(self) -> bool:
        return self.path.suffix.lower() in videos.VIDEO_FILES


@dataclass(frozen=True)
class Weight:
    parts: list[Part]
    lighter: list[Lighter]
    sounds: list[tuple[int, str]]  # the biggest, decoded: (bytes, file)

    @property
    def total(self) -> int:
        return sum(part.size for part in self.parts)


def largest_display(config: GameConfig) -> Size:
    """The most pixels across and up any display has: twice its size, if it ``is_hidpi``."""
    displays = [
        DisplayConfig.from_yaml(name, entry or {})
        for name, entry in config.section("displays").items()
    ] or [DisplayConfig("main")]
    sides = [
        (
            display.width * (HIDPI if display.is_hidpi else 1),
            display.height * (HIDPI if display.is_hidpi else 1),
        )
        for display in displays
    ]
    return max(width for width, _ in sides), max(height for _, height in sides)


def fit(size: Size, most: Size, even: bool = False) -> Size:
    """``size`` made no bigger than ``most``, the same shape: even sides for a video's codec."""
    scale = min(1.0, most[0] / size[0], most[1] / size[1])
    if scale == 1.0:
        return size

    step = 2 if even else 1
    width, height = (max(step, round(side * scale / step) * step) for side in size)
    return width, height


def weigh(game_dir: Path, is_trimming: bool = False) -> Weight:
    """What a game takes on vukery-os, and what's bigger than it's drawn: trimmed first, if
    ``is_trimming``, so it's what's left."""
    weight = _weigh(game_dir)
    if not is_trimming or not weight.lighter:
        return weight

    trim(weight.lighter)
    return _weigh(game_dir)


def _weigh(game_dir: Path) -> Weight:
    config = load_game_config(game_dir, "production")
    most = largest_display(config)
    pictures, lighter = _pictures(game_dir, most)
    shown, lighter_videos = _videos(game_dir, most)
    sounds, biggest = _sounds(game_dir, config)
    parts = [
        Part("the system", SYSTEM + X + UV, "Linux and vukery-os, X, and uv run"),
        Part("the machine", ENGINE, "vuk us"),
        Part("the screen", SCREEN, "the media controller: Python, pyglet and the fonts"),
        pictures,
        sounds,
        shown,
    ]
    return Weight(parts, lighter + lighter_videos, biggest)


def _pictures(game_dir: Path, most: Size) -> tuple[Part, list[Lighter]]:
    size, lighter = 0, list[Lighter]()
    found = [path for name, path in images.machine_images(game_dir).items() if name not in ARTWORK]
    for path in found:
        if (pixels := images.size(path)) is None:
            continue
        size += _pixels(pixels) * PICTURE
        if (to := fit(pixels, most)) != pixels:
            lighter.append(Lighter(path, pixels, to, (_pixels(pixels) - _pixels(to)) * PICTURE))
    says = "decoded, and on the graphics card"
    return Part(f"pictures ({len(found)})", size, says), lighter


def _videos(game_dir: Path, most: Size) -> tuple[Part, list[Lighter]]:
    size, lighter = 0, list[Lighter]()
    found = videos.machine_videos(game_dir).values()
    for path in found:
        if (pixels := videos.size(path)) is None:
            continue
        size += _video(pixels, fit(pixels, most))
        if (to := fit(pixels, most, even=True)) != pixels:
            lighter.append(Lighter(path, pixels, to, _video(pixels, to) - _video(to, to)))
    return Part(f"videos ({len(found)})", size, "each its ffmpeg, opened ahead"), lighter


def _video(pixels: Size, drawn: Size) -> int:
    return FFMPEG + _pixels(pixels) * FFMPEG_PIXEL + AHEAD * _pixels(drawn) * VIDEO_PIXEL


def _pixels(size: Size) -> int:
    return size[0] * size[1]


def _sounds(game_dir: Path, config: GameConfig) -> tuple[Part, list[tuple[int, str]]]:
    """The sounds held decoded, and the biggest of them."""
    loaded = Sounds.load(
        game_dir,
        config.section("sound_system"),
        config.section("sounds"),
        config.section("sound_pools"),
    )
    files = {sound.file: loaded.tracks.get(sound.track) for sound in loaded.sounds.values()}
    held = sorted(
        ((_decoded(file), file) for file, track in files.items() if _is_held(file, track)),
        reverse=True,
    )
    streams = len(files) - len(held)
    says = f"decoded; {streams} more stream" if streams else "decoded"
    return Part(f"sounds ({len(held)})", sum(size for size, _ in held), says), held[:SHOWN]


def _is_held(file: str, track: Track | None) -> bool:
    is_preloaded = track is None or track.is_preloaded
    return is_preloaded and Path(file).stat().st_size <= STREAM_BYTES


def _decoded(file: str) -> int:
    return round((decode.duration(file) or 0) * decode.BYTES_PER_SECOND)


def computer(total: int) -> int | None:
    """The least memory a computer can come with for this, comfortably."""
    return next((gb for gb in MEMORY if total <= gb * GB * ROOM), None)


def trim(lighter: Iterable[Lighter]) -> None:
    """Make each picture or video the size it's drawn at, in its place."""
    for each in lighter:
        if each.is_video:
            _trim_video(each)
        else:
            _trim_picture(each)


def _trim_picture(each: Lighter) -> None:
    from PIL import Image

    with Image.open(each.path) as picture:
        smaller = picture.resize(each.to, Image.Resampling.LANCZOS)  # pyright: ignore[reportUnknownMemberType]
    smaller.save(each.path, optimize=True, quality=90)


def _trim_video(each: Lighter) -> None:
    """Encoded again at its new size, as H.264: the sound as it was."""
    trimmed = each.path.with_name(f"{each.path.stem}.trimming{each.path.suffix}")
    width, height = each.to
    subprocess.run(
        [
            decode.ffmpeg_command(),
            "-v",
            "error",
            "-y",
            "-i",
            str(each.path),
            "-vf",
            f"scale={width}:{height}",
            "-c:v",
            "libx264",
            "-crf",
            "18",
            "-preset",
            "slow",
            "-pix_fmt",
            "yuv420p",
            "-c:a",
            "copy",
            "-movflags",
            "+faststart",
            str(trimmed),
        ],
        check=True,
    )
    trimmed.replace(each.path)


def report(weight: Weight, name: str) -> str:
    """What it weighs, part by part; the computer it wants; and what would make it lighter."""
    lines = [f"On vukery-os, {name} takes about {_mb(weight.total)}:", ""]
    lines += [f"  {part.name:<16}{_mb(part.size):>8}   {part.says}" for part in weight.parts]
    lines += ["", _wants(weight.total), ""]
    lines += [f"The biggest sounds, decoded ({_mb(decode.BYTES_PER_SECOND * 60)} a minute):"]
    lines += [f"  {_mb(size):>8}  {Path(file).name}" for size, file in weight.sounds]
    return "\n".join([*lines, "", *_lighter(weight.lighter)])


def _wants(total: int) -> str:
    gb = computer(total)
    if gb is None:
        return f"More than {MEMORY[-1]} GB: that's more than vukery-os's computers come with."
    return f"A computer with {gb} GB holds it comfortably ({ROOM:.0%} of it at most)."


def _lighter(lighter: list[Lighter]) -> list[str]:
    if not lighter:
        return ["Every picture and video is the size it's drawn at, or smaller."]
    saves = sum(each.saves for each in lighter)
    lines = [f"Bigger than they're drawn: at the largest display's size, {_mb(saves)} less."]
    for each in sorted(lighter, key=lambda each: -each.saves):
        now, to = (f"{width}x{height}" for width, height in (each.now, each.to))
        lines.append(f"  {_mb(each.saves):>8}  {each.path.name} {now} → {to}")
    return [*lines, "", "vuk what weighs --trim makes them so (git has the originals)."]


def _mb(size: float) -> str:
    return f"{size / MB:,.0f} MB"
