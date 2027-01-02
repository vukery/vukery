"""The ``vuk`` command.

Commands mirror MPF's CLI where there's an equivalent (see each command's help),
with one verb per concept and options instead of combined command names.
"""

import argparse
import asyncio
import os
import platform
import shutil
import signal
import subprocess
import sys
from collections.abc import Callable, Sequence
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

from vukery import __version__

ENVIRONMENTS = ("development", "test", "production")
DEFAULT_ENVIRONMENT = "development"


def _parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="vuk",
        description=(
            "vukery: a very opinionated pinball framework based on the Mission Pinball Framework."
        ),
        epilog=(
            "Environment variables: VUK_ENV picks the environment (development, test or "
            "production; default development; vuk you always uses test). VUK_LOG sets one log "
            "level for everything (debug, info, warning or error); per-component levels go in "
            "the logging: config."
        ),
    )
    parser.add_argument("--version", action="version", version=f"vukery {__version__}")
    parser.add_argument(
        "-C",
        dest="game_dir",
        metavar="DIR",
        default=".",
        help="the game folder (default: the current folder)",
    )
    commands = parser.add_subparsers(dest="command", metavar="COMMAND")
    for add in (
        _add_it,
        _add_runs,
        _add_service,
        _add_into,
        _add_over,
        _add_out,
        _add_tools,
        _add_what,
        _add_you,
    ):
        add(commands)
    return parser


def _add_it(commands: Any) -> None:
    """vuk it: a new machine folder, or one tidied."""
    it = commands.add_parser(
        "it",
        help="create a new machine folder, ready to play and test (MPF: mpf create_config)",
    )
    it.add_argument(
        "name",
        nargs="?",
        help="the folder to create; its name is the machine's name, e.g. combat "
        "(asked for if left out)",
    )
    it.add_argument(
        "--organize",
        action="store_true",
        help="in a machine folder: put each config section in its own file, by convention "
        "(switches.yaml, lights.yaml, coils.yaml…), keeping comments",
    )
    it.add_argument(
        "--font",
        metavar="NAME",
        help="make NAME every text's font (media: font:), one vuk what fonts lists: a new "
        "machine's, with its name, or this one's",
    )


def _add_runs(commands: Any) -> None:
    """vuk us and vuk me: the game, on a machine or here."""
    us = commands.add_parser(
        "us",
        help="run the game, displays full screen, no dashboard: how a machine runs (MPF: mpf both)",
    )
    me = commands.add_parser(
        "me",
        help="run the game with the vuk me dashboard, to play it on "
        "your computer (MPF: mpf both plus mpf monitor)",
    )
    for run in (us, me):
        run.add_argument("--hardware", action="store_true", help="use real hardware in development")
        run.add_argument(
            "--preload",
            action="store_true",
            help="load every asset at startup (MPF: -f)",
        )
        run.add_argument("--log-dir", default="log", help="where log files go (default: log/)")
    me.add_argument(
        "--from",
        dest="machine",
        metavar="ADDRESS",
        nargs="?",
        const="",
        help="watch a machine that's running instead, over ssh (default: the game folder's "
        "name, .local): its switches, coils, lights, modes and displays",
    )


def _add_service(commands: Any) -> None:
    """vuk up and vuk down, vuk on and vuk off: the game as a service."""
    up = commands.add_parser(
        "up",
        help="set a Linux machine up to run the game at boot, and again if it stops, and start it"
        " (sudo; vukery-os does it itself)",
    )
    up.add_argument(
        "--print",
        dest="show",
        action="store_true",
        help="show the service and udev files, install nothing",
    )
    commands.add_parser("down", help="take away the service, and all vuk up set up (sudo)")
    on = commands.add_parser(
        "on",
        help="start the game's service; with the game running, restart just the game",
    )
    on.add_argument("--status", action="store_true", help="is it running?")
    commands.add_parser("off", help="stop the game (it starts again at boot, or with vuk on)")


def _add_into(commands: Any) -> None:
    """vuk in: the game, to a machine being installed."""
    into = commands.add_parser(
        "in",
        help="send the game to a machine vukery-os is installing, with the code on its screen",
    )
    into.add_argument("code", help="the pairing code on the installer's screen (4821-7730-a3f9)")
    into.add_argument(
        "address",
        nargs="?",
        help="the installer's address, if vukery-installer.local isn't found",
    )


def _add_over(commands: Any) -> None:
    """vuk over: a recorded game, played again."""
    over = commands.add_parser(
        "over",
        help="a game the machine recorded, played again here (its newest, by default)",
    )
    over.add_argument(
        "recording",
        nargs="?",
        help="one of the machine's recordings (2026-12-18-183345), or a .jsonl file here",
    )
    over.add_argument(
        "--from",
        dest="machine",
        metavar="ADDRESS",
        help="the machine (default: the game folder's name, .local)",
    )
    over.add_argument("--list", action="store_true", help="list the machine's recordings")
    over.add_argument(
        "--logs",
        action="store_true",
        help="also pull the machine's log for the game's time span",
    )


def _add_out(commands: Any) -> None:
    """vuk out and vuk playground: a table's maps, from its design, and the design edited."""
    commands.add_parser(
        "out",
        help="draw the table's maps, for balls in vuk me, from its design "
        "(assets/table/design.yaml)",
    )
    commands.add_parser(
        "playground",
        help="design the table in 3D, in vukery-pg's editor (installed beside vukery)",
    )


