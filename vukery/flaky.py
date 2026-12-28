"""Flaky specs: ones that pass and fail with the same code, because of chance.

The specs' plugin keeps each spec's recent results in ``tests/log/specs.json``,
with a fingerprint of the code they ran against and the picks the spec left to
chance (``machine.random`` calls no ``game.random(...)`` fixed). A spec that has
both passed and failed against one fingerprint is flaky. ``vuk you`` then hunts
for the outcome it fails on: it runs the spec once for each outcome of each pick
(every option of a choice, both answers of a chance, a range's ends and middle),
and says which one breaks it and how the spec can fix the pick. Every spec that
picks at one place is run in one go, once for each of its outcomes.

A hunt's finding is kept with the fingerprint, so the same code isn't hunted twice.
"""

import hashlib
import json
import subprocess
import sys
import tempfile
from collections.abc import Callable, Iterable, Iterator
from dataclasses import dataclass
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

RUNS_KEPT = 20                  # results per spec
# a spec's other picks are still left to chance while one is hunted, so an outcome it fails on is
# run again on its own: it's the finding only if it fails every time
CONFIRM = 3
CODE = (".py", ".yaml", ".yml", ".toml")
NOT_CODE = {"log", "data", "site", "assets", "node_modules", "__pycache__"}


def history_file(root: Path) -> Path:
    return root / "tests" / "log" / "specs.json"


def fingerprint(root: Path) -> str:
    """The code the specs ran against: every Python, YAML and TOML file under ``root`` (not
    logs, data or hidden folders), and vukery's version."""
    from vukery import __version__

    digest = hashlib.sha256(__version__.encode())
    for path in sorted(_code(root)):
        digest.update(str(path.relative_to(root)).encode())
        digest.update(path.read_bytes())
    return digest.hexdigest()[:16]


def _code(folder: Path) -> Iterator[Path]:
    for path in folder.iterdir():
        if path.name.startswith(".") or path.name in NOT_CODE:
            continue
        if path.is_dir():
            yield from _code(path)
        elif path.suffix in CODE:
            yield path


@dataclass(frozen=True)
class Finding:
    """What a hunt found: the outcome a spec fails on, and one it passes with."""

    where: str
    call: str
    fails_on: Any
    passes_on: Any


class History:
    """``tests/log/specs.json``: each spec's recent results, its picks, and what hunts found."""

    def __init__(self, root: Path):
        self.root = root
        self.file = history_file(root)
        data: dict[str, Any] = {}
        if self.file.is_file():
            try:
                data = json.loads(self.file.read_text())
            except json.JSONDecodeError:
                data = {}       # a broken file starts over: it's only history
        self.specs: dict[str, dict[str, Any]] = data.get("specs", {})

    def record(self, spec: str, code: str, passed: bool, picks: list[dict[str, Any]]) -> None:
        entry = self.specs.setdefault(spec, {"runs": [], "picks": [], "hunted": {}})
        entry["runs"] = [*entry["runs"], [code, "passed" if passed else "failed"]][-RUNS_KEPT:]
        if picks:
            entry["picks"] = picks

    def save(self) -> None:
        self.file.parent.mkdir(parents=True, exist_ok=True)
        data = {"saved": datetime.now(UTC).isoformat(timespec="seconds"), "specs": self.specs}
        self.file.write_text(json.dumps(data, indent=1, sort_keys=True))

    def results(self, spec: str, code: str) -> list[str]:
        return [result for at, result in self.specs.get(spec, {}).get("runs", []) if at == code]

    def flaky(self, code: str) -> list[str]:
        """The specs that have both passed and failed against this code."""
        return sorted(
            spec for spec in self.specs if {"passed", "failed"} <= set(self.results(spec, code))
        )

    def picks(self, spec: str) -> list[dict[str, Any]]:
        return self.specs.get(spec, {}).get("picks", [])

    def hunted(self, spec: str, code: str) -> dict[str, Any] | None:
        return self.specs.get(spec, {}).get("hunted", {}).get(code)

    def found(self, spec: str, code: str, finding: Finding | None) -> None:
        entry = self.specs.setdefault(spec, {"runs": [], "picks": [], "hunted": {}})
        entry["hunted"] = {code: {"finding": finding.__dict__ if finding else None}}


def picks_for_history(picks: Iterable[Any], root: Path) -> list[dict[str, Any]]:
    """A spec's picks, once per place, with paths from ``root`` and each outcome once, as JSON.
    A pick whose outcomes aren't JSON can't be hunted, so it isn't kept."""
    kept: dict[str, dict[str, Any]] = {}
    for pick in picks:
        try:
            outcomes = list(dict.fromkeys(json.dumps(outcome) for outcome in pick.outcomes))
        except TypeError:
            continue
        where = _relative(pick.where, root)
        # a choice offers each outcome once, however many tickets it has
        call = f"choice of {len(outcomes)}" if pick.call.startswith("choice") else pick.call
        kept.setdefault(where, {"where": where, "call": call, "outcomes": outcomes})
    return list(kept.values())


