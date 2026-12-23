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
from collections.abc import Sequence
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
        help="in a machine folder: make NAME every text's font (media: font:), "
        "one vuk what fonts lists",
    )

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

    on = commands.add_parser(
        "on",
        help="run the game as a service on a Linux machine: at boot, and again if it stops (sudo)",
    )
    on.add_argument("--status", action="store_true", help="is it running?")
    on.add_argument(
        "--print",
        dest="show",
        action="store_true",
        help="show the service and udev files, install nothing",
    )
    off = commands.add_parser(
        "off",
        help="stop the service (it starts again at boot, or with vuk on)",
    )
    off.add_argument("--remove", action="store_true", help="take the service away for good")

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

    commands.add_parser("up", help="what's up: a terminal view of a running game (MPF: mpf -t)")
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

    what = commands.add_parser(
        "what",
        help="what's here? the setup: versions, where vukery is from, pyglet, "
        "FFmpeg, fonts and screens (MPF: mpf diagnosis)",
    )
    what.add_argument(
        "topic",
        nargs="?",
        choices=("fonts", "screens", "audits", "smells", "survives", "weighs"),
        help="fonts: every font a text can use, to copy into a config or scene; "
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
        "--trim",
        action="store_true",
        help="weighs: make each picture and video no bigger than it's drawn, in its place",
    )
    commands.add_parser(
        "knows",
        help="how it's wired: FAST wiring instructions for the config (MPF: mpf wire)",
    )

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
    return parser


def installed_from() -> str:
    """Where this vukery came from: git (and the commit), a folder (editable or not), or a
    package index."""
    import json
    from importlib.metadata import PackageNotFoundError, distribution

    try:
        direct = distribution("vukery").read_text("direct_url.json")
    except PackageNotFoundError:
        return "a source folder, not installed"
    if not direct:
        return "a package index"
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
    from vukery.media import fonts

    print(f"vukery {__version__}, from {installed_from()}")
    print(f"Python {platform.python_version()} ({sys.executable})")
    print(f"Platform {platform.platform()}")
    own = len(fonts.machine_fonts(game_dir))
    print(
        f"Fonts: {len(fonts.system_fonts())} on this computer"
        + (f", {own} in assets/fonts/" if own else "")
        + " (vuk what fonts lists them)"
    )
    try:
        import pyglet
    except ImportError:
        print("pyglet: not installed (displays and vuk me need it): install vukery again")
        return 0
    print(f"pyglet {pyglet.version}")
    command = shutil.which("ffmpeg")
    missing = (
        "ffmpeg command: not found. Only .wav sounds will play, and no videos "
        "(macOS: brew install ffmpeg; Debian: apt install ffmpeg)"
    )

    found = f"ffmpeg command: {command} (decodes videos, and sounds other than .wav)"

    print(found if command else missing)
    return 0


def _what_fonts(game_dir: Path) -> int:
    """vuk what fonts: the names a text's font can be, one a line, ready to copy."""
    from vukery.media import fonts

    if own := fonts.machine_fonts(game_dir):
        print("This machine's fonts (assets/fonts/, by file name):\n")
        for name, path in own.items():
            print(f"{name}    ({' / '.join(fonts.families(path)) or 'unreadable'})")
        print()
    found = fonts.system_fonts()
    print(f"Fonts on this computer ({len(found)}):\n")
    for name in found:
        print(name)
    print(
        "\nUse a name as media: font: (every text), a mode's font = \"...\" "
        'or Text(..., font="...").'
    )
    return 0