def _add_tools(commands: Any) -> None:
    """vuk update, with and around: a running game, and its hardware."""
    commands.add_parser(
        "update",
        help="bring a game from git up to its newest release (or main's tip, with no releases)",
    )
    prompt = commands.add_parser(
        "with",
        help="a Python prompt in the running game, or a script run in it (MPF: mpf service)",
    )
    prompt.add_argument("file", nargs="?", help="a Python file to run in the game, not a prompt")

    hardware = commands.add_parser(
        "around",
        help="poke around the hardware directly (MPF: mpf hardware)",
    )
    hardware.add_argument(
        "action",
        choices=("scan", "switches", "lights", "coil"),
        help="scan: boards and firmware; switches: live switch states; "
        "lights: walk every LED; coil: pulse one coil (asks first)",
    )
    hardware.add_argument("name", nargs="?", help="the coil to pulse (for: coil)")


def _add_what(commands: Any) -> None:
    """vuk what and vuk knows: what's here, and how it's wired."""
    what = commands.add_parser(
        "what",
        help="what's here? the setup: versions, where vukery is from, pyglet, "
        "FFmpeg, fonts and screens (MPF: mpf diagnosis)",
    )
    what.add_argument(
        "topic",
        nargs="?",
        choices=("docs", "fonts", "screens", "audits", "smells", "survives", "weighs"),
        help="docs: where this vukery's own docs and examples are, for the version the game has; "
        "fonts: every font a text can use, to copy into a config or scene; "
        "screens: the monitors, for a display's screen:; "
        "audits: what the auditor counted (data/audits.yaml), and switches that seem broken; "
        "smells: what's drifting in the game's code (unused, misspelled, copied, too big); "
        "survives: each function in modes/ broken in turn, and the ones no spec notices; "
        "weighs: about how much memory the game takes on vukery-os, and what would lighten it",
    )
    what.add_argument(
        "under",
        nargs="?",
        default="",
        help="survives: only what's in files under this path (modes/pit)",
    )
    what.add_argument(
        "--strict",
        dest="is_strict",
        action="store_true",
        help="smells: fail when a class, function or list of parameters is past Sandi Metz's "
        "rules and doesn't say why (# smells fine), as in CI",
    )
    what.add_argument(
        "--trim",
        action="store_true",
        help="weighs: make each picture and video no bigger than it's drawn, in its place",
    )
    commands.add_parser(
        "knows",
        help="how it's wired: FAST wiring instructions for the config (MPF: mpf wire)",
    )


def _add_you(commands: Any) -> None:
    """vuk you, this and that: specs, and what's generated."""
    you = commands.add_parser(
        "you",
        help="run the specs, in the test environment, with coverage (MPF: mpf test)",
    )
    you.add_argument(
        "--entirely",
        action="store_true",
        help=(
            "then run every spec that leaves picks to chance once for each outcome, to find the "
            "ones that can fail (without it, only flaky specs are)"
        ),
    )
    you.add_argument(
        "pytest_args",
        nargs=argparse.REMAINDER,
        help="passed to pytest, e.g. -k scoring",
    )

    generate = commands.add_parser(
        "this",
        help="add a mode, show or scene to a game (MPF: mpf create_config)",
    )
    generate.add_argument("kind", choices=("mode", "show", "scene"))
    generate.add_argument("name")

    commands.add_parser("that", help="typed stubs from the machine config")


def installed_from() -> str:
    """Where this vukery came from: git (and the commit), a folder (editable or not), or a
    package index."""
    from importlib.metadata import PackageNotFoundError, distribution

    try:
        direct = distribution("vukery").read_text("direct_url.json")
    except PackageNotFoundError:
        return "a source folder, not installed"
    return _direct_url(direct) if direct else "a package index"


def _direct_url(direct: str) -> str:
    """Where pip or uv says vukery was installed from (its ``direct_url.json``)."""
    import json

    info = json.loads(direct)
    url = str(info.get("url", "")).removeprefix("file://")
    match info:
        case {"vcs_info": {"commit_id": str() as commit}}:
            return f"git {url} at {commit[:7]}"
        case {"dir_info": {"editable": True}}:
            return f"{url} (editable: it runs that folder's code)"
        case _:
            return url


def _what(game_dir: Path) -> int:
    print(f"vukery {__version__}, from {installed_from()}")
    print(f"Python {platform.python_version()} ({sys.executable})")
    print(f"Platform {platform.platform()}")
    print(_fonts_line(game_dir))
    _print_media()
    return 0


def _fonts_line(game_dir: Path) -> str:
    from vukery.media import fonts

    own = len(fonts.machine_fonts(game_dir))
    return (
        f"Fonts: {len(fonts.system_fonts())} on this computer"
        + (f", {own} in assets/fonts/" if own else "")
        + " (vuk what fonts lists them)"
    )


FFMPEG_MISSING = (
    "ffmpeg command: not found. Only .wav sounds will play, and no videos "
    "(macOS: brew install ffmpeg; Debian: apt install ffmpeg)"
)


def _print_media() -> None:
    """pyglet, and the ffmpeg command, if pyglet's there."""
    try:
        import pyglet
    except ImportError:
        print("pyglet: not installed (displays and vuk me need it): install vukery again")
        return
    print(f"pyglet {pyglet.version}")
    command = shutil.which("ffmpeg")
    found = f"ffmpeg command: {command} (decodes videos, and sounds other than .wav)"
    print(found if command else FFMPEG_MISSING)


def _what_docs() -> int:
    """vuk what docs: where this vukery's docs and examples are."""
    from vukery import own_docs

    print(own_docs.report())
    return 0


