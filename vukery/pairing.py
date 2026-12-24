"""``vuk in CODE``: a game onto a machine that vukery-os's installer is setting up.

The installer's copy screen shows a pairing code, like ``4821-7730-a3f9``: the one-time password
of its ``install`` login (``4821-7730``), then the start of its SSH host key's fingerprint
(``a3f9``). ``vuk in`` finds the stick on the network (``vukery-installer.local``, or the address
given after the code) and checks its key against the code, so nothing else on the network can
pretend to be it. Then, over SSH, it sends what the installer asked for (its ``wants`` file):

- the game: the folder's files that git tracks or doesn't ignore, and ``.git``; with no git,
  everything but ``.venv``, ``log/``, ``data/`` and caches;
- your public SSH keys (``~/.ssh/*.pub``), to log in as vukery;
- and it brings back the machine's deploy key, to add to the game's repository.

Last, it tells the stick it's done, and the installer moves on. Everything goes through the
computer's own ``ssh``: nothing to install.
"""

import base64
import hashlib
import os
import re
import stat
import subprocess
import sys
import tarfile
import tempfile
from collections.abc import Iterator
from dataclasses import dataclass
from pathlib import Path
from typing import IO

STICK = "vukery-installer.local"
CODE = re.compile(r"^(\d{4})-?(\d{4})-?([0-9a-f]{4})$")

# left out of a game sent without git (with git, .gitignore says)
SKIPPED = frozenset(
    {
        ".venv",
        "log",
        "data",
        "site",
        "__pycache__",
        ".pytest_cache",
        ".ruff_cache",
        ".mypy_cache",
        ".coverage",
        ".DS_Store",
    }
)


class PairingError(Exception):
    """Something ``vuk in`` can't get past: said plainly, then it stops."""


@dataclass(frozen=True)
class Code:
    password: str
    fingerprint: str


def parse_code(text: str) -> Code:
    """``4821-7730-a3f9`` (dashes optional, any case) as its password and fingerprint."""
    match = CODE.match(text.strip().lower())
    if match is None:
        raise PairingError(
            f"{text} isn't a pairing code: it's like 4821-7730-a3f9, on the installer's screen"
        )

    first, second, fingerprint = match.groups()
    return Code(f"{first}-{second}", fingerprint)


def fingerprint(key: str) -> str:
    """A host key's (``ssh-ed25519 AAAA…``) fingerprint as the code shows it: the start of the
    SHA-256 of the key, in hex."""
    blob = base64.b64decode(key.split()[1])
    return hashlib.sha256(blob).hexdigest()[:4]


def game_files(folder: Path) -> list[Path]:
    """What's sent of a game, relative to its folder: what git tracks or doesn't ignore, and
    ``.git``; with no git, everything but what's ``SKIPPED``."""
    if not (folder / "config").is_dir():
        raise PairingError(f"{folder} isn't a game: it has no config/ folder")

    if (folder / ".git").exists():
        return _git_files(folder)
    return sorted(_walk(folder, folder))


def _git_files(folder: Path) -> list[Path]:
    listed = subprocess.run(
        ["git", "-C", str(folder), "ls-files", "-z", "--cached", "--others", "--exclude-standard"],
        capture_output=True,
        check=True,
    )
    names = [name for name in listed.stdout.decode().split("\0") if name]
    tracked = [Path(name) for name in names if (folder / name).is_file()]   # not deleted ones
    repo = [path.relative_to(folder) for path in (folder / ".git").rglob("*") if path.is_file()]
    return sorted({*tracked, *repo})


def _walk(folder: Path, top: Path) -> Iterator[Path]:
    for path in folder.iterdir():
        if path.name in SKIPPED:
            continue
        if path.is_dir() and not path.is_symlink():
            yield from _walk(path, top)
        elif path.is_file():
            yield path.relative_to(top)


def write_game(folder: Path, files: list[Path], into: IO[bytes]) -> None:
    """The game's files as a gzipped tar, as the stick unpacks it."""
    with tarfile.open(fileobj=into, mode="w|gz") as tar:
        for name in files:
            tar.add(folder / name, arcname=str(name), recursive=False)


def public_keys(home: Path) -> str:
    """Every public key in ``~/.ssh``, one per line."""
    keys = [path.read_text().strip() for path in sorted((home / ".ssh").glob("*.pub"))]
    return "".join(f"{key}\n" for key in keys if key)


