"""``vuk up`` and ``vuk off``: run a machine's game as a systemd service, on Linux.

``vuk up`` installs a service that runs ``vuk us`` in production when the
machine boots (once its display is up), keeps the screen from blanking, and
starts the game again if it stops. It also installs udev rules so
ModemManager leaves the FAST boards' serial ports alone. ``vuk off`` stops it;
``vuk off --remove`` takes it all away. They use ``sudo``, so they may ask for
your password. ``--print`` shows the files instead.
"""

import getpass
import os
import shutil
import subprocess
import sys
from collections.abc import Callable, Sequence
from dataclasses import dataclass
from pathlib import Path

from vukery.platforms.fast.fast_defines import USB_IDS

SYSTEMD = Path("/etc/systemd/system")
UDEV = Path("/etc/udev/rules.d")
UDEV_RULES = "99-vukery.rules"

Run = Callable[[Sequence[str], str | None], int]   # (command, its input) -> exit code


@dataclass(frozen=True)
class Service:
    """What the service runs: a game folder, as a user, with uv."""

    game_dir: Path
    user: str
    home: Path
    uid: int
    uv: str

    @property
    def name(self) -> str:
        return f"vukery-{self.game_dir.name}"

    @property
    def unit_path(self) -> Path:
        return SYSTEMD / f"{self.name}.service"

    def unit(self) -> str:
        return f"""# Made by `vuk up` (vukery). `vuk off` stops it, `vuk off --remove` takes it away.
[Unit]
Description={self.game_dir.name} (vukery)
After=graphical.target sound.target

[Service]
Type=simple
User={self.user}
WorkingDirectory={self.game_dir}
Environment=VUK_ENV=production
Environment=HOME={self.home}
Environment=DISPLAY=:0
Environment=XAUTHORITY={self.home}/.Xauthority
Environment=XDG_RUNTIME_DIR=/run/user/{self.uid}
Environment=PULSE_SERVER=unix:/run/user/{self.uid}/pulse/native
# wait for the display, then keep the screen from blanking
ExecStartPre=/bin/sh -c 'until [ -S /tmp/.X11-unix/X0 ]; do sleep 1; done'
ExecStartPre=-/usr/bin/xset s off -dpms s noblank
ExecStart={self.uv} run vuk us
Restart=always
RestartSec=3
# vuk us stops cleanly on SIGTERM
TimeoutStopSec=10

[Install]
WantedBy=graphical.target
"""


def udev_rules() -> str:
    """Keep ModemManager off the FAST boards' serial ports (it probes new ports with AT commands)."""
    lines = ["# Made by `vuk up` (vukery): ModemManager leaves the pinball boards' serial ports alone."]
    for (vid, pid), (_, description) in USB_IDS.items():
        lines.append(f'# {description}\nSUBSYSTEM=="tty", ATTRS{{idVendor}}=="{vid:04x}", '
                     f'ATTRS{{idProduct}}=="{pid:04x}", ENV{{ID_MM_DEVICE_IGNORE}}="1"')
    return "\n".join(lines) + "\n"


def for_this_user(game_dir: Path) -> Service:
    uv = shutil.which("uv") or str(Path.home() / ".local" / "bin" / "uv")
    return Service(game_dir=game_dir.resolve(), user=getpass.getuser(), home=Path.home(), uid=os.getuid(), uv=uv)


def _run(command: Sequence[str], text: str | None = None) -> int:
    """Run a command, showing it. With ``text``, that's its input (and its output isn't shown)."""
    print("$", " ".join(command))
    return subprocess.run(list(command), input=text, text=True, check=False,
                          stdout=subprocess.DEVNULL if text is not None else None).returncode


def _install(path: Path, text: str, run: Run) -> int:
    """Write a root-owned file: ``sudo tee``."""
    return run(["sudo", "tee", str(path)], text)


def _linux_only(command: str) -> int | None:
    if sys.platform.startswith("linux"):
        return None
    print(f"vuk {command}: a service is for a Linux machine. Here, run the game with `vuk us`.",
          file=sys.stderr)
    return 1


def up(game_dir: Path, status: bool = False, show: bool = False, run: Run = _run) -> int:
    """Install and start the service (or show its status, or print its files)."""
    service = for_this_user(game_dir)
    if show:
        print(f"# {service.unit_path}\n{service.unit()}\n# {UDEV / UDEV_RULES}\n{udev_rules()}")
        return 0
    if (refused := _linux_only("up")) is not None:
        return refused
    if status:
        return run(["systemctl", "status", "--no-pager", service.name], None)
    if not (game_dir / "config").is_dir():
        print(f"vuk up: {game_dir} has no config/ folder. Is this a vukery game?", file=sys.stderr)
        return 1
    steps: list[Callable[[], int]] = [
        lambda: _install(service.unit_path, service.unit(), run),
        lambda: _install(UDEV / UDEV_RULES, udev_rules(), run),
        lambda: run(["sudo", "udevadm", "control", "--reload-rules"], None),
        lambda: run(["sudo", "systemctl", "daemon-reload"], None),
        lambda: run(["sudo", "systemctl", "enable", "--now", service.name], None),
        lambda: run(["sudo", "systemctl", "restart", service.name], None),   # a changed game starts afresh
    ]
    for step in steps:
        if (code := step()) != 0:
            return code
    print(f"{service.name} is running, and starts with the machine. `vuk up --status` shows it; "
          f"`journalctl -u {service.name} -f` follows it; `vuk off` stops it.")
    return 0


def off(game_dir: Path, remove: bool = False, run: Run = _run) -> int:
    """Stop the service (it starts again at the next boot), or take it away."""
    if (refused := _linux_only("off")) is not None:
        return refused
    service = for_this_user(game_dir)
    if not remove:
        code = run(["sudo", "systemctl", "stop", service.name], None)
        if code == 0:
            print(f"{service.name} is stopped. It starts again at the next boot (or `vuk up`); "
                  "`vuk off --remove` takes it away.")
        return code
    for command in (["sudo", "systemctl", "disable", "--now", service.name],
                    ["sudo", "rm", "-f", str(service.unit_path), str(UDEV / UDEV_RULES)],
                    ["sudo", "systemctl", "daemon-reload"],
                    ["sudo", "udevadm", "control", "--reload-rules"]):
        if (code := run(command, None)) != 0:
            return code
    print(f"{service.name} is gone. `vuk up` puts it back.")
    return 0