def _what_fonts(game_dir: Path) -> int:
    """vuk what fonts: the names a text's font can be, one a line, ready to copy."""
    from vukery.media import fonts

    _print_machine_fonts(game_dir)
    found = fonts.system_fonts()
    print(f"Fonts on this computer ({len(found)}):\n")
    for name in found:
        print(name)
    print(
        "\nUse a name as media: font: (every text), a mode's font = \"...\" "
        'or Text(..., font="...").'
    )
    return 0


def _print_machine_fonts(game_dir: Path) -> None:
    from vukery.media import fonts

    if own := fonts.machine_fonts(game_dir):
        print("This machine's fonts (assets/fonts/, by file name):\n")
        for name, path in own.items():
            print(f"{name}    ({' / '.join(fonts.families(path)) or 'unreadable'})")
        print()


def _what_smells(game_dir: Path, is_strict: bool) -> int:
    """vuk what smells: what to look at before committing. It's advice, so it doesn't fail, but
    with ``--strict`` (for CI) on something past Sandi Metz's rules that doesn't say why."""
    from vukery.core.errors import ConfigError
    from vukery.smells import report, smells

    try:
        found = smells(game_dir)
    except (ConfigError, SyntaxError) as error:
        print(f"vuk what smells: {error}", file=sys.stderr)
        return 1
    print(report(found))
    return _too_big(found) if is_strict else 0


def _too_big(found: list[Any]) -> int:
    """--strict: 1 if any of them is past Sandi Metz's rules."""
    from vukery.smells import past_the_rules

    if not (count := len(past_the_rules(found))):
        return 0
    things = "thing is" if count == 1 else "things are"
    print(
        f"vuk what smells --strict: {count} {things} past Sandi Metz's rules. Make it smaller, or "
        "say why it's fine on its line: # smells fine: ...",
        file=sys.stderr,
    )
    return 1


def _what_survives(game_dir: Path, under: str) -> int:
    """vuk what survives: each function in modes/ broken in turn, and the ones no spec notices.
    Advice, so it never fails for what it finds."""
    import importlib.util

    from vukery.survives import report, survives

    if not (game_dir / "modes").is_dir():
        print(f"vuk what survives: {game_dir.resolve()} has no modes/", file=sys.stderr)
        return 1
    if importlib.util.find_spec("pytest_cov") is None:
        print("vuk what survives: it needs pytest-cov (uv add --dev pytest-cov)", file=sys.stderr)
        return 1
    print(report(survives(game_dir, under.rstrip("/"))))
    return 0


def _what_weighs(game_dir: Path, is_trimming: bool) -> int:
    """vuk what weighs: the game's memory on vukery-os. With --trim, what's too big is made the
    size it's drawn at, then weighed again."""
    from vukery.core.errors import ConfigError
    from vukery.weighs import report, weigh

    try:
        weight = weigh(game_dir, is_trimming)
    except ConfigError as error:
        print(f"vuk what weighs: {error}", file=sys.stderr)
        return 1
    print(report(weight, game_dir.resolve().name))
    return 0


def _what_audits(game_dir: Path) -> int:
    """vuk what audits: the auditor's counts, best scores, and switches that haven't gone active
    in a while."""
    from vukery.core.variables import read_yaml

    file = game_dir / "data" / "audits.yaml"
    audits = read_yaml(file)
    if not audits:
        print(f"No audits yet ({file}): they're kept as games are played")
        return 0
    for part in (_print_totals, _print_earnings, _print_counts, _print_players, _print_missing):
        part(game_dir, audits)
    return 0


def _print_block(title: str, lines: list[str]) -> None:
    """A titled block of the audits, and a blank line after it."""
    print("\n".join([title, *lines]) + "\n")


def _print_totals(_game_dir: Path, audits: dict[str, Any]) -> None:
    totals = audits.get("totals")
    if not totals:
        return
    games, seconds = int(totals.get("games", 0)), float(totals.get("seconds", 0))
    timed = games - int(totals.get("untimed", 0))      # games MPF counted weren't timed
    average = seconds / timed if timed > 0 else 0
    untimed = f" ({games - timed} from MPF, without their balls or time)" if timed < games else ""
    _print_block(
        "Totals:",
        [
            f"  {games:>8}  games{untimed}",
            f"  {int(totals.get('balls', 0)):>8}  balls",
            f"  {seconds / 3600:>8.1f}  hours played (a game: {average / 60:.1f} minutes)",
        ],
    )


def _print_earnings(game_dir: Path, _audits: dict[str, Any]) -> None:
    from vukery.modes.credits import earnings, earnings_lines

    if kept := earnings(game_dir / "data"):
        lines = [f"  {value:>8}  {name.lower()}" for name, value in earnings_lines(kept)]
        _print_block("Earnings:", lines)


def _print_counts(_game_dir: Path, audits: dict[str, Any]) -> None:
    """The events', and the switches', most counted first."""
    for category, title in (("events", "Events"), ("switches", "Switches (times active)")):
        if entries := audits.get(category):
            ranked = sorted(entries.items(), key=lambda item: (-int(item[1]), item[0]))
            _print_block(f"{title}:", [f"  {count:>8}  {name}" for name, count in ranked])


def _print_players(_game_dir: Path, audits: dict[str, Any]) -> None:
    if players := audits.get("player"):
        _print_block("Players (each game):", [_player_line(*item) for item in players.items()])


