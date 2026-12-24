"""``vuk on`` and ``vuk off``: set a Linux machine up to run its game from boot.

``vuk on``, once, in the game folder, does everything; a game needs no setup
files of its own:

- **the service:** ``vuk us`` in production, as you, once the display is up,
  with the screen kept from blanking, started again if it stops;
- **udev rules:** ModemManager leaves the FAST and CobraPin boards'
  serial ports alone;
- **legacy OPP boards** (``cobrapin: chains:`` with ``is_opp: true``): Linux's
  driver for a USB thermometer with the same ID is kept from taking them;
- **the serial ports:** you join the ``dialout`` group (if you aren't in it);
- **auto-login:** the machine logs you in to the desktop at boot, on Xorg,
  with no screen blanking: with lightdm (Xubuntu's), also with no mouse
  cursor; with GDM (Ubuntu's), Wayland is turned off and GNOME's idle
  blanking and lock screen with it. With another login manager, it says to
  turn auto-login on in its settings;
- **no password prompts:** Xubuntu's lock screens, updater and
  "Authentication is required" windows don't start, and when
  auto-login didn't work (a login manager tries it once, so a display that
  was slow to start leaves its sign-in screen up), it's tried again, up to
  three times a boot, before the game starts.

``vuk off`` stops the game; ``vuk off --remove`` takes away all it installed
(the group membership stays). They use ``sudo``, so they may ask for your
password. ``vuk on --print`` shows the files instead.
"""

import getpass
import os
import shutil
import subprocess
import sys
from collections.abc import Callable, Mapping, Sequence
from dataclasses import dataclass, field
from pathlib import Path
from typing import Literal

from vukery.core.config import load_game_config
from vukery.core.errors import VukeryError
from vukery.platforms.cobrapin.config import CobraPinConfig
from vukery.platforms.cobrapin.protocol import USB_IDS as COBRAPIN_USB_IDS
from vukery.platforms.fast.fast_defines import USB_IDS as FAST_USB_IDS

SYSTEMD = Path("/etc/systemd/system")
UDEV = Path("/etc/udev/rules.d")
UDEV_RULES = "99-vukery.rules"
BLACKLIST = Path("/etc/modprobe.d/vukery-legacy-opp.conf")
LIGHTDM = Path("/etc/lightdm")
AUTOLOGIN = LIGHTDM / "lightdm.conf.d" / "50-vukery.conf"
LOGIN = Path("/usr/local/lib/vukery-login.sh")
LOGIN_TRIES = Path("/run/vukery-login-tries")      # gone at the next boot
# What Xubuntu starts with the desktop that can ask for a password, by its file in
# /etc/xdg/autostart. Not nm-applet: a Wi-Fi password saved for one user needs it to connect.
PASSWORD_PROMPTS = (
    "xfce4-screensaver",                        # the lock screens
    "light-locker",
    "update-notifier",                          # what looks for updates
    "gnome-software-service",
    "polkit-gnome-authentication-agent-1",      # the "Authentication is required" windows
    "xfce-polkit",
    "lxpolkit",
)
XSESSIONS = Path("/usr/share/xsessions")
GDM_CONF = Path("/etc/gdm3/custom.conf")
GDM_BACKUP = GDM_CONF.with_name("custom.conf.vukery-backup")
# plus AutomaticLogin=<user>
GDM_DAEMON = {"AutomaticLoginEnable": "true", "WaylandEnable": "false"}

Run = Callable[[Sequence[str], str | None], int]   # (command, its input) -> exit code


def service_name(game_dir: Path) -> str:
    return f"vukery-{game_dir.name}"


# vukery-os's own service starts the game through this, in a login session
VUKERY_OS_SESSION = Path("/usr/lib/vukery-os/session")