def _relative(where: str, root: Path) -> str:
    path, _, line = where.rpartition(":")
    try:
        return f"{Path(path).relative_to(root)}:{line}"
    except ValueError:
        return where


# run(where, outcome, specs): which of the specs pass with every pick at ``where`` giving it
Run = Callable[[str, str, list[str]], dict[str, bool]]


def hunt(specs: dict[str, list[dict[str, Any]]], run: Run) -> dict[str, Finding | None]:
    """For each place the specs pick at, and each of its outcomes, run every spec that picks
    there (``run``, in one go). A spec's finding: the first of its picks with an outcome it
    fails on and one it passes with."""
    places = _places(specs)
    passed: dict[tuple[str, str], dict[str, bool]] = {}
    for where, place in places.items():
        for outcome in place["outcomes"]:
            passed[where, outcome] = run(where, outcome, place["specs"])

    return {spec: _finding(spec, picks, passed, run) for spec, picks in specs.items()}


def _places(specs: dict[str, list[dict[str, Any]]]) -> dict[str, dict[str, Any]]:
    """Each place the specs pick at: its call, the specs that pick there, and every spec's
    outcomes (one line can pick from other choices in each spec: words picked at random)."""
    places: dict[str, dict[str, Any]] = {}
    for spec, picks in specs.items():
        for pick in picks:
            place = places.setdefault(pick["where"], {**pick, "outcomes": [], "specs": []})
            place["outcomes"] += [o for o in pick["outcomes"] if o not in place["outcomes"]]
            place["specs"].append(spec)
    return places


def _finding(
    spec: str,
    picks: list[dict[str, Any]],
    passed: dict[tuple[str, str], dict[str, bool]],
    run: Run,
) -> Finding | None:
    """The first outcome the spec fails on every time, at a place where another passes."""
    for pick in picks:
        where = pick["where"]
        results = {outcome: passed[where, outcome].get(spec, False) for outcome in pick["outcomes"]}
        passes = [outcome for outcome, ok in results.items() if ok]
        if not passes:
            continue

        for outcome in (outcome for outcome, ok in results.items() if not ok):
            if not any(run(where, outcome, [spec]).get(spec, False) for _ in range(CONFIRM)):
                return Finding(where, pick["call"], json.loads(outcome), json.loads(passes[0]))
    return None


def run_with_outcome(root: Path, parallel: bool) -> Run:
    """How ``vuk you`` runs specs with one pick's outcome fixed: pytest, keeping no history, and
    reading which passed from the file the plugin writes."""

    def run(where: str, outcome: str, specs: list[str]) -> dict[str, bool]:
        path, _, line = where.rpartition(":")
        absolute = f"{(root / path).resolve()}:{line}"
        workers = ["-n", "auto"] if parallel and len(specs) > 1 else ["-n", "0"] if parallel else []
        with tempfile.TemporaryDirectory(prefix="vukery-hunt-") as folder:
            results = Path(folder) / "results.json"
            command = [
                sys.executable,
                "-m",
                "pytest",
                "-q",
                "-p",
                "no:cacheprovider",
                *workers,
                "--vukery-no-history",
                f"--vukery-outcome={absolute}={outcome}",
                f"--vukery-results={results}",
                *specs,
            ]
            subprocess.run(command, cwd=root, capture_output=True, check=False)
            if not results.is_file():
                return {}
            return json.loads(results.read_text())

    return run


def report(spec: str, results: list[str], finding: Finding | None, left: bool) -> str:
    """What to tell the game's author about a flaky spec."""
    passed, failed = results.count("passed"), results.count("failed")
    lines = [
        f"{spec} is flaky: it passed {passed} and failed {failed} "
        f"of {len(results)} runs with this code."
        if passed and failed
        else f"{spec} can fail by chance."
    ]
    match finding:
        case Finding(where=where, call=call, fails_on=fails_on, passes_on=passes_on):
            lines += [
                f"    It fails when the pick at {where} ({call}) gives {_written(fails_on)}.",
                f"    Fix it in the spec, before that pick: game.random({_written(passes_on)})",
            ]
        case None if left:
            lines.append(
                "    Every outcome of its picks passes on its own: it may need two at once. "
                "Fix each pick it leaves to chance with game.random(...)."
            )
        case None:
            lines.append(
                "    It leaves nothing to chance: look for time, or for a spec it depends on."
            )
    return "\n".join(lines)


def _written(value: Any) -> str:
    """A value as a spec would write it: strings in double quotes."""
    return json.dumps(value) if isinstance(value, str) else repr(value)