def _player_line(name: str, entry: dict[str, Any]) -> str:
    top = ", ".join(f"{value:,}" for value in entry.get("top", []))
    return (
        f"  {name}: best {top or '-'}, average {int(entry.get('average', 0)):,}, "
        f"over {entry.get('total', 0)} players"
    )


def _print_missing(game_dir: Path, audits: dict[str, Any]) -> None:
    from vukery.core.auditor import missing_switches

    least = _least_games(game_dir)
    if missing := missing_switches(audits, least):
        print(f"Switches that haven't gone active in {least} games or more (broken? stuck?):")
        print("\n".join(f"  {games:>8}  {name}" for name, games in missing))
    else:
        print(f"Every audited switch has gone active in the last {least} games.")


def _least_games(game_dir: Path) -> int:
    """How many games a switch can go without going active before it seems broken."""
    from contextlib import suppress

    least = 10
    with suppress(Exception):   # the audits are worth reading even if the config doesn't load here
        from vukery.core.config import load_game_config

        auditor = load_game_config(game_dir).section("auditor")
        least = int(auditor.get("missing_switch_min_games", 10))
    return least


def _what_screens() -> int:
    """vuk what screens: the monitors pyglet sees, numbered for a display's screen: setting."""
    screens = _screens()
    if screens is None:
        return 1
    for index, screen in enumerate(screens):
        print(f"screen: {index}    {screen.width}x{screen.height} at {screen.x},{screen.y}")
    return 0


def _screens() -> list[Any] | None:
    """The monitors, or None (and why) if there's no pyglet, or no screen."""
    try:
        import pyglet

        pyglet.options["shadow_window"] = False
        return pyglet.display.get_display().get_screens()
    except ImportError:
        return _complained("vuk what screens: pyglet is missing: install vukery again")
    except Exception as e:  # noqa: BLE001  no screen at all: over SSH, with no display
        return _complained(f"vuk what screens: no screens here ({e}). Over SSH, try DISPLAY=:0")


def _complained(problem: str) -> None:
    print(problem, file=sys.stderr)


def _failed(command: str, problem: str) -> int:
    """Say why ``vuk command`` can't (``vuk`` itself: no command), and exit with 1."""
    _complained(f"{' '.join(filter(None, ('vuk', command)))}: {problem}")
    return 1


def _create(args: argparse.Namespace) -> int:
    """vuk it NAME: create a machine folder. vuk it --font NAME, vuk it --organize: change this
    one."""
    from vukery.core.errors import VukeryError

    try:
        if args.organize:
            return _organize(args)
        if args.font is not None and not args.name:
            return _change_font(args)
        return _new_machine(args)
    except VukeryError as e:
        return _failed("it", str(e))


def _organize(args: argparse.Namespace) -> int:
    from vukery.organize import organize

    if args.name or args.font is not None:
        return _failed("it", "--organize changes this machine: give it alone")
    _report_organized(organize(Path(args.game_dir)))
    return 0


def _report_organized(done: Any) -> None:
    for section, source, target in done.moved:
        print(f"        move  {section}  config/{source} → config/{target}")
    for file in done.removed:
        print(f"      remove  config/{file}  (nothing left in it)")
    for section, source, target in done.kept:
        _complained(
            f"vuk it: {section} stays in config/{source}: config/{target} has one too. "
            "Merge them by hand"
        )
    if not done.moved and not done.kept:
        print("Every config section is already in its file.")


def _change_font(args: argparse.Namespace) -> int:
    from vukery.generator import set_font

    path, overrides = set_font(Path(args.game_dir), args.font)
    print(f"      change  {path.relative_to(args.game_dir)}  (media: font: {args.font})")
    for other in overrides:
        _complained(f"vuk it: {other} sets its own media: font:, which wins in its environment")
    return 0


def _new_machine(args: argparse.Namespace) -> int:
    from vukery.generator import create_machine

    folder = _new_folder(args)
    if folder is None:
        return 1
    _made(create_machine, folder)
    if _its_font(args, folder):
        return 1
    print(
        f"\nGet VUKed! Your machine is in {folder}. Next:\n\n"
        f"  cd {folder}\n"
        f"  vuk me    # play it, with the dashboard (installs its vukery the first time)\n"
        f"  vuk you   # run its specs"
    )
    return 0


def _made(create: Callable[[Path], list[Path]], folder: Path) -> None:
    """Make the machine, saying what it created, and what was there already that it kept."""
    had = sorted(path.name for path in folder.iterdir()) if folder.is_dir() else []
    for path in create(folder):
        print(f"      create  {path}")
    if had:
        print(f"      keep    what was there: {', '.join(had)}")


def _its_font(args: argparse.Namespace, folder: Path) -> int:
    """``vuk it NAME --font FONT``: the new machine's font too. Nonzero if it failed."""
    if args.font is None:
        return 0
    args.game_dir = str(folder)
    return _change_font(args)


def _new_folder(args: argparse.Namespace) -> Path | None:
    """Where the new machine goes: its name, asked for if it wasn't given."""
    name = args.name
    while not name:
        try:
            name = input("Name your machine (e.g. combat): ").strip()
        except EOFError:
            return _complained("\nvuk it: no name given")
    folder = Path(args.game_dir) / name
    return folder if folder.name else folder.resolve()       # vuk it .: this folder