def runs_this_process(
    game_dir: Path,
    cgroup: Path = Path("/proc/self/cgroup"),
    environment: Mapping[str, str] | None = None,
    vukery_os: Path = VUKERY_OS_SESSION,
) -> bool:
    """Whether a service started this process, which starts it again when it closes. ``vuk on``'s:
    systemd keeps each service's in a group named for it. vukery-os's starts it in a login session,
    whose group is the session's: there, systemd's ``INVOCATION_ID`` says a service started it
    (sshd starts a login with none). Run by hand, with the service there or not, it isn't."""
    environment = os.environ if environment is None else environment
    if vukery_os.exists() and environment.get("INVOCATION_ID"):
        return True

    try:
        groups = cgroup.read_text().splitlines()
    except OSError:
        return False
    unit = f"{service_name(game_dir)}.service"
    return any(unit in group.split("/") for group in groups)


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
    gdm_conf: str | None = None         # /etc/gdm3/custom.conf, when the machine logs in with GDM
    legacy_boards: bool = False         # cobrapin: chains: with opp: true

    @property
    def uses_gdm(self) -> bool:
        return self.gdm_conf is not None and not self.lightdm

    @property
    def xauthority(self) -> str:
        """Where the display's login key is: GDM keeps it in the user's runtime folder."""
        if self.uses_gdm:
            return f"/run/user/{self.uid}/gdm/Xauthority"
        return f"{self.home}/.Xauthority"

    @property
    def name(self) -> str:
        return service_name(self.game_dir)

    @property
    def unit_path(self) -> Path:
        return SYSTEMD / f"{self.name}.service"

    @property
    def password_prompts(self) -> tuple[Path, ...]:
        """The user's own autostart files, which count instead of the system's."""
        autostart = self.home / ".config" / "autostart"
        return tuple(autostart / f"{name}.desktop" for name in PASSWORD_PROMPTS)

    def unit(self) -> str:
        return _unit_file(self)

    def session(self) -> str | None:
        """The desktop to log in to: Xubuntu's if it's there, the only one if there's one."""
        if "xubuntu" in self.sessions:
            return "xubuntu"
        return self.sessions[0] if len(self.sessions) == 1 else None

    def autologin(self) -> str:
        session = self.session()
        return f"""# Made by `vuk on` (vukery): log in at boot, so the game has its display.
[Seat:*]
autologin-user={self.user}
autologin-user-timeout=0
{f"autologin-session={session}" + chr(10) if session else ""}# no mouse cursor, no screen blanking
xserver-command=X -nocursor -s 0 -dpms
"""

    def gdm_autologin(self) -> str:
        """custom.conf with GDM logging the user in at boot, on Xorg; the rest of the file as it
        was.

        Each setting replaces its line (Ubuntu's file has them commented out as examples) or is
        added to ``[daemon]``. GDM's format has no comments after a value, so the note goes on a
        line of its own."""
        lines = (self.gdm_conf or "").splitlines()
        if "[daemon]" not in (line.strip() for line in lines):
            lines = ["[daemon]", *lines]
        return _GdmConf(GDM_DAEMON | {"AutomaticLogin": self.user}).rewritten(lines)


def _unit_file(service: Service) -> str:
    """The systemd unit that runs the game."""
    return f"""# Made by `vuk on` (vukery). `vuk off` stops it; `vuk off --remove` removes it.
[Unit]
Description={service.game_dir.name} (vukery)
After=graphical.target sound.target

[Service]
Type=simple
User={service.user}
WorkingDirectory={service.game_dir}
Environment=VUK_ENV=production
Environment=HOME={service.home}
Environment=DISPLAY=:0
Environment=XAUTHORITY={service.xauthority}
Environment=XDG_RUNTIME_DIR=/run/user/{service.uid}
Environment=PULSE_SERVER=unix:/run/user/{service.uid}/pulse/native
Environment=DBUS_SESSION_BUS_ADDRESS=unix:path=/run/user/{service.uid}/bus
# as root: if the sign-in screen is up, auto-login didn't work, so try it again
ExecStartPre=-+/bin/sh {LOGIN}
# wait for the display, then keep the screen from blanking and locking (X's, GNOME's and Xfce's)
ExecStartPre=/bin/sh -c 'until [ -S /tmp/.X11-unix/X0 ]; do sleep 1; done'
ExecStartPre=-/usr/bin/xset s off -dpms s noblank
ExecStartPre=-/usr/bin/gsettings set org.gnome.desktop.session idle-delay 0
ExecStartPre=-/usr/bin/gsettings set org.gnome.desktop.screensaver lock-enabled false
ExecStartPre=-/usr/bin/xfconf-query -c xfce4-screensaver -p /saver/enabled -n -t bool -s false
ExecStartPre=-/usr/bin/xfconf-query -c xfce4-screensaver -p /lock/enabled -n -t bool -s false
ExecStart={service.uv} run vuk us
Restart=always
RestartSec=3
# vuk us stops cleanly on SIGTERM
TimeoutStopSec=10

[Install]
WantedBy=graphical.target
"""


