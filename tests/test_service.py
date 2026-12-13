"""vuk on and vuk off: the game as a systemd service. Nothing is installed: the commands are
recorded."""

from pathlib import Path

import pytest

from vukery import service
from vukery.testing import expect

GAME = Path(__file__).parents[1] / "examples" / "basic"


def _machine(**facts):
    """A Linux machine set up for a pinball game: in dialout, with no lightdm, unless ``facts``
    say otherwise."""
    defaults = {
        "game_dir": GAME.resolve(),
        "user": "unrared",
        "home": Path("/home/unrared"),
        "uid": 1000,
        "uv": "/home/unrared/.local/bin/uv",
        "groups": ("unrared", "dialout"),
    }
    return service.Service(**(defaults | facts))


XUBUNTU = _machine(groups=("unrared",), lightdm=True, sessions=("xfce", "xubuntu"))

UBUNTU_GDM = """# GDM configuration storage

[daemon]
# Uncomment the line below to force the login screen to use Xorg
#WaylandEnable=false

# Enabling automatic login
#  AutomaticLoginEnable = true
#  AutomaticLogin = user1

[security]
"""
UBUNTU = _machine(gdm_conf=UBUNTU_GDM)   # Ubuntu's desktop logs in with GDM


@pytest.fixture
def ran(monkeypatch):
    """The commands vuk on and vuk off would run (with their input), on a Linux machine."""
    monkeypatch.setattr(service.sys, "platform", "linux")

    class Ran(list):
        def run(self, command, text=None):
            self.append((list(command), text))
            return 0

    return Ran()


def describe_the_service():
    def it_runs_vuk_us_in_production_in_the_game_folder():
        unit = service.for_this_user(GAME).unit()
        expect(unit).to_contain(f"WorkingDirectory={GAME.resolve()}")
        expect(unit).to_contain("Environment=VUK_ENV=production")
        expect(unit).to_contain(" run vuk us\n")
        expect(unit).to_contain("Restart=always")

    def it_waits_for_the_display():
        expect(service.for_this_user(GAME).unit()).to_contain("until [ -S /tmp/.X11-unix/X0 ]")

    def it_is_named_for_the_game_folder():
        expect(service.for_this_user(GAME).name).to_equal("vukery-basic")

    def it_keeps_modemmanager_off_the_fast_nano():
        expect(service.udev_rules()).to_contain(
            'ATTRS{idVendor}=="0403", ATTRS{idProduct}=="6011", ENV{ID_MM_DEVICE_IGNORE}="1"'
        )

    def it_keeps_modemmanager_off_cobrapin_and_legacy_boards():
        rules = service.udev_rules()
        expect(rules).to_contain('ATTRS{idVendor}=="0483", ATTRS{idProduct}=="5740"')
        expect(rules).to_contain('ATTRS{idVendor}=="04b4", ATTRS{idProduct}=="0002"')


def describe_vuk_on():
    def it_installs_the_files_then_starts_the_service(ran):
        expect(service.on(GAME, run=ran.run, machine=_machine())).to_equal(0)
        expect([command for command, _ in ran]).to_equal(
            [
                ["sudo", "tee", "/etc/systemd/system/vukery-basic.service"],
                ["sudo", "tee", "/etc/udev/rules.d/99-vukery.rules"],
                ["sudo", "udevadm", "control", "--reload-rules"],
                ["sudo", "systemctl", "daemon-reload"],
                ["sudo", "systemctl", "enable", "--now", "vukery-basic"],
                ["sudo", "systemctl", "restart", "vukery-basic"],
            ]
        )
        expect(ran[0][1]).to_contain("ExecStart=")                   # the unit, as tee's input

    def describe_legacy_opp_boards():
        BLACKLIST = ["sudo", "tee", "/etc/modprobe.d/vukery-legacy-opp.conf"]

        def it_keeps_the_thermometer_driver_off_them(ran):
            service.on(GAME, run=ran.run, machine=_machine(legacy_boards=True))
            expect(ran[0][0]).to_equal(BLACKLIST)
            expect(ran[0][1]).to_contain("blacklist cytherm")

        def it_knows_from_the_machines_config():
            expect(service.has_legacy_boards(GAME)).to_be_false()
            expect(service.has_legacy_boards(GAME / "nothing_here")).to_be_false()
            expect(service.has_legacy_boards(GAME.parent / "reference")).to_be_true()

    def it_stops_at_the_first_command_that_fails(ran):
        def failing(command, text=None):
            ran.append((list(command), text))
            return 1

        expect(service.on(GAME, run=failing, machine=_machine())).to_equal(1)
        expect(len(ran)).to_equal(1)

    def it_shows_the_status(ran):
        service.on(GAME, status=True, run=ran.run, machine=_machine())
        expect(ran[0][0]).to_equal(["systemctl", "status", "--no-pager", "vukery-basic"])

    def it_prints_the_files_without_installing_anything(ran, capsys):
        expect(service.on(GAME, show=True, run=ran.run)).to_equal(0)
        expect(ran).to_equal([])
        expect(capsys.readouterr().out).to_contain("/etc/systemd/system/vukery-basic.service")

    def it_explains_a_folder_that_isnt_a_game(ran, tmp_path, capsys):
        expect(service.on(tmp_path, run=ran.run, machine=_machine())).to_equal(1)
        expect(capsys.readouterr().err).to_contain("no config/ folder")

    def it_is_for_linux(monkeypatch, capsys):
        monkeypatch.setattr(service.sys, "platform", "darwin")
        expect(service.on(GAME)).to_equal(1)
        expect(capsys.readouterr().err).to_contain("a service is for a Linux machine")


