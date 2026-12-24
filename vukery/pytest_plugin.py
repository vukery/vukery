"""What a machine's specs are given: ``game``, the game running in the test environment.

A spec takes it by name::

    def it_scores_the_target(game):
        game.start_game()

pytest loads this by itself wherever vukery is installed (``pyproject.toml``: ``pytest11``). Each
spec gets its own, stopped when the spec is over. The game is the folder
the spec's in: the nearest one with a ``config/`` in it. A machine whose
specs need it set up another way defines its own ``game`` in ``conftest.py``,
which takes its place.

It also keeps the specs' history, ``tests/log/specs.json``: each spec's result,
and the picks it left to chance, so ``vuk you`` can tell a flaky spec (one that
passes and fails with the same code) and hunt for why (see ``vukery.flaky``).
"""

import json
from collections.abc import Iterator
from pathlib import Path
from typing import TYPE_CHECKING, Any

import pytest

from vukery.core import chance

if TYPE_CHECKING:
    from vukery.testing import GameRig


def game_folder(spec: Path) -> Path:
    """The machine folder a spec file belongs to."""
    for folder in spec.parents:
        if (folder / "config").is_dir():
            return folder
    raise LookupError(f"{spec} isn't in a machine folder: none above it has a config/")


@pytest.fixture
def game(request: pytest.FixtureRequest) -> Iterator[GameRig]:
    from vukery.testing import GameRig  # once coverage has started

    rig = GameRig(game_folder(request.path))
    yield rig
    rig.stop()


# --- the specs' history (vukery.flaky)

PICKS = "vukery_picks"


def pytest_addoption(parser: pytest.Parser) -> None:
    group = parser.getgroup("vukery")
    group.addoption(
        "--vukery-outcome",
        action="append",
        default=[],
        help="vuk you's hunt for a flaky spec: PATH:LINE=JSON, the outcome every pick there gives",
    )
    group.addoption(
        "--vukery-results",
        default=None,
        help="vuk you's hunt: write which specs passed to this JSON file",
    )
    group.addoption(
        "--vukery-no-history",
        action="store_true",
        help="keep no history in tests/log/ (vuk you's hunt)",
    )


def pytest_configure(config: pytest.Config) -> None:
    fixes: list[str] = config.getoption("vukery_outcome") or []
    for fixed in fixes:
        where, _, outcome = fixed.partition("=")
        chance.OUTCOMES[where] = json.loads(outcome)
    config.stash[_RESULTS] = {}


_RESULTS = pytest.StashKey[dict[str, dict[str, Any]]]()


@pytest.hookimpl(tryfirst=True)
def pytest_runtest_setup(item: pytest.Item) -> None:
    chance.LEFT_TO_CHANCE = []


@pytest.hookimpl(tryfirst=True)
def pytest_runtest_makereport(item: pytest.Item, call: pytest.CallInfo[None]) -> None:
    """The picks go with the teardown's report, which has them all (and crosses to xdist's
    controller)."""
    if call.when != "teardown":
        return

    from vukery.flaky import picks_for_history

    picks = picks_for_history(chance.LEFT_TO_CHANCE or [], item.config.rootpath)
    item.user_properties.append((PICKS, picks))
    chance.LEFT_TO_CHANCE = None


def pytest_runtest_logreport(report: pytest.TestReport) -> None:
    if not _CONFIG or report.skipped:
        return

    results = _CONFIG[0].stash[_RESULTS]

    entry = results.setdefault(report.nodeid, {"failed": False, "picks": [], "ran": False})
    entry["failed"] = entry["failed"] or report.failed
    entry["ran"] = entry["ran"] or report.when == "call"
    for name, value in report.user_properties:
        if name == PICKS:
            entry["picks"] = value


# the session's config: pytest_runtest_logreport isn't given it
_CONFIG: list[pytest.Config] = []


@pytest.hookimpl(trylast=True)
def pytest_sessionstart(session: pytest.Session) -> None:
    _CONFIG[:] = [session.config]


def pytest_sessionfinish(session: pytest.Session) -> None:
    """The controller (not an xdist worker) adds this run to the history."""
    config = session.config
    if hasattr(config, "workerinput"):
        return

    results = config.stash[_RESULTS]
    if file := config.getoption("vukery_results"):
        passed = {spec: not entry["failed"] for spec, entry in results.items()}
        Path(file).write_text(json.dumps(passed))
    if not config.getoption("vukery_no_history") and (config.rootpath / "tests").is_dir():
        _record(config.rootpath, results)


def _record(root: Path, results: dict[str, Any]) -> None:
    """Each spec that ran (or failed), passed or not, in the machine's spec history."""
    from vukery.flaky import History, fingerprint

    history = History(root)
    code = fingerprint(root)
    for spec, entry in results.items():
        if entry["ran"] or entry["failed"]:
            history.record(spec, code, not entry["failed"], entry["picks"])
    history.save()


def pytest_terminal_summary(terminalreporter: Any, config: pytest.Config) -> None:
    """A failed spec that left picks to chance may have failed by chance: say so."""
    if hasattr(config, "workerinput"):
        return

    chancy = [
        spec
        for spec, entry in config.stash[_RESULTS].items()
        if entry["failed"] and entry["picks"]
    ]
    if not chancy:
        return

    terminalreporter.section("left to chance")
    for spec in chancy:
        picks = ", ".join(pick["where"] for pick in config.stash[_RESULTS][spec]["picks"])
        terminalreporter.write_line(f"{spec}: picks at {picks}")
    terminalreporter.write_line(
        "If one passes next time, vuk you hunts for the outcome it fails on. "
        "game.random(...) fixes a pick."
    )