def _what_smells(game_dir: Path) -> int:
    """vuk what smells: what to look at before committing. It's advice, so it never fails."""
    from vukery.core.errors import ConfigError
    from vukery.smells import report, smells

    try:
        print(report(smells(game_dir)))
    except (ConfigError, SyntaxError) as error:
        print(f"vuk what smells: {error}", file=sys.stderr)
        return 1
    return 0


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
    """vuk what audits: the auditor's counts, best scores, and switches that haven't closed in a
    while."""
    from contextlib import suppress

    from vukery.core.auditor import missing_switches
    from vukery.core.variables import read_yaml
    from vukery.modes.credits import earnings, earnings_lines

    file = game_dir / "data" / "audits.yaml"
    audits = read_yaml(file)
    if not audits:
        print(f"No audits yet ({file}): they're kept as games are played")
        return 0
    least = 10
    with suppress(Exception):   # the audits are worth reading even if the config doesn't load here
        from vukery.core.config import load_game_config

        least = int(
            load_game_config(game_dir).section("auditor").get("missing_switch_min_games", 10)
        )
    if totals := audits.get("totals"):
        games, seconds = int(totals.get("games", 0)), float(totals.get("seconds", 0))
        timed = games - int(totals.get("untimed", 0))      # games MPF counted weren't timed
        average = seconds / timed if timed > 0 else 0
        print("Totals:")
        untimed = (
            f" ({games - timed} from MPF, without their balls or time)" if timed < games else ""
        )
        print(f"  {games:>8}  games{untimed}")
        print(f"  {int(totals.get('balls', 0)):>8}  balls")
        print(f"  {seconds / 3600:>8.1f}  hours played (a game: {average / 60:.1f} minutes)")
        print()
    if kept := earnings(game_dir / "data"):
        print("Earnings:")
        for name, value in earnings_lines(kept):
            print(f"  {value:>8}  {name.lower()}")
        print()
    for category, title in (("events", "Events"), ("switches", "Switches (times active)")):
        if entries := audits.get(category):
            print(f"{title}:")
            for name, count in sorted(entries.items(), key=lambda item: (-int(item[1]), item[0])):
                print(f"  {count:>8}  {name}")
            print()
    if players := audits.get("player"):
        print("Players (each game):")
        for name, entry in players.items():
            top = ", ".join(f"{value:,}" for value in entry.get("top", []))
            print(
                f"  {name}: best {top or '-'}, average {int(entry.get('average', 0)):,}, "
                f"over {entry.get('total', 0)} players"
            )
        print()
    if missing := missing_switches(audits, least):
        print(f"Switches that haven't closed in {least} games or more (broken? stuck?):")
        for name, games in missing:
            print(f"  {games:>8}  {name}")
    else:
        print(f"Every audited switch has closed in the last {least} games.")
    return 0


def _what_screens() -> int:
    """vuk what screens: the monitors pyglet sees, numbered for a display's screen: setting."""
    try:
        import pyglet
    except ImportError:
        print("vuk what screens: pyglet is missing: install vukery again", file=sys.stderr)
        return 1
    pyglet.options["shadow_window"] = False
    try:
        screens = pyglet.display.get_display().get_screens()
    except Exception as e:  # noqa: BLE001  no screen at all: over SSH, with no display
        print(f"vuk what screens: no screens here ({e}). Over SSH, try DISPLAY=:0", file=sys.stderr)
        return 1
    for index, screen in enumerate(screens):
        print(f"screen: {index}    {screen.width}x{screen.height} at {screen.x},{screen.y}")
    return 0