class Stick:
    """The installer's ``install`` login, over the computer's ``ssh``, with the host key the
    code vouched for and the code's password."""

    def __init__(self, address: str, code: Code, scratch: Path) -> None:
        self.address, self.code, self.scratch = address, code, scratch
        self._known_hosts = scratch / "known_hosts"
        self._askpass = scratch / "askpass"

    def trust(self) -> None:
        """The stick's host key, if it's the one the code names: every later connection must
        show the same."""
        scanned = subprocess.run(
            ["ssh-keyscan", "-T", "10", "-t", "ed25519", self.address],
            capture_output=True,
            text=True,
            check=False,                    # nothing found is said below
        )
        # each key's line, "host ssh-ed25519 AAAA…"; newer ssh-keyscans also print a comment line
        # ("# host:22 SSH-2.0-OpenSSH…") before it
        keys = [
            line.split(maxsplit=1)[1]
            for line in scanned.stdout.splitlines()
            if " " in line and not line.startswith("#")
        ]
        if not keys:
            raise PairingError(
                f"Can't reach the installer at {self.address}. Is this computer on the same "
                "network? If its name isn't found, give the address the screen shows: "
                "vuk in CODE ADDRESS"
            )
        if fingerprint(keys[0]) != self.code.fingerprint:
            raise PairingError(
                f"The machine at {self.address} isn't the one on the screen (its key doesn't "
                "match the code): nothing was sent"
            )

        self._known_hosts.write_text(f"vukery-installer {keys[0]}\n")
        self._askpass.write_text('#!/bin/sh\nprintf "%s\\n" "$VUK_IN_PASSWORD"\n')
        self._askpass.chmod(stat.S_IRWXU)

    def run(self, command: str, stdin: bytes | None = None) -> bytes:
        """``command`` on the stick, in the login's home; its output."""
        done = subprocess.run(
            [*self._ssh(), command],
            input=stdin,
            capture_output=True,
            env=self._env(),
            check=False,
        )
        if done.returncode != 0:
            raise PairingError(
                f"The installer refused: {done.stderr.decode().strip() or 'no reason given'}"
            )
        return done.stdout

    def send(self, command: str) -> subprocess.Popen[bytes]:
        """``command`` on the stick, reading what's written to the returned process."""
        return subprocess.Popen(
            [*self._ssh(), command],
            stdin=subprocess.PIPE,
            stderr=subprocess.PIPE,
            env=self._env(),
        )

    def _ssh(self) -> list[str]:
        options = {
            "UserKnownHostsFile": str(self._known_hosts),
            "StrictHostKeyChecking": "yes",
            "HostKeyAlias": "vukery-installer",
            "PubkeyAuthentication": "no",
            "PreferredAuthentications": "password",
            "NumberOfPasswordPrompts": "1",
            "ConnectTimeout": "10",
        }
        flags = [part for name, value in options.items() for part in ("-o", f"{name}={value}")]
        return ["ssh", *flags, f"install@{self.address}"]

    def _env(self) -> dict[str, str]:
        return os.environ | {
            "SSH_ASKPASS": str(self._askpass),
            "SSH_ASKPASS_REQUIRE": "force",
            "DISPLAY": os.environ.get("DISPLAY", ":0"),
            "VUK_IN_PASSWORD": self.code.password,
        }


def pair(game_dir: Path, stick: Stick, home: Path) -> list[str]:
    """Send the stick what it wants; what happened, a line each."""
    stick.trust()
    wants = stick.run("cat wants 2>/dev/null || true").decode().split()
    said = [
        *(_send_game(game_dir, stick) if "game" in wants else []),
        *(_send_keys(stick, home) if "keys" in wants else []),
        *(_deploy_key(stick) if "deploy" in wants else []),
    ]
    stick.run("touch done")
    return [*said, "Done: the installer carries on."]


def _send_game(game_dir: Path, stick: Stick) -> list[str]:
    files = game_files(game_dir)
    process = stick.send("rm -rf game && mkdir game && tar -xz -C game")
    assert process.stdin is not None
    write_game(game_dir, files, process.stdin)
    process.stdin.close()
    if process.wait() != 0:
        raise PairingError("The installer couldn't unpack the game")
    return [f"The game: {len(files)} files from {game_dir.resolve().name}"]


def _send_keys(stick: Stick, home: Path) -> list[str]:
    keys = public_keys(home)
    if not keys:
        return ["No SSH keys in ~/.ssh to send (ssh-keygen makes one)"]
    stick.run("cat > keys", keys.encode())
    return [f"Your SSH keys: {keys.count(chr(10))}, to log in as vukery"]


def _deploy_key(stick: Stick) -> list[str]:
    """The machine's own key, for the game's repo to let it pull."""
    key = stick.run("cat deploy-key.pub").decode().strip()
    repo = stick.run("cat deploy-for 2>/dev/null || true").decode().strip()
    said = [
        f"The machine's deploy key, to add read-only to {repo or 'the game repo'}:",
        f"  {key}",
    ]
    if "github.com" in repo:
        said.append("  (GitHub: the repo's Settings > Deploy keys > Add deploy key)")
    return said


def main(game_dir: Path, code_text: str, address: str | None) -> int:
    try:
        code = parse_code(code_text)
        with tempfile.TemporaryDirectory(prefix="vuk-in-") as scratch:
            stick = Stick(address or STICK, code, Path(scratch))
            said = pair(game_dir, stick, Path.home())
    except PairingError as e:
        print(f"vuk in: {e}", file=sys.stderr)
        return 1

    print("\n".join(said))
    return 0