def _specs(args: argparse.Namespace) -> int:
    """vuk you: run the specs with pytest, in the test environment, measuring coverage.

    In a machine folder (one with ``config/``) coverage measures the machine's
    own code (``modes/``); in vukery itself, or any project with a
    ``pyproject.toml``, it follows that file's ``[tool.coverage]`` settings.
    ``--no-cov`` turns coverage off. A run that leaves specs out (a path, ``-k``…) never fails
    for coverage under ``fail_under``: only the whole suite is held to it.

    The whole suite runs on every core, when pytest-xdist is there; some of the
    specs (a path, ``-k``…) run in one process, in order. ``-n 0`` does that too.

    Then flaky specs (passed and failed with the same code, says ``tests/log/``) are run once
    for each outcome of the picks they leave to chance, to find the one they fail on;
    ``--entirely``, every spec that leaves picks to chance (see ``vukery.flaky``).
    """
    folder = Path(args.game_dir).resolve()
    if problem := _unrunnable(folder):
        return _failed("you", problem)
    coverage = _coverage(args.pytest_args, folder)
    is_whole = _has("xdist") and _is_whole_suite(args.pytest_args, folder)
    parallel = ["-n", "auto"] if is_whole else []
    environment = {**os.environ, "VUK_ENV": "test"}  # specs always run in test: no hardware, ever
    # coverage options go last: a bare --cov would take a test path after it as its value
    finished = subprocess.run(
        [sys.executable, "-m", "pytest", *parallel, *args.pytest_args, *coverage],
        cwd=folder,
        env=environment,
        check=False,
    )
    _hunt(folder, entirely=args.entirely, parallel=_has("xdist"))
    return finished.returncode


def _has(module: str) -> bool:
    import importlib.util

    return importlib.util.find_spec(module) is not None


def _unrunnable(folder: Path) -> str | None:
    """Why vuk you can't run the specs here, if it can't."""
    if not (folder / "config").is_dir() and not (folder / "pyproject.toml").is_file():
        return (
            f"{folder} isn't a machine folder (no config/) "
            "or a Python project (no pyproject.toml)"
        )
    if not _has("pytest"):
        return (
            "the specs need pytest "
            "(uv add --dev pytest pytest-describe pytest-spec pytest-cov pytest-xdist)"
        )
    return None


def _coverage(pytest_args: list[str], folder: Path) -> list[str]:
    """pytest-cov's options: none with --no-cov, or without pytest-cov."""
    if "--no-cov" in pytest_args:
        return []
    if not _has("pytest_cov"):
        _complained("vuk you: running without coverage: add pytest-cov (uv add --dev pytest-cov)")
        return []
    # a machine's own code; anything else's, as [tool.coverage] in its pyproject.toml says
    coverage = (
        ["--cov=modes", "--cov-branch", "--cov-report=term-missing:skip-covered"]
        if (folder / "config").is_dir()
        else ["--cov"]
    )
    if will_leave_specs_out(pytest_args, folder):
        return [*coverage, "--cov-fail-under=0"]
    return coverage


def _hunt(folder: Path, entirely: bool, parallel: bool) -> None:
    """Find the outcome each flaky spec fails on (``--entirely``: every spec with picks left to
    chance), and say how to fix it. Advice: it never changes how vuk you exits."""
    from vukery.flaky import History, fingerprint

    history = History(folder)
    if not history.specs:
        return

    code = fingerprint(folder)
    hunting = _Hunt(folder, history, code, history.flaky(code))
    specs = hunting.specs(entirely)
    if specs:
        hunting.report(specs, hunting.findings(specs, parallel))


@dataclass
class _Hunt:
    """A hunt through vuk you's specs on this ``code``, for the outcome each fails on."""

    folder: Path
    history: Any
    code: str
    flaky: list[str]

    def specs(self, entirely: bool) -> list[str]:
        """The flaky specs, or with ``entirely``, every spec that left picks to chance too."""
        if not entirely:
            return self.flaky
        history, code = self.history, self.code
        chancy = [
            spec for spec in history.specs if history.picks(spec) and history.results(spec, code)
        ]
        return sorted({*self.flaky, *chancy})

    def findings(self, specs: list[str], parallel: bool) -> dict[str, Any]:
        # a hunt's finding is kept with the code it was made on: the same code isn't hunted twice
        kept = {spec: self.history.hunted(spec, self.code) for spec in specs}
        findings = {spec: _finding(found) for spec, found in kept.items() if found is not None}
        to_hunt = {spec: self.history.picks(spec) for spec in specs if kept[spec] is None}
        if to_hunt:
            findings.update(self._hunted(to_hunt, parallel))
        return findings

    def _hunted(self, to_hunt: dict[str, Any], parallel: bool) -> dict[str, Any]:
        from vukery.flaky import hunt, run_with_outcome

        print(f"\nvuk you: running {len(to_hunt)} spec(s) once for each outcome of their picks…")
        found = hunt(to_hunt, run_with_outcome(self.folder, parallel))
        for spec, finding in found.items():
            self.history.found(spec, self.code, finding)
        self.history.save()
        return found

    def report(self, specs: list[str], findings: dict[str, Any]) -> None:
        from vukery.flaky import report

        history, code = self.history, self.code
        found = [
            report(spec, history.results(spec, code), findings.get(spec), bool(history.picks(spec)))
            for spec in specs
            if spec in self.flaky or findings.get(spec) is not None
        ]
        print("\n\n".join(found) if found else "vuk you: no outcome of a pick fails a spec.")


def _finding(kept: dict[str, Any]) -> Any:
    from vukery.flaky import Finding

    match kept.get("finding"):
        case {
            "where": str() as where,
            "call": str() as call,
            "fails_on": fails_on,
            "passes_on": passes_on,
        }:
            return Finding(where, call, fails_on, passes_on)
        case _:
            return None