def _create(args: argparse.Namespace) -> int:
    """vuk it NAME: create a machine folder. vuk it --font NAME, vuk it --organize: change this
    one."""
    from pathlib import Path

    from vukery.core.errors import VukeryError
    from vukery.generator import create_machine, set_font
    from vukery.organize import organize

    if args.organize:
        if args.name or args.font is not None:
            print("vuk it: --organize changes this machine: give it alone", file=sys.stderr)
            return 1
        try:
            done = organize(Path(args.game_dir))
        except VukeryError as e:
            print(f"vuk it: {e}", file=sys.stderr)
            return 1
        for section, source, target in done.moved:
            print(f"        move  {section}  config/{source} → config/{target}")
        for file in done.removed:
            print(f"      remove  config/{file}  (nothing left in it)")
        for section, source, target in done.kept:
            print(
                f"vuk it: {section} stays in config/{source}: config/{target} has one too. "
                "Merge them by hand",
                file=sys.stderr,
            )
        if not done.moved and not done.kept:
            print("Every config section is already in its file.")
        return 0

    if args.font is not None:
        if args.name:
            print(
                "vuk it: give a name to create a machine, or --font to change this one, not both",
                file=sys.stderr,
            )
            return 1
        try:
            path, overrides = set_font(Path(args.game_dir), args.font)
        except VukeryError as e:
            print(f"vuk it: {e}", file=sys.stderr)
            return 1
        print(f"      change  {path.relative_to(args.game_dir)}  (media: font: {args.font})")
        for other in overrides:
            print(
                f"vuk it: {other} sets its own media: font:, which wins in its environment",
                file=sys.stderr,
            )
        return 0
    name = args.name
    while not name:
        try:
            name = input("Name your machine (e.g. combat): ").strip()
        except EOFError:
            print("\nvuk it: no name given", file=sys.stderr)
            return 1
    folder = Path(args.game_dir) / name
    try:
        created = create_machine(folder)
    except VukeryError as e:
        print(f"vuk it: {e}", file=sys.stderr)
        return 1
    for path in created:
        print(f"      create  {path}")
    print(
        f"\nGet VUKed! Your machine is in {folder}. Next:\n\n"
        f"  cd {folder}\n"
        f"  vuk me    # play it, with the dashboard (installs its vukery the first time)\n"
        f"  vuk you   # run its specs"
    )
    return 0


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
    import importlib.util
    from pathlib import Path

    folder = Path(args.game_dir).resolve()
    machine = (folder / "config").is_dir()
    if not machine and not (folder / "pyproject.toml").is_file():
        print(
            f"vuk you: {folder} isn't a machine folder (no config/) "
            "or a Python project (no pyproject.toml)",
            file=sys.stderr,
        )
        return 1
    if importlib.util.find_spec("pytest") is None:
        print(
            "vuk you: the specs need pytest "
            "(uv add --dev pytest pytest-describe pytest-spec pytest-cov pytest-xdist)",
            file=sys.stderr,
        )
        return 1
    coverage: list[str] = []
    if "--no-cov" not in args.pytest_args:
        if importlib.util.find_spec("pytest_cov") is None:
            print(
                "vuk you: running without coverage: add pytest-cov (uv add --dev pytest-cov)",
                file=sys.stderr,
            )
        elif machine:
            coverage = ["--cov=modes", "--cov-branch", "--cov-report=term-missing:skip-covered"]
        else:
            coverage = ["--cov"]  # [tool.coverage] in pyproject.toml says what and how
        if coverage and will_leave_specs_out(args.pytest_args, folder):
            coverage.append("--cov-fail-under=0")
    parallel: list[str] = []
    if importlib.util.find_spec("xdist") is not None and _is_whole_suite(args.pytest_args, folder):
        parallel = ["-n", "auto"]
    environment = {**os.environ, "VUK_ENV": "test"}  # specs always run in test: no hardware, ever
    # coverage options go last: a bare --cov would take a test path after it as its value
    finished = subprocess.run(
        [sys.executable, "-m", "pytest", *parallel, *args.pytest_args, *coverage],
        cwd=folder,
        env=environment,
        check=False,
    )
    _hunt(folder, entirely=args.entirely, parallel=importlib.util.find_spec("xdist") is not None)
    return finished.returncode