GDM_NOTE = "# set by `vuk on` (vukery)"


@dataclass
class _GdmConf:
    """GDM's custom.conf, rewritten a line at a time with ``settings`` in its ``[daemon]``."""

    settings: dict[str, str]
    written: set[str] = field(default_factory=set[str])
    section: str | None = None

    def rewritten(self, lines: list[str]) -> str:
        out = [part for line in lines for part in self._line(line)]
        if self.section == "[daemon]":
            out += self._the_rest()
        return "\n".join(out) + "\n"

    def _line(self, line: str) -> list[str]:
        stripped = line.strip()
        if stripped == GDM_NOTE:     # its own, from an earlier vuk on
            return []
        if stripped.startswith("[") and stripped.endswith("]"):
            return self._section(line, stripped)
        key = stripped.lstrip("#").split("=", 1)[0].strip() if "=" in stripped else None
        if self.section == "[daemon]" and key is not None and key in self.settings:
            return [] if key in self.written else self._setting(key)
        return [line]

    def _section(self, line: str, stripped: str) -> list[str]:
        """A section starts: what's left of ``[daemon]``'s settings go at the end of it."""
        before = self._the_rest() if self.section == "[daemon]" else []
        self.section = stripped
        return [*before, line]

    def _setting(self, key: str) -> list[str]:
        self.written.add(key)
        return [GDM_NOTE, f"{key}={self.settings[key]}"]

    def _the_rest(self) -> list[str]:
        missing = [key for key in self.settings if key not in self.written]
        return [line for key in missing for line in self._setting(key)]


def login(tries: Path = LOGIN_TRIES) -> str:
    """The script that gets past a sign-in screen, run as root before the game starts.

    A login manager logs in by itself once, as it starts. If the display fails then, its sign-in
    screen stays up. Starting the login manager again logs in again. Three times a boot at most, so
    you can still sign in by hand if auto-login is broken."""
    return f"""# Made by `vuk on` (vukery): no sign-in screen in the way of the game.
waited=0
at_sign_in=0
while [ "$waited" -lt 60 ]; do
    session=$(loginctl show-seat seat0 --property=ActiveSession --value)
    class=
    [ -n "$session" ] && class=$(loginctl show-session "$session" --property=Class --value)
    case "$class" in
        user) exit 0 ;;
        greeter) at_sign_in=$((at_sign_in + 1)) ;;
        *) at_sign_in=0 ;;
    esac
    if [ "$at_sign_in" -ge 10 ]; then     # seconds: it isn't just passing by
        if [ "$(cat {tries} 2>/dev/null | wc -l)" -ge 3 ]; then
            echo "Still at the sign-in screen after 3 more tries: is auto-login set up?"
            exit 0
        fi
        echo "At the sign-in screen: auto-login didn't work, so trying it again"
        echo tried >> {tries}
        systemctl restart display-manager
        at_sign_in=0
    fi
    sleep 1
    waited=$((waited + 1))
done
"""


def not_started() -> str:
    """An autostart file that keeps the system's one of the same name from starting."""
    return """# Made by `vuk on` (vukery): nothing that asks for a password over the game.
[Desktop Entry]
Type=Application
Name=Not started
Hidden=true
"""


def udev_rules() -> str:
    """Keep ModemManager off the FAST and CobraPin boards' serial ports (it probes new ports with
    AT commands)."""
    lines = [
        "# Made by `vuk on` (vukery): ModemManager leaves the pinball boards' serial ports alone."
    ]
    boards = {usb_id: description for usb_id, (_, description) in FAST_USB_IDS.items()}
    boards |= COBRAPIN_USB_IDS
    for (vid, pid), description in boards.items():
        lines.append(
            f'# {description}\nSUBSYSTEM=="tty", ATTRS{{idVendor}}=="{vid:04x}", '
            f'ATTRS{{idProduct}}=="{pid:04x}", ENV{{ID_MM_DEVICE_IGNORE}}="1"'
        )
    return "\n".join(lines) + "\n"


def blacklist() -> str:
    """Keep the kernel's cytherm driver (a USB thermometer's) off legacy OPP boards: it claims the
    same USB ID, and then they have no serial port."""
    return (
        "# Made by `vuk on` (vukery): legacy OPP boards have the same USB ID as a thermometer.\n"
        "blacklist cytherm\n"
    )


