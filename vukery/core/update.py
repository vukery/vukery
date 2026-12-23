"""Updating a game from git: the maintenance menu's UPDATE, and ``vuk update``.

A game folder that's a git checkout moves forward to its newest release (the highest tag like
``v0.3.17``), or, in a repo with no releases yet, to the tip of ``main``. Only forward: a
checkout with changes of its own, or already past that commit, stays as it is. Then
``uv sync --locked`` installs what the new version locks (a newer vukery, say); if that fails,
the checkout goes back to the commit it was on, and its packages with it. Either way, what it
wrote goes to the disk before it says it's done: a machine is often switched off at the wall
right after, and a game half written won't start.

It fetches from ``origin`` as the checkout has it. A GitHub, GitLab or Bitbucket SSH address
(``git@github.com:you/game.git``) that fails is tried again over https: a game sent from a
computer that clones over SSH works on a machine with no key of its own, if its repo is public.

Settings, audits and high scores are in ``data/``, which games leave out of git: an update
never touches them.

On a machine that runs vukery-os, ``update_os`` then updates the system too: ``vukery-os update``
(which vukery-os lets the game's user run with ``sudo``, and nothing else) downloads the newest
release into its other slot, and the next power-on runs it, or ``reboot`` now (vukery-os lets the
game's user run ``systemctl reboot`` too).
"""

from __future__ import annotations

import asyncio
import os
import re
import shutil
from collections.abc import Callable, Sequence
from dataclasses import dataclass
from pathlib import Path

from vukery.core.log import get_logger

RELEASE = re.compile(r"v\d+(\.\d+)*")     # v0.3.17, not v1.0.0-rc1
BRANCH = "main"                           # what a repo with no releases follows
GIT_SECONDS = 30.0
FETCH_SECONDS = 90.0
SYNC_SECONDS = 600.0                      # a new vukery and its packages, on a slow network
VUKERY_OS = Path("/usr/bin/vukery-os")    # there on a machine that runs vukery-os
SUDO = ("sudo", "--non-interactive")      # never waits for a password: fails instead
OS_SECONDS = 1800.0                       # a whole system, on a slow network
OS_READY = re.compile(r"vukery-os (\S+) is ready")
SYSTEMCTL = "/usr/bin/systemctl"
# git@github.com:you/game.git, or ssh://git@github.com/you/game.git: the hosts that serve https too
SSH_ADDRESS = re.compile(
    r"^(?:ssh://)?git@(?P<host>github\.com|gitlab\.com|bitbucket\.org)[:/](?P<path>.+?)(?:\.git)?/?$",
)

log = get_logger("update")


@dataclass(frozen=True)
class Update:
    """How it went: ``message`` is short, for the display; ``changed``: there's a new version to
    run."""

    message: str
    changed: bool = False


def uv_sync() -> list[str]:
    """``uv sync --locked`` with the uv running this game (``uv run`` names it in ``UV``). It
    compiles what it installs, so the game's next start doesn't (seconds, on a small computer)."""
    uv = os.environ.get("UV") or shutil.which("uv") or str(Path.home() / ".local" / "bin" / "uv")
    return [uv, "sync", "--locked", "--compile-bytecode"]


async def update(
    game_dir: Path,
    sync: Sequence[str] | None = None,
    progress: Callable[[str], None] | None = None,
) -> Update:
    """Bring ``game_dir`` up to its newest release (or ``main``'s tip, with no releases).
    ``sync`` is the command that installs its packages (``uv sync --locked``); ``progress`` hears
    each step, for the display."""
    tell = progress or _quiet

    if not (game_dir / ".git").exists():
        return Update("NOT FROM GIT")
    code, changes = await _git(game_dir, "status", "--porcelain", "--untracked-files=no")
    if code:
        return _failed("git status", changes)
    if changes:
        log.warning("Not updating: the game has changes of its own:\n%s", changes)
        return Update("LOCAL CHANGES")

    tell("FETCHING")
    if not await _did_fetch(game_dir):
        return Update("CAN'T REACH GIT")

    target = await _target(game_dir)
    if target is None:
        return Update("NO RELEASES")
    ref, name = target
    head = await _commit(game_dir, "HEAD")
    goal = await _commit(game_dir, ref)
    if head == goal:
        return Update(f"UP TO DATE: {name}")
    code, _ = await _git(game_dir, "merge-base", "--is-ancestor", "HEAD", ref)
    if code:
        log.warning("Not updating: the game is past %s, or apart from it", name)
        return Update(f"AHEAD OF {name}")

    code, output = await _git(game_dir, "merge", "--ff-only", "--quiet", ref)
    if code:
        return _failed("git merge", output)

    tell("INSTALLING")
    command = list(sync or uv_sync())
    code, output = await _run(command, SYNC_SECONDS, cwd=game_dir)
    if code:
        log.error("%s failed, going back to %s:\n%s", " ".join(command), head[:7], output)
        await _git(game_dir, "reset", "--hard", "--quiet", head)
        await _run(command, SYNC_SECONDS, cwd=game_dir)
        await _to_disk()
        return Update("UPDATE FAILED")

    await _to_disk()
    log.info("Updated %s to %s (%s)", game_dir.name, name, goal[:7])
    return Update(name, changed=True)


