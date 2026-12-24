"""``vuk me --from ADDRESS``: the vuk me dashboard, watching a machine that's running.

The machine's media server only listens on its own ``127.0.0.1``, so nothing is opened on the
network: ``ssh`` forwards a free port here to it, as the ``vukery`` user (vukery-os's), and the
dashboard connects through it. It shows the switches, coils, lights, modes and displays as the
machine has them, and sends nothing: switches come from the machine's hardware, and its coils
never fire from a dashboard. It plays no sound (the machine does).

The dashboard draws the displays from this copy of the game (the same release as the machine's,
for them to match). With no ``ADDRESS``, the machine is the game folder's name, ``.local``.
"""

from __future__ import annotations

import socket
import subprocess
import sys
import time
from collections.abc import Generator
from contextlib import contextmanager
from pathlib import Path

from vukery.core.config import load_game_config
from vukery.core.errors import ConfigError
from vukery.media import protocol

USER = "vukery"             # vukery-os's
TUNNEL_SECONDS = 60         # for ssh to connect (and ask for a password, if it must)


def main(game_dir: Path, address: str | None) -> int:
    game_dir = game_dir.resolve()
    address = address or f"{game_dir.name}.local"
    remote_port = _machine_port(game_dir)
    if remote_port is None:
        return 1
    with _tunnel(address, remote_port) as (tunnel, local_port):
        try:
            return _watch(game_dir, address, local_port, tunnel)
        except KeyboardInterrupt:
            return 0


@contextmanager
def _tunnel(address: str, remote_port: int) -> Generator[tuple[subprocess.Popen[bytes], int]]:
    """ssh, forwarding a free port here to the machine's media server, until it's done: it, and
    the port."""
    local_port = _free_port()
    print(f"Connecting to {address}…")
    tunnel = subprocess.Popen(
        [
            "ssh",
            "-N",
            "-o",
            "ExitOnForwardFailure=yes",
            "-o",
            "ServerAliveInterval=5",
            "-L",
            f"{local_port}:127.0.0.1:{remote_port}",
            f"{USER}@{address}",
        ],
    )
    try:
        yield tunnel, local_port
    finally:
        tunnel.terminate()
        tunnel.wait()


def _watch(game_dir: Path, address: str, port: int, tunnel: subprocess.Popen[bytes]) -> int:
    """The dashboard, once the tunnel's up, until it's closed."""
    if not _is_open(port, tunnel):
        print(f"vuk me: can't reach {address} over ssh", file=sys.stderr)
        return 1
    print(f"Watching {address}. Close the dashboard to stop.")
    dashboard = subprocess.Popen(
        [
            sys.executable,
            "-m",
            "vukery.dashboard",
            str(port),
            "--watch",
            str(game_dir),
        ],
    )
    return dashboard.wait()


def _machine_port(game_dir: Path) -> int | None:
    """The media server's port, as the machine's config (production) has it: None (and why) if
    it doesn't load."""
    try:
        config = load_game_config(game_dir, "production")
    except ConfigError as e:
        print(f"vuk me: {e}", file=sys.stderr)
        return None
    return int(config.section("media").get("port", protocol.DEFAULT_PORT))


def _free_port() -> int:
    with socket.socket() as sock:
        sock.bind(("127.0.0.1", 0))
        return int(sock.getsockname()[1])


def _is_open(port: int, tunnel: subprocess.Popen[bytes]) -> bool:
    """The tunnel is up: its port here takes a connection (ssh may ask for a password first)."""
    deadline = time.monotonic() + TUNNEL_SECONDS
    while time.monotonic() < deadline and tunnel.poll() is None:
        try:
            with socket.create_connection(("127.0.0.1", port), timeout=1):
                return True
        except OSError:
            time.sleep(0.3)
    return False