def has_legacy_boards(game_dir: Path) -> bool:
    """Whether the machine's config has a chain of legacy OPP boards. A config that doesn't load
    counts as none: the game says what's wrong with it when it starts."""
    try:
        section = load_game_config(game_dir, env="production").section("cobrapin")
        return bool(section) and any(c.opp for c in CobraPinConfig.from_yaml(section).chains)
    except VukeryError:
        return False


def for_this_user(game_dir: Path) -> Service:
    import grp

    user = getpass.getuser()
    uv = shutil.which("uv") or str(Path.home() / ".local" / "bin" / "uv")
    groups = tuple(grp.getgrgid(gid).gr_name for gid in os.getgrouplist(user, os.getgid()))
    sessions = (
        tuple(sorted(path.stem for path in XSESSIONS.glob("*.desktop")))
        if XSESSIONS.is_dir()
        else ()
    )
    conf = LIGHTDM / "lightdm.conf"
    gdm_conf = GDM_CONF.read_text() if GDM_CONF.is_file() else None
    return Service(
        game_dir=game_dir.resolve(),
        user=user,
        home=Path.home(),
        uid=os.getuid(),
        uv=uv,
        groups=groups,
        lightdm=LIGHTDM.is_dir(),
        sessions=sessions,
        broken_lightdm_conf=conf.is_symlink() and not conf.exists(),
        gdm_conf=gdm_conf,
        legacy_boards=has_legacy_boards(game_dir),
    )


def _run(command: Sequence[str], text: str | None = None) -> int:
    """Run a command, showing it. With ``text``, that's its input (and its output isn't shown)."""
    print("$", " ".join(command))
    return subprocess.run(
        list(command),
        input=text,
        text=True,
        check=False,
        stdout=subprocess.DEVNULL if text is not None else None,
    ).returncode


def _install(path: Path, text: str, run: Run) -> int:
    """Write a root-owned file: ``sudo tee``."""
    return run(["sudo", "tee", str(path)], text)


def _linux_only(command: str) -> int | None:
    if sys.platform.startswith("linux"):
        return None
    print(
        f"vuk {command}: a service is for a Linux machine. Here, run the game with `vuk us`.",
        file=sys.stderr,
    )
    return 1


Doing = Literal["start", "status", "show"]


def on(
    game_dir: Path,
    doing: Doing = "start",
    run: Run = _run,
    machine: Service | None = None,
) -> int:
    """Set the machine up and start the game (or show its status, or print the files)."""
    service = machine or for_this_user(game_dir)
    if doing == "show":
        return _show(service)
    if (refused := _linux_only("on")) is not None:
        return refused
    if doing == "status":
        return run(["systemctl", "status", "--no-pager", service.name], None)
    if not (game_dir / "config").is_dir():
        return _not_a_game(game_dir)
    return _set_up(service, run)


def _show(service: Service) -> int:
    """Print the files vuk on would install, each under its path."""
    files = [
        (service.unit_path, service.unit()),
        (UDEV / UDEV_RULES, udev_rules()),
        *_login_files(service),
        (LOGIN, login()),
    ]
    if service.legacy_boards:
        files.append((BLACKLIST, blacklist()))
    print("\n".join(f"# {path}\n{text}" for path, text in files))
    return 0


def _login_files(service: Service) -> list[tuple[Path, str]]:
    """What logs the machine in at boot: lightdm's, or GDM's."""
    if service.lightdm:
        prompts = [(path, not_started()) for path in service.password_prompts]
        return [(AUTOLOGIN, service.autologin()), *prompts]
    if service.uses_gdm:
        return [(GDM_CONF, service.gdm_autologin())]
    return []


def _not_a_game(game_dir: Path) -> int:
    print(f"vuk on: {game_dir} has no config/ folder. Is this a vukery game?", file=sys.stderr)
    return 1


def _set_up(service: Service, run: Run) -> int:
    """Each step in turn, stopping at one that fails."""
    for step in [*_joining(service, run), *_desktop(service, run), *_starting(service, run)]:
        if (code := step()) != 0:
            return code
    _tell_started(service)
    return 0


Step = Callable[[], int]


def _joining(service: Service, run: Run) -> list[Step]:
    steps: list[Step] = []
    if "dialout" not in service.groups:                     # the serial ports (from the next login)
        steps.append(lambda: run(["sudo", "usermod", "-aG", "dialout", service.user], None))
    # e.g. a game's old setup files, since removed
    if service.broken_lightdm_conf:
        steps.append(lambda: run(["sudo", "rm", str(LIGHTDM / "lightdm.conf")], None))
    return steps


