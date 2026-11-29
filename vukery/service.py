"""``vuk on`` and ``vuk off``: set a Linux machine up to run its game from boot.

``vuk on``, once, in the game folder, does everything; a game needs no setup
files of its own:

- **the service:** ``vuk us`` in production, as you, once the display is up,
  with the screen kept from blanking, started again if it stops;
- **udev rules:** ModemManager leaves the FAST boards' serial ports alone;
- **the serial ports:** you join the ``dialout`` group (if you aren't in it);
- **auto-login:** with lightdm (Xubuntu's), the machine logs you in to the
  desktop at boot, with no mouse cursor and no screen blanking. With another
  login manager, it says to turn auto-login on in its settings.

``vuk off`` stops the game; ``vuk off --remove`` takes away all it installed
(the group membership stays). They use ``sudo``, so they may ask for your
password. ``vuk on --print`` shows the files instead.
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
LIGHTDM = Path("/etc/lightdm")
AUTOLOGIN = LIGHTDM / "lightdm.conf.d" / "50-vukery.conf"
XSESSIONS = Path("/usr/share/xsessions")

Run = Callable[[Sequence[str], str | None], int]   # (command, its input) -> exit code


@dataclass(frozen=True)
class Service:
    """What the service runs: a game folder, as a user, with uv."""

    game_dir: Path
    user: str
    home: Path
    uid: int
    uv: str
    groups: tuple[str, ...] = ()        # the user's groups
    lightdm: bool = False               # the machine logs in with lightdm
    sessions: tuple[str, ...] = ()      # the desktop sessions it has (/usr/share/xsessions)
    broken_lightdm_conf: bool = False   # /etc/lightdm/lightdm.conf links to a file that's gone

    @property
    def name(self) -> str:
        return f"vukery-{self.game_dir.name}"

    @property
    def unit_path(self) -> Path:
        return SYSTEMD / f"{self.name}.service"

    def unit(self) -> str:
        return f"""# Made by `vuk on` (vukery). `vuk off` stops it, `vuk off --remove` takes it away.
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


    def session(self) -> str | None:
        """The desktop to log in to: Xubuntu's if it's there, the only one if there's one."""
        if "xubuntu" in self.sessions:
            return "xubuntu"
        return self.sessions[0] if len(self.sessions) == 1 else None

    def autologin(self) -> str:
        session = self.session()
        return f"""# Made by `vuk on` (vukery): log in to the desktop at boot, so the game has its display.
[Seat:*]
autologin-user={self.user}
autologin-user-timeout=0
{f"autologin-session={session}" + chr(10) if session else ""}# no mouse cursor, no screen blanking
xserver-command=X -nocursor -s 0 -dpms
"""


def udev_rules() -> str:
    """Keep ModemManager off the FAST boards' serial ports (it probes new ports with AT commands)."""
    lines = ["# Made by `vuk on` (vukery): ModemManager leaves the pinball boards' serial ports alone."]
    for (vid, pid), (_, description) in USB_IDS.items():
        lines.append(f'# {description}\nSUBSYSTEM=="tty", ATTRS{{idVendor}}=="{vid:04x}", '
                     f'ATTRS{{idProduct}}=="{pid:04x}", ENV{{ID_MM_DEVICE_IGNORE}}="1"')
    return "\n".join(lines) + "\n"


def for_this_user(game_dir: Path) -> Service:
    import grp

    user = getpass.getuser()
    uv = shutil.which("uv") or str(Path.home() / ".local" / "bin" / "uv")
    groups = tuple(grp.getgrgid(gid).gr_name for gid in os.getgrouplist(user, os.getgid()))
    sessions = tuple(sorted(path.stem for path in XSESSIONS.glob("*.desktop"))) if XSESSIONS.is_dir() else ()
    conf = LIGHTDM / "lightdm.conf"
    return Service(game_dir=game_dir.resolve(), user=user, home=Path.home(), uid=os.getuid(), uv=uv,
                   groups=groups, lightdm=LIGHTDM.is_dir(), sessions=sessions,
                   broken_lightdm_conf=conf.is_symlink() and not conf.exists())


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


def on(game_dir: Path, status: bool = False, show: bool = False, run: Run = _run,
       machine: Service | None = None) -> int:
    """Set the machine up and start the game (or show its status, or print the files)."""
    service = machine or for_this_user(game_dir)
    if show:
        print(f"# {service.unit_path}\n{service.unit()}\n# {UDEV / UDEV_RULES}\n{udev_rules()}")
        if service.lightdm:
            print(f"# {AUTOLOGIN}\n{service.autologin()}")
        return 0
    if (refused := _linux_only("on")) is not None:
        return refused
    if status:
        return run(["systemctl", "status", "--no-pager", service.name], None)
    if not (game_dir / "config").is_dir():
        print(f"vuk on: {game_dir} has no config/ folder. Is this a vukery game?", file=sys.stderr)
        return 1
    steps: list[Callable[[], int]] = []
    if "dialout" not in service.groups:                     # the serial ports (from the next login)
        steps.append(lambda: run(["sudo", "usermod", "-aG", "dialout", service.user], None))
    if service.broken_lightdm_conf:                         # e.g. a game's old setup files, since removed
        steps.append(lambda: run(["sudo", "rm", str(LIGHTDM / "lightdm.conf")], None))
    if service.lightdm:                                     # the desktop, so the game has a display
        steps += [
            lambda: run(["sudo", "groupadd", "-f", "-r", "autologin"], None),
            lambda: run(["sudo", "gpasswd", "-a", service.user, "autologin"], None),
            lambda: run(["sudo", "mkdir", "-p", str(AUTOLOGIN.parent)], None),
            lambda: _install(AUTOLOGIN, service.autologin(), run),
        ]
    steps += [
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
    print(f"{service.name} is running, and starts with the machine. `vuk on --status` shows it; "
          f"`journalctl -u {service.name} -f` follows it; `vuk off` stops it.")
    if not service.lightdm:
        print("This machine doesn't log in with lightdm: turn on auto-login in its login settings, "
              "so the desktop (and the game's display) comes up at boot.")
    if "dialout" not in service.groups:
        print("You've joined the dialout group for the serial ports: reboot (or log in again) for it to count.")
    return 0


def off(game_dir: Path, remove: bool = False, run: Run = _run, machine: Service | None = None) -> int:
    """Stop the service (it starts again at the next boot), or take it away."""
    if (refused := _linux_only("off")) is not None:
        return refused
    service = machine or for_this_user(game_dir)
    if not remove:
        code = run(["sudo", "systemctl", "stop", service.name], None)
        if code == 0:
            print(f"{service.name} is stopped. It starts again at the next boot (or `vuk on`); "
                  "`vuk off --remove` takes it away.")
        return code
    for command in (["sudo", "systemctl", "disable", "--now", service.name],
                    ["sudo", "rm", "-f", str(service.unit_path), str(UDEV / UDEV_RULES), str(AUTOLOGIN)],
                    ["sudo", "systemctl", "daemon-reload"],
                    ["sudo", "udevadm", "control", "--reload-rules"]):
        if (code := run(command, None)) != 0:
            return code
    print(f"{service.name} is gone. `vuk on` puts it back.")
    return 0