async def update_os(
    program: Path = VUKERY_OS,
    sudo: Sequence[str] = SUDO,
    progress: Callable[[str], None] | None = None,
) -> Update | None:
    """Download vukery-os's newest release into its other slot, for the next power-on. None: the
    machine doesn't run vukery-os. ``changed``: there's a new one to power on into."""
    if not program.exists():
        return None

    (progress or _quiet)("UPDATING VUKERY-OS")
    code, output = await _run([*sudo, str(program), "update"], OS_SECONDS)
    ready = OS_READY.search(output)
    match code:
        case 0 if ready:
            log.info("vukery-os %s is ready: the next power-on runs it", ready[1])
            return Update(f"OS {ready[1]} AT POWER-ON", changed=True)
        case 0:
            return Update("OS UP TO DATE")
        case _ if "password is required" in output:
            log.warning(
                "Can't update vukery-os: this one doesn't let the game run vukery-os update "
                "(a newer one does). Update it once over SSH: sudo vukery-os update"
            )
            return Update("OS NEEDS SSH")
        case _:
            log.error("vukery-os update failed:\n%s", output)
            return Update("OS UPDATE FAILED")


async def reboot(sudo: Sequence[str] = SUDO, systemctl: str = SYSTEMCTL) -> bool:
    """Reboot the machine, into a new vukery-os. False: it can't (an older vukery-os)."""
    code, output = await _run([*sudo, systemctl, "reboot"], GIT_SECONDS)
    if code:
        log.warning("Can't reboot: %s", output)
    return code == 0


def _quiet(_step: str) -> None:
    pass


async def _to_disk() -> None:
    """What's been written, on the disk now: not seconds later, after the power's gone."""
    await asyncio.to_thread(os.sync)


async def _target(game_dir: Path) -> tuple[str, str] | None:
    """The newest release tag, or ``origin/main`` with none: its ref, and its name to show."""
    _, tags = await _git(game_dir, "tag", "--list", "v*", "--sort=-v:refname")
    releases = [tag for tag in tags.splitlines() if RELEASE.fullmatch(tag)]

    if releases:
        return f"refs/tags/{releases[0]}", releases[0]
    branch = f"origin/{BRANCH}"
    code, commit = await _git(game_dir, "rev-parse", "--verify", "--quiet", f"{branch}^{{commit}}")
    if code:
        return None
    return branch, f"{BRANCH} {commit[:7]}"


async def _commit(game_dir: Path, ref: str) -> str:
    _, commit = await _git(game_dir, "rev-parse", f"{ref}^{{commit}}")
    return commit


def _failed(step: str, output: str) -> Update:
    log.error("%s failed: %s", step, output)
    return Update("GIT FAILED")


def https_address(address: str) -> str | None:
    """A GitHub, GitLab or Bitbucket SSH address as https (``https://github.com/you/game.git``);
    None for any other."""
    match SSH_ADDRESS.match(address.strip()):
        case None:
            return None
        case found:
            return f"https://{found['host']}/{found['path']}.git"


async def _did_fetch(game_dir: Path) -> bool:
    """Fetch origin's branches and tags; over https if its SSH address can't be reached."""
    fetch = ("fetch", "--quiet", "--tags", "--force")
    code, output = await _git(game_dir, *fetch, "origin", seconds=FETCH_SECONDS)
    if not code:
        return True

    _, address = await _git(game_dir, "remote", "get-url", "origin")
    https = https_address(address)
    if https is None:
        log.warning("Can't fetch: %s", output)
        return False

    log.info("Can't fetch over SSH (%s): trying %s", output.strip(), https)
    branches = "+refs/heads/*:refs/remotes/origin/*"
    code, output = await _git(game_dir, *fetch, https, branches, seconds=FETCH_SECONDS)
    if code:
        log.warning("Can't fetch over https either: %s", output)
    return not code


async def _git(game_dir: Path, *args: str, seconds: float = GIT_SECONDS) -> tuple[int, str]:
    return await _run(["git", "-C", str(game_dir), *args], seconds)


async def _run(command: Sequence[str], seconds: float, cwd: Path | None = None) -> tuple[int, str]:
    """Run ``command`` with nobody to answer a prompt: its exit code and its output."""
    environment = {**os.environ, "GIT_TERMINAL_PROMPT": "0"}
    # no prompts, but a host it hasn't seen yet (GitHub, on a machine set up by hand) is trusted
    environment.setdefault(
        "GIT_SSH_COMMAND",
        "ssh -o BatchMode=yes -o StrictHostKeyChecking=accept-new",
    )

    try:
        process = await asyncio.create_subprocess_exec(
            *command,
            cwd=cwd,
            env=environment,
            stdin=asyncio.subprocess.DEVNULL,
            stdout=asyncio.subprocess.PIPE,
            stderr=asyncio.subprocess.STDOUT,
        )
    except OSError as e:
        return 127, f"{command[0]}: {e}"
    try:
        output, _ = await asyncio.wait_for(process.communicate(), seconds)
    except TimeoutError:
        process.kill()
        await process.wait()
        return 124, f"{command[0]}: no answer in {seconds:.0f}s"
    code = process.returncode if process.returncode is not None else 1
    return code, output.decode(errors="replace").strip()