def _desktop(service: Service, run: Run) -> list[Step]:
    """Logging in at boot, so the game has a display."""
    if service.lightdm:
        return _lightdm(service, run)
    if service.uses_gdm:                                       # Ubuntu's: auto-login, on Xorg
        return [
            # yours, kept once
            lambda: run(["sudo", "cp", "-n", str(GDM_CONF), str(GDM_BACKUP)], None),
            lambda: _install(GDM_CONF, service.gdm_autologin(), run),
        ]
    return []


def _lightdm(service: Service, run: Run) -> list[Step]:
    return [
        lambda: run(["sudo", "groupadd", "-f", "-r", "autologin"], None),
        lambda: run(["sudo", "gpasswd", "-a", service.user, "autologin"], None),
        lambda: run(["sudo", "mkdir", "-p", str(AUTOLOGIN.parent)], None),
        lambda: _install(AUTOLOGIN, service.autologin(), run),
        lambda: run(["mkdir", "-p", str(service.password_prompts[0].parent)], None),
        *(
            lambda path=path: run(["tee", str(path)], not_started())     # yours, not root's
            for path in service.password_prompts
        ),
    ]


def _starting(service: Service, run: Run) -> list[Step]:
    """The boards' setup, the login script, the unit, and the service started."""
    boards = [lambda: _install(BLACKLIST, blacklist(), run)] if service.legacy_boards else []
    return [
        *boards,
        lambda: _install(LOGIN, login(), run),
        lambda: _install(service.unit_path, service.unit(), run),
        lambda: _install(UDEV / UDEV_RULES, udev_rules(), run),
        lambda: run(["sudo", "udevadm", "control", "--reload-rules"], None),
        lambda: run(["sudo", "systemctl", "daemon-reload"], None),
        lambda: run(["sudo", "systemctl", "enable", "--now", service.name], None),
        # a changed game starts afresh
        lambda: run(["sudo", "systemctl", "restart", service.name], None),
    ]


def _tell_started(service: Service) -> None:
    print(
        f"{service.name} is running, and starts with the machine. `vuk on --status` shows it; "
        f"`journalctl -u {service.name} -f` follows it; `vuk off` stops it."
    )
    if not service.lightdm and not service.uses_gdm:
        print(
            "This machine doesn't log in with lightdm or GDM: turn on auto-login (on Xorg) in "
            "its login settings, so the desktop (and the game's display) comes up at boot."
        )
    if "dialout" not in service.groups:
        print(
            "You've joined the dialout group for the serial ports: "
            "reboot (or log in again) for it to count."
        )


def off(
    game_dir: Path,
    remove: bool = False,
    run: Run = _run,
    machine: Service | None = None,
) -> int:
    """Stop the service (it starts again at the next boot), or take it away."""
    if (refused := _linux_only("off")) is not None:
        return refused
    service = machine or for_this_user(game_dir)
    return _remove(service, run) if remove else _stop(service, run)


def _stop(service: Service, run: Run) -> int:
    code = run(["sudo", "systemctl", "stop", service.name], None)
    if code == 0:
        print(
            f"{service.name} is stopped. It starts again at the next boot (or `vuk on`); "
            "`vuk off --remove` takes it away."
        )
    return code


def _remove(service: Service, run: Run) -> int:
    for command in _removing(service):
        if (code := run(command, None)) != 0:
            return code
    print(f"{service.name} is gone. `vuk on` puts it back.")
    return 0


def _removing(service: Service) -> list[list[str]]:
    """The commands that take the service, and what vuk on installed with it, away."""
    return [
        ["sudo", "systemctl", "disable", "--now", service.name],
        [
            "sudo",
            "rm",
            "-f",
            str(service.unit_path),
            str(UDEV / UDEV_RULES),
            str(AUTOLOGIN),
            str(BLACKLIST),
            str(LOGIN),
            *map(str, service.password_prompts),
        ],
        ["sudo", "sh", "-c", f"[ ! -f {GDM_BACKUP} ] || mv {GDM_BACKUP} {GDM_CONF}"],
        ["sudo", "systemctl", "daemon-reload"],
        ["sudo", "udevadm", "control", "--reload-rules"],
    ]