def _hunt(folder: Path, entirely: bool, parallel: bool) -> None:
    """Find the outcome each flaky spec fails on (``--entirely``: every spec with picks left to
    chance), and say how to fix it. Advice: it never changes how vuk you exits."""
    from vukery.flaky import History, fingerprint, hunt, report, run_with_outcome

    history = History(folder)
    if not history.specs:
        return

    code = fingerprint(folder)
    flaky = history.flaky(code)
    chancy = [spec for spec in history.specs if history.picks(spec) and history.results(spec, code)]
    specs = sorted({*flaky, *chancy}) if entirely else flaky
    if not specs:
        return

    # a hunt's finding is kept with the code it was made on: the same code isn't hunted twice
    kept = {spec: history.hunted(spec, code) for spec in specs}
    findings = {spec: _finding(found) for spec, found in kept.items() if found is not None}
    to_hunt = {spec: history.picks(spec) for spec in specs if kept[spec] is None}
    if to_hunt:
        print(f"\nvuk you: running {len(to_hunt)} spec(s) once for each outcome of their picks…")
        for spec, finding in hunt(to_hunt, run_with_outcome(folder, parallel)).items():
            history.found(spec, code, finding)
            findings[spec] = finding
        history.save()

    found = [
        report(spec, history.results(spec, code), findings.get(spec), bool(history.picks(spec)))
        for spec in specs
        if spec in flaky or findings.get(spec) is not None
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
    import asyncio
    import importlib.util
    from pathlib import Path

    from vukery.core.config import load_game_config
    from vukery.core.errors import VukeryError
    from vukery.core.log import LoggingConfig, describe_game, get_logger, setup_logging
    from vukery.core.machine import Machine
    from vukery.service import runs_this_process

    game_dir = Path(args.game_dir).resolve()
    hardware_lock = None
    try:
        config = load_game_config(game_dir)
        if config.platform not in ("development", "test"):   # real hardware: one vuk at a time
            hardware_lock = hardware_lock_or_explain(HARDWARE_LOCK)
        logging_config = LoggingConfig.from_yaml(config.section("logging")).with_vuk_log(
            os.environ.get("VUK_LOG")
        )
        log_dir = None if config.environment == "test" else game_dir / args.log_dir
        game = describe_game(game_dir, config.name)
        setup_logging(logging_config, config.environment, log_dir, game=game)
        dashboard = args.command == "me"
        if dashboard and importlib.util.find_spec("pyglet") is None:
            print("vuk me: pyglet is missing: install vukery again", file=sys.stderr)
            return 1
        machine = Machine(config, hardware=args.hardware, dashboard=dashboard)
        if log_dir is not None:
            machine.recordings_dir = log_dir / "recordings"
        machine.is_service = runs_this_process(game_dir)
    except VukeryError as e:
        print(f"vuk {args.command}: {e}", file=sys.stderr)
        return 1

    loop = machine.loop
    asyncio.set_event_loop(loop)
    # SIGTERM is how systemd (and kill) stop a service. SIGINT is handled here too, because a
    # background process started by a script ignores it otherwise.
    for signal_number, reason in ((signal.SIGTERM, "SIGTERM"), (signal.SIGINT, "Ctrl-C")):
        loop.add_signal_handler(signal_number, machine.stop, reason)

    async def until_stopped(work: Any) -> None:
        """Run ``work`` until it's done, or the machine stops."""
        task = asyncio.ensure_future(work)
        waiting = asyncio.ensure_future(machine.stopped.wait())
        await asyncio.wait([task, waiting], return_when=asyncio.FIRST_COMPLETED)
        for unfinished in (task, waiting):
            unfinished.cancel()

    async def type_switches() -> None:
        """development: type a switch name and press Enter to tap it ("quit" to stop)."""
        reader = asyncio.StreamReader()
        await loop.connect_read_pipe(lambda: asyncio.StreamReaderProtocol(reader), sys.stdin)
        while line := (await reader.readline()).decode().strip():
            match line:
                case "quit" | "exit":
                    break
                case name if name in machine.switches.switches:
                    machine.set_switch(name, 1)
                    machine.clock.call_later(0.05, machine.set_switch, name, 0)
                case other:
                    switches = ", ".join(machine.switches.switches)

                    print(f"No switch named {other!r}. Switches: {switches}")
        machine.stop("quit")

    async def until_closed(process: Any) -> None:
        """vuk me: the game runs while the dashboard is open."""
        while process.poll() is None:
            await asyncio.sleep(0.2)
        machine.stop("the dashboard closed")

    media_controllers: list[Any] = []
    try:
        # the windows open first, saying "brace for vukery…" while the game loads: the screen
        # isn't left black (they connect once the engine is up)
        if not dashboard:
            media_controllers = _start_media_controllers(
                game_dir,
                machine.media_controllers(),
                machine.will_play_sound(),
            )

        loop.run_until_complete(machine.start(wait_for_media=True))
        print(f"vukery is running {game_dir.name} ({config.environment}). Ctrl-C to stop.")
        if dashboard:
            assert machine.media is not None
            media_controllers = [
                subprocess.Popen(
                    [sys.executable, "-m", "vukery.dashboard", str(machine.media.port)]
                )
            ]
            loop.run_until_complete(until_stopped(until_closed(media_controllers[0])))
        elif config.platform == "development":
            if sys.stdin.isatty():
                print("Type a switch name and press Enter to tap it, e.g. s_start.")
            loop.run_until_complete(until_stopped(type_switches()))
        else:
            loop.run_until_complete(machine.stopped.wait())
    except KeyboardInterrupt:
        machine.stop("Ctrl-C")
    except VukeryError as e:
        # logged, not only printed: the log is all there is to read when it runs as a service
        get_logger("vuk").error("vuk %s: %s", args.command, e)
        return 1
    finally:
        for signal_number in (signal.SIGTERM, signal.SIGINT):
            loop.remove_signal_handler(signal_number)
        _shut_down(loop)
        for process in media_controllers:
            try:
                process.wait(timeout=2)  # they exit on the engine's "bye"
            except subprocess.TimeoutExpired:
                process.terminate()
        loop.close()
        if hardware_lock is not None:
            hardware_lock.close()
    return 0


HARDWARE_LOCK = "vukery-hardware.lock"


def hardware_lock_or_explain(name: str, folder: str | None = None) -> Any:
    """Hold a lock while this process runs real hardware: a second ``vuk`` on the same computer
    would talk to the same serial ports. The OS lets go of it when the process ends, however it
    ends."""
    import fcntl
    import tempfile
    from pathlib import Path

    from vukery.core.errors import HardwareError

    path = Path(folder or tempfile.gettempdir()) / name
    lock = path.open("a+")
    try:
        fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
    except BlockingIOError:
        lock.seek(0)
        holder = lock.read().strip() or "?"
        lock.close()
        raise HardwareError(
            f"another vuk (process {holder}) is already running the hardware. "
            f"Stop it first (systemctl stop, or kill {holder})"
        ) from None
    lock.seek(0)
    lock.truncate()
    lock.write(str(os.getpid()))
    lock.flush()
    return lock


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

    def tell(step: str) -> None:
        print(step.lower())

    result = asyncio.run(update(game_dir.resolve(), progress=tell))
    print(result.message)
    system = asyncio.run(update_os(progress=tell))
    if system is not None:
        print(system.message)

    if result.changed:
        print("Restart the game to run it (vuk off, then vuk on, or RESTART in maintenance).")
    if system is not None and system.changed:
        print("The next power-on runs the new vukery-os (or now: sudo reboot).")
    game_ok = result.changed or result.message.startswith("UP TO DATE")
    system_ok = system is None or system.changed or system.message == "OS UP TO DATE"
    return 0 if game_ok and system_ok else 1


def main(argv: Sequence[str] | None = None) -> int:
    if sys.platform == "win32":
        print("vuk: vukery runs on Linux and macOS. Windows isn't supported.", file=sys.stderr)
        return 1

    if argv is None and (command := handoff(Path.cwd(), dict(os.environ), sys.prefix)):
        os.execv(command[0], [*command, *sys.argv[1:]])   # the machine's vuk, in this process
    parser = _parser()
    args, unknown = parser.parse_known_args(argv)
    match args.command, unknown:
        case "you", _:
            args.pytest_args = [*unknown, *args.pytest_args]  # options like -k go to pytest
        case _, [_, *_]:
            parser.error(f"unrecognized arguments: {' '.join(unknown)}")
        case _:
            pass
    match args.command:
        case None:
            parser.print_help()
            return 0
        case "what":
            match args.topic:
                case "fonts":
                    return _what_fonts(Path(args.game_dir))
                case "screens":
                    return _what_screens()
                case "audits":
                    return _what_audits(Path(args.game_dir))
                case "smells":
                    return _what_smells(Path(args.game_dir))
                case "survives":
                    return _what_survives(Path(args.game_dir), args.under)
                case "weighs":
                    return _what_weighs(Path(args.game_dir), args.trim)
                case _:
                    return _what(Path(args.game_dir))
        case "it":
            return _create(args)
        case "you":
            return _specs(args)
        case "me" if args.machine is not None:
            from vukery import watching

            return watching.main(Path(args.game_dir), args.machine or None)
        case "us" | "me":
            return _run(args)
        case "on":
            from vukery import service

            return service.on(Path(args.game_dir), status=args.status, show=args.show)
        case "off":
            from vukery import service

            return service.off(Path(args.game_dir), remove=args.remove)
        case "update":
            return _update(Path(args.game_dir))
        case "with":
            from vukery import prompt

            return prompt.main(Path(args.game_dir), args.file)
        case "over":
            from vukery import over

            return over.main(
                Path(args.game_dir),
                args.recording,
                args.machine,
                args.list,
                args.logs,
            )
        case "in":
            from vukery import pairing

            return pairing.main(Path(args.game_dir), args.code, args.address)
        case command:
            print(f"vuk {command} isn't built yet.", file=sys.stderr)
            return 2


if __name__ == "__main__":
    raise SystemExit(main())