def describe_setting_the_machine_up():   # a game needs no setup files of its own
    def it_joins_dialout_for_the_serial_ports(ran):
        service.on(GAME, run=ran.run, machine=_machine(groups=("unrared",)))
        expect(ran[0][0]).to_equal(["sudo", "usermod", "-aG", "dialout", "unrared"])

    def it_leaves_dialout_alone_when_already_in_it(ran):
        service.on(GAME, run=ran.run, machine=_machine())
        expect([c for c, _ in ran if "usermod" in c]).to_equal([])

    def it_logs_in_to_the_desktop_at_boot_with_lightdm(ran):
        service.on(GAME, run=ran.run, machine=XUBUNTU)
        commands = [command for command, _ in ran]
        expect(commands).to_contain(["sudo", "gpasswd", "-a", "unrared", "autologin"])
        expect(commands).to_contain(["sudo", "tee", "/etc/lightdm/lightdm.conf.d/50-vukery.conf"])
        autologin = next(text for command, text in ran if command[-1].endswith("50-vukery.conf"))
        expect(autologin).to_contain("autologin-user=unrared")
        expect(autologin).to_contain("autologin-session=xubuntu")       # Xubuntu's desktop
        expect(autologin).to_contain("X -nocursor -s 0 -dpms")          # no cursor, no blanking

    # a game's old setup, since removed
    def it_removes_a_lightdm_config_link_to_a_file_thats_gone(ran):
        service.on(GAME, run=ran.run, machine=_machine(lightdm=True, broken_lightdm_conf=True))
        expect([c for c, _ in ran]).to_contain(["sudo", "rm", "/etc/lightdm/lightdm.conf"])

    def it_leaves_a_working_lightdm_config_alone(ran):
        service.on(GAME, run=ran.run, machine=XUBUNTU)
        expect([c for c, _ in ran if c[:2] == ["sudo", "rm"]]).to_equal([])

    def it_picks_the_only_desktop_there_is():
        expect(_machine(lightdm=True, sessions=("xfce",)).autologin()).to_contain(
            "autologin-session=xfce"
        )

    def it_leaves_the_desktop_to_lightdm_when_it_cant_tell():
        expect(_machine(lightdm=True, sessions=("gnome", "xfce")).autologin()).not_to_contain(
            "autologin-session"
        )

    def it_says_to_turn_on_auto_login_without_lightdm_or_gdm(ran, capsys):
        service.on(GAME, run=ran.run, machine=_machine())
        expect(capsys.readouterr().out).to_contain("turn on auto-login")

    def it_prints_the_auto_login_too(ran, capsys):
        service.on(GAME, show=True, run=ran.run, machine=XUBUNTU)
        expect(capsys.readouterr().out).to_contain("/etc/lightdm/lightdm.conf.d/50-vukery.conf")