# the pytest options that pick some of the specs, stop at one, talk to it, or say how many at once
ONE_PROCESS = (
    "-k", "-m", "-x", "-s", "-n", "--numprocesses", "--dist", "--lf", "--last-failed", "--sw",
    "--stepwise", "--pdb", "--trace", "--maxfail", "--exitfirst", "--capture", "--collect-only",
    "--co",
)


# the pytest options that leave some specs out, or stop before the end
SOME_SPECS = (
    "-k", "-m", "-x", "--lf", "--last-failed", "--sw", "--stepwise", "--maxfail", "--exitfirst",
    "--collect-only", "--co", "--deselect", "--ignore", "--ignore-glob",
)


def will_leave_specs_out(pytest_args: list[str], folder: Path) -> bool:
    """Whether these arguments run only some of the specs: their coverage says nothing."""
    for arg in pytest_args:
        option = arg.partition("=")[0]
        short = option[:2] if not option.startswith("--") else option     # -kscoring
        if option in SOME_SPECS or short in SOME_SPECS:
            return True
        if not arg.startswith("-") and (folder / arg.partition("::")[0]).exists():
            return True
    return False


def _is_whole_suite(pytest_args: list[str], folder: Path) -> bool:
    """Whether these arguments leave every spec to run, with nobody watching one."""
    for arg in pytest_args:
        option = arg.partition("=")[0]
        short = option[:2] if not option.startswith("--") else option     # -n0, -kscoring
        if option in ONE_PROCESS or short in ONE_PROCESS:
            return False
        if not arg.startswith("-") and (folder / arg.partition("::")[0]).exists():
            return False
    return True


def _run(args: argparse.Namespace) -> int:
    """Run the game in the game folder until Ctrl-C (or "quit").

    ``vuk us`` starts a full-screen media controller per display. ``vuk me``
    starts the dashboard instead, which shows the displays in its own panes, and stops
    the game when the dashboard closes.
    """
    from vukery.core.errors import VukeryError

    try:
        run = _started(args, Path(args.game_dir).resolve())
    except VukeryError as e:
        return _failed(args.command, str(e))
    return run.until_stopped()


def _started(args: argparse.Namespace, game_dir: Path) -> _Run:
    """The machine, made, with its logging (and the hardware's lock, on real hardware)."""
    from vukery.core.config import load_game_config
    from vukery.core.errors import VukeryError

    config = load_game_config(game_dir)
    # real hardware: one vuk at a time
    is_real = config.platform not in ("development", "test")
    lock = hardware_lock_or_explain(HARDWARE_LOCK) if is_real else None
    log_dir = _log_to(args, game_dir, config)
    if args.command == "me" and not _has("pyglet"):
        raise VukeryError("pyglet is missing: install vukery again")
    return _Run(args.command, config, _machine(args, config, log_dir), lock)


def _log_to(args: argparse.Namespace, game_dir: Path, config: Any) -> Path | None:
    """Start the logging; returns where log files go (None in the test environment)."""
    from vukery.core.log import LoggingConfig, describe_game, setup_logging

    logging_config = LoggingConfig.from_yaml(config.section("logging")).with_vuk_log(
        os.environ.get("VUK_LOG")
    )
    log_dir = None if config.environment == "test" else game_dir / args.log_dir
    game = describe_game(game_dir, config.name)
    setup_logging(logging_config, config.environment, log_dir, game=game)
    return log_dir


def _machine(args: argparse.Namespace, config: Any, log_dir: Path | None) -> Any:
    from vukery.core.machine import Machine
    from vukery.service import runs_this_process

    machine = Machine(config, hardware=args.hardware, dashboard=args.command == "me")
    if log_dir is not None:
        machine.recordings_dir = log_dir / "recordings"
    machine.is_service = runs_this_process(config.game_dir)
    return machine


@dataclass
class _Run:
    """A game ``vuk us`` or ``vuk me`` started, run until it stops."""

    command: str
    config: Any
    machine: Any
    lock: Any = None
    media_controllers: list[Any] = field(default_factory=list[Any])

    def until_stopped(self) -> int:
        loop = self.machine.loop
        asyncio.set_event_loop(loop)
        # SIGTERM is how systemd (and kill) stop a service. SIGINT is handled here too, because
        # a background process started by a script ignores it otherwise.
        for signal_number, reason in ((signal.SIGTERM, "SIGTERM"), (signal.SIGINT, "Ctrl-C")):
            loop.add_signal_handler(signal_number, self.machine.stop, reason)
        try:
            return self._play(loop)
        finally:
            self._end(loop)

    def _play(self, loop: Any) -> int:
        from vukery.core.errors import VukeryError
        from vukery.core.log import get_logger

        try:
            self._play_until_stopped(loop)
        except KeyboardInterrupt:
            self.machine.stop("Ctrl-C")
        except VukeryError as e:
            # logged, not only printed: the log is all there is to read when it runs as a service
            get_logger("vuk").error("vuk %s: %s", self.command, e)
            return 1
        return 0

    def _play_until_stopped(self, loop: Any) -> None:
        game_dir = self.config.game_dir
        # the windows open first, saying "brace for vukery…" while the game loads: the screen
        # isn't left black (they connect once the engine is up)
        if self.command != "me":
            self.media_controllers = _start_media_controllers(
                game_dir,
                self.machine.media_controllers(),
                self.machine.will_play_sound(),
            )
        loop.run_until_complete(self.machine.start(wait_for_media=True))
        print(f"vukery is running {game_dir.name} ({self.config.environment}). Ctrl-C to stop.")
        loop.run_until_complete(self._until_done())

    def _until_done(self) -> Any:
        """vuk me: until the dashboard closes. development: typed switch names, until "quit"."""
        if self.command == "me":
            return _until_stopped(self.machine, self._dashboard())
        if self.config.platform == "development":
            if sys.stdin.isatty():
                print("Type a switch name and press Enter to tap it, e.g. s_start.")
            return _until_stopped(self.machine, _type_switches(self.machine))
        return self.machine.stopped.wait()

    def _dashboard(self) -> Any:
        assert self.machine.media is not None
        command = [sys.executable, "-m", "vukery.dashboard", str(self.machine.media.port)]
        self.media_controllers = [subprocess.Popen(command)]
        return _until_closed(self.machine, self.media_controllers[0])

    def _end(self, loop: Any) -> None:
        for signal_number in (signal.SIGTERM, signal.SIGINT):
            loop.remove_signal_handler(signal_number)
        _shut_down(loop)
        _wait_for(self.media_controllers)
        loop.close()
        if self.lock is not None:
            self.lock.close()