def describe_on_ubuntu():   # GDM, as on Glowfly's and Fallout's machines
    def _settings(text):
        return [line for line in text.splitlines() if line and not line.startswith("#")]

    def it_turns_on_auto_login_on_xorg(ran):
        service.on(GAME, run=ran.run, machine=UBUNTU)
        conf = next(text for command, text in ran if command[-1] == "/etc/gdm3/custom.conf")
        expect(_settings(conf)).to_equal(
            [
                "[daemon]",
                "WaylandEnable=false",
                "AutomaticLoginEnable=true",
                "AutomaticLogin=unrared",
                "[security]",
            ]
        )

    def it_keeps_your_file_once(ran):
        service.on(GAME, run=ran.run, machine=UBUNTU)
        expect([c for c, _ in ran]).to_contain(
            ["sudo", "cp", "-n", "/etc/gdm3/custom.conf", "/etc/gdm3/custom.conf.vukery-backup"]
        )

    def it_gives_the_same_file_when_run_again():
        once = UBUNTU.gdm_autologin()
        expect(_machine(gdm_conf=once).gdm_autologin()).to_equal(once)

    def it_adds_a_daemon_section_when_there_is_none():
        expect(_settings(_machine(gdm_conf="[security]\n").gdm_autologin())[:4]).to_equal(
            [
                "[daemon]",
                "AutomaticLoginEnable=true",
                "WaylandEnable=false",
                "AutomaticLogin=unrared",
            ]
        )

    def it_finds_the_display_key_where_gdm_keeps_it():
        expect(UBUNTU.unit()).to_contain("XAUTHORITY=/run/user/1000/gdm/Xauthority")
        expect(XUBUNTU.unit()).to_contain("XAUTHORITY=/home/unrared/.Xauthority")

    def it_turns_off_gnomes_blanking_and_lock_screen():
        unit = UBUNTU.unit()
        expect(unit).to_contain("gsettings set org.gnome.desktop.session idle-delay 0")
        expect(unit).to_contain("gsettings set org.gnome.desktop.screensaver lock-enabled false")

    def it_puts_your_file_back_on_remove(ran):
        service.off(GAME, remove=True, run=ran.run, machine=UBUNTU)
        restore = (
            "[ ! -f /etc/gdm3/custom.conf.vukery-backup ] "
            "|| mv /etc/gdm3/custom.conf.vukery-backup /etc/gdm3/custom.conf"
        )
        expect([c for c, _ in ran][2]).to_equal(["sudo", "sh", "-c", restore])

    def it_prefers_lightdm_when_both_are_there(ran):   # Xubuntu with GDM installed too
        service.on(GAME, run=ran.run, machine=_machine(lightdm=True, gdm_conf=UBUNTU_GDM))
        expect([c for c, _ in ran if c[-1] == "/etc/gdm3/custom.conf"]).to_equal([])


def describe_vuk_off():
    def it_stops_the_service(ran):
        expect(service.off(GAME, run=ran.run, machine=_machine())).to_equal(0)
        expect([command for command, _ in ran]).to_equal(
            [["sudo", "systemctl", "stop", "vukery-basic"]]
        )

    def it_takes_it_all_away_with_remove(ran):
        expect(service.off(GAME, remove=True, run=ran.run, machine=_machine())).to_equal(0)
        expect(ran[0][0]).to_equal(["sudo", "systemctl", "disable", "--now", "vukery-basic"])
        expect(ran[1][0]).to_equal(
            [
                "sudo",
                "rm",
                "-f",
                "/etc/systemd/system/vukery-basic.service",
                "/etc/udev/rules.d/99-vukery.rules",
                "/etc/lightdm/lightdm.conf.d/50-vukery.conf",
                "/etc/modprobe.d/vukery-legacy-opp.conf",
            ]
        )

    def it_is_for_linux(monkeypatch, capsys):
        monkeypatch.setattr(service.sys, "platform", "darwin")
        expect(service.off(GAME)).to_equal(1)


def describe_the_command_line():
    def it_runs_vuk_on_and_vuk_off(monkeypatch):
        from vukery import cli

        calls = []
        monkeypatch.setattr(
            service,
            "on",
            lambda game_dir, status, show: calls.append(("on", status, show)) or 0,
        )
        monkeypatch.setattr(
            service,
            "off",
            lambda game_dir, remove: calls.append(("off", remove)) or 0,
        )
        cli.main(["on", "--status"])
        cli.main(["off", "--remove"])
        expect(calls).to_equal([("on", True, False), ("off", True)])