def _wait_for(media_controllers: list[Any]) -> None:
    for process in media_controllers:
        try:
            process.wait(timeout=2)  # they exit on the engine's "bye"
        except subprocess.TimeoutExpired:
            process.terminate()


async def _until_stopped(machine: Any, work: Any) -> None:
    """Run ``work`` until it's done, or the machine stops."""
    task = asyncio.ensure_future(work)
    waiting = asyncio.ensure_future(machine.stopped.wait())
    await asyncio.wait([task, waiting], return_when=asyncio.FIRST_COMPLETED)
    for unfinished in (task, waiting):
        unfinished.cancel()


async def _type_switches(machine: Any) -> None:
    """development: type a switch name and press Enter to tap it ("quit" to stop)."""
    reader = asyncio.StreamReader()
    await machine.loop.connect_read_pipe(lambda: asyncio.StreamReaderProtocol(reader), sys.stdin)
    while line := (await reader.readline()).decode().strip():
        if not _tapped(machine, line):
            break
    machine.stop("quit")


def _tapped(machine: Any, line: str) -> bool:
    """Tap the switch typed; False for "quit"."""
    match line:
        case "quit" | "exit":
            return False
        case name if name in machine.switches.switches:
            machine.set_switch(name, 1)
            machine.clock.call_later(0.05, machine.set_switch, name, 0)
        case other:
            print(f"No switch named {other!r}. Switches: {', '.join(machine.switches.switches)}")
    return True


async def _until_closed(machine: Any, process: Any) -> None:
    """vuk me: the game runs while the dashboard is open."""
    while process.poll() is None:
        await asyncio.sleep(0.2)
    machine.stop("the dashboard closed")


HARDWARE_LOCK = "vukery-hardware.lock"


def hardware_lock_or_explain(name: str, folder: str | None = None) -> Any:
    """Hold a lock while this process runs real hardware: a second ``vuk`` on the same computer
    would talk to the same serial ports. The OS lets go of it when the process ends, however it
    ends."""
    import fcntl
    import tempfile

    lock = (Path(folder or tempfile.gettempdir()) / name).open("a+")
    try:
        fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
    except BlockingIOError:
        raise _held_elsewhere(lock) from None
    _write_pid(lock)
    return lock


def _write_pid(lock: Any) -> None:
    """This process's id, in place of whatever the lock said: a vuk that's refused says who."""
    lock.seek(0)
    lock.truncate()
    lock.write(str(os.getpid()))
    lock.flush()


def _held_elsewhere(lock: Any) -> Exception:
    """The error for a lock another vuk holds: it says which process."""
    from vukery.core.errors import HardwareError

    lock.seek(0)
    holder = lock.read().strip() or "?"
    lock.close()
    return HardwareError(
        f"another vuk (process {holder}) is already running the hardware. "
        f"Stop it first (systemctl stop, or kill {holder})"
    )


def _shut_down(loop: Any) -> None:
    """Let final messages go out, then cancel whatever is still running."""
    import asyncio

    if loop.is_closed():
        return
    loop.run_until_complete(asyncio.sleep(0.1))
    pending = [task for task in asyncio.all_tasks(loop) if not task.done()]
    for task in pending:
        task.cancel()
    if pending:
        loop.run_until_complete(asyncio.gather(*pending, return_exceptions=True))


def media_controller_commands(game_dir: Any, displays: list[str], audio: bool) -> list[list[str]]:
    """One full-screen media controller per display; the first one plays the sounds. With sounds
    but no displays, one that only plays sound."""
    base = [sys.executable, "-m", "vukery.mc", str(game_dir)]
    commands = [
        [*base, "--display", name, *(["--audio"] if audio and i == 0 else [])]
        for i, name in enumerate(displays)
    ]
    if audio and not displays:
        commands.append([*base, "--audio"])
    return commands


def _start_media_controllers(game_dir: Any, displays: list[str], audio: bool) -> list[Any]:
    """Start the media controllers (they exit when the engine says bye)."""
    return [
        subprocess.Popen(command)
        for command in media_controller_commands(game_dir, displays, audio)
    ]


def is_vukery_pinned(folder: Path) -> bool:
    """Whether the folder is a machine with vukery among its dependencies (in pyproject.toml)."""
    import re
    import tomllib

    try:
        project = tomllib.loads((folder / "pyproject.toml").read_text()).get("project", {})
    except OSError, tomllib.TOMLDecodeError:
        return False

    dependencies = project.get("dependencies", [])
    return any(re.match(r"vukery\s*($|[\[@<>=!~;\s])", str(d)) for d in dependencies)


def handoff(folder: Path, environ: dict[str, str], prefix: str) -> list[str] | None:
    """In a machine folder, the command that runs the machine's own vuk (``uv run vuk``), so
    it's the vukery in its ``uv.lock``; uv makes ``.venv`` the first time. None when this is
    already it: run from the folder's ``.venv``, or inside an environment someone chose
    (``uv run``, an activated one, which set ``VIRTUAL_ENV``)."""
    if "VIRTUAL_ENV" in environ or not is_vukery_pinned(folder):
        return None
    if Path(prefix).resolve() == (folder / ".venv").resolve():
        return None

    uv = shutil.which("uv") or str(Path.home() / ".local" / "bin" / "uv")
    if not Path(uv).is_file():
        return None
    return [uv, "run", "vuk"]


def _update(game_dir: Path) -> int:
    """vuk update: the maintenance menu's UPDATE, from a terminal: the game, then vukery-os."""
    from vukery.core.update import update, update_os

    result = asyncio.run(update(game_dir.resolve(), progress=_tell))
    print(result.message)
    system = asyncio.run(update_os(progress=_tell))
    _report_update(result, system)
    game_ok = result.changed or result.message.startswith("UP TO DATE")
    system_ok = system is None or system.changed or system.message == "OS UP TO DATE"
    return 0 if game_ok and system_ok else 1


def _tell(step: str) -> None:
    print(step.lower())


def _report_update(result: Any, system: Any) -> None:
    if system is not None:
        print(system.message)
    if result.changed:
        print("Restart the game to run it: vuk on (or RESTART in maintenance).")
    if system is not None and system.changed:
        print("The next power-on runs the new vukery-os (or now: sudo reboot).")


def main(argv: Sequence[str] | None = None) -> int:
    if sys.platform == "win32":
        return _failed("", "vukery runs on Linux and macOS. Windows isn't supported.")

    if argv is None and (command := handoff(Path.cwd(), dict(os.environ), sys.prefix)):
        os.execv(command[0], [*command, *sys.argv[1:]])   # the machine's vuk, in this process
    parser = _parser()
    args = _parsed(parser, argv)
    if args.command is None:
        parser.print_help()
        return 0
    return COMMANDS.get(args.command, _unbuilt)(args)


def _unbuilt(args: argparse.Namespace) -> int:
    _complained(f"vuk {args.command} isn't built yet.")
    return 2


def _parsed(parser: argparse.ArgumentParser, argv: Sequence[str] | None) -> argparse.Namespace:
    args, unknown = parser.parse_known_args(argv)
    if args.command == "you":
        args.pytest_args = [*unknown, *args.pytest_args]  # options like -k go to pytest
    elif unknown:
        parser.error(f"unrecognized arguments: {' '.join(unknown)}")
    return args


def _what_topic(args: argparse.Namespace) -> int:
    game_dir = Path(args.game_dir)
    topics: dict[str | None, Callable[[], int]] = {
        "docs": _what_docs,
        "fonts": lambda: _what_fonts(game_dir),
        "screens": _what_screens,
        "audits": lambda: _what_audits(game_dir),
        "smells": lambda: _what_smells(game_dir, args.is_strict),
        "survives": lambda: _what_survives(game_dir, args.under),
        "weighs": lambda: _what_weighs(game_dir, args.trim),
    }
    return topics.get(args.topic, lambda: _what(game_dir))()


def _me(args: argparse.Namespace) -> int:
    """vuk me: the game here, or with --from, a machine's, watched."""
    from vukery import watching

    if args.machine is not None:
        return watching.main(Path(args.game_dir), args.machine or None)
    return _run(args)


def _up(args: argparse.Namespace) -> int:
    from vukery import service

    return service.up(Path(args.game_dir), show=args.show)


def _down(args: argparse.Namespace) -> int:
    from vukery import service

    return service.down(Path(args.game_dir))


def _on(args: argparse.Namespace) -> int:
    from vukery import service

    return service.on(Path(args.game_dir), status=args.status)


def _off(args: argparse.Namespace) -> int:
    from vukery import service

    return service.off(Path(args.game_dir))


def _with(args: argparse.Namespace) -> int:
    from vukery import prompt

    return prompt.main(Path(args.game_dir), args.file)


def _over(args: argparse.Namespace) -> int:
    from vukery import over

    asked = over.Asked(args.recording, args.machine, args.list, args.logs)
    return over.main(Path(args.game_dir), asked)


def _out(args: argparse.Namespace) -> int:
    from vukery import out

    return out.main(Path(args.game_dir))


def _playground(args: argparse.Namespace) -> int:
    from vukery import out

    return out.playground(Path(args.game_dir))


def _in(args: argparse.Namespace) -> int:
    from vukery import pairing

    return pairing.main(Path(args.game_dir), args.code, args.address)


COMMANDS: dict[str, Callable[[argparse.Namespace], int]] = {
    "what": _what_topic,
    "it": _create,
    "you": _specs,
    "me": _me,
    "us": _run,
    "up": _up,
    "down": _down,
    "on": _on,
    "off": _off,
    "update": lambda args: _update(Path(args.game_dir)),
    "with": _with,
    "over": _over,
    "out": _out,
    "playground": _playground,
    "in": _in,
}


if __name__ == "__main__":
    raise SystemExit(main())
