"""vuk on and vuk off: the game as a systemd service. Nothing is installed: the commands are recorded."""

from pathlib import Path

import pytest

from vukery import service
from vukery.testing import expect

GAME = Path(__file__).parents[1] / "examples" / "basic"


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
        expect(service.udev_rules()).to_contain('ATTRS{idVendor}=="0403", ATTRS{idProduct}=="6011", '
                                                'ENV{ID_MM_DEVICE_IGNORE}="1"')


def describe_vuk_on():
    def it_installs_the_files_then_starts_the_service(ran):
        expect(service.on(GAME, run=ran.run)).to_equal(0)
        expect([command for command, _ in ran]).to_equal([
            ["sudo", "tee", "/etc/systemd/system/vukery-basic.service"],
            ["sudo", "tee", "/etc/udev/rules.d/99-vukery.rules"],
            ["sudo", "udevadm", "control", "--reload-rules"],
            ["sudo", "systemctl", "daemon-reload"],
            ["sudo", "systemctl", "enable", "--now", "vukery-basic"],
            ["sudo", "systemctl", "restart", "vukery-basic"],
        ])
        expect(ran[0][1]).to_contain("ExecStart=")                   # the unit, as tee's input

    def it_stops_at_the_first_command_that_fails(ran):
        def failing(command, text=None):
            ran.append((list(command), text))
            return 1
        expect(service.on(GAME, run=failing)).to_equal(1)
        expect(len(ran)).to_equal(1)

    def it_shows_the_status(ran):
        service.on(GAME, status=True, run=ran.run)
        expect(ran[0][0]).to_equal(["systemctl", "status", "--no-pager", "vukery-basic"])

    def it_prints_the_files_without_installing_anything(ran, capsys):
        expect(service.on(GAME, show=True, run=ran.run)).to_equal(0)
        expect(ran).to_equal([])
        expect(capsys.readouterr().out).to_contain("/etc/systemd/system/vukery-basic.service")

    def it_explains_a_folder_that_isnt_a_game(ran, tmp_path, capsys):
        expect(service.on(tmp_path, run=ran.run)).to_equal(1)
        expect(capsys.readouterr().err).to_contain("no config/ folder")

    def it_is_for_linux(monkeypatch, capsys):
        monkeypatch.setattr(service.sys, "platform", "darwin")
        expect(service.on(GAME)).to_equal(1)
        expect(capsys.readouterr().err).to_contain("a service is for a Linux machine")


def describe_vuk_off():
    def it_stops_the_service(ran):
        expect(service.off(GAME, run=ran.run)).to_equal(0)
        expect([command for command, _ in ran]).to_equal([["sudo", "systemctl", "stop", "vukery-basic"]])

    def it_takes_it_away_with_remove(ran):
        expect(service.off(GAME, remove=True, run=ran.run)).to_equal(0)
        expect(ran[0][0]).to_equal(["sudo", "systemctl", "disable", "--now", "vukery-basic"])
        expect(ran[1][0]).to_equal(["sudo", "rm", "-f", "/etc/systemd/system/vukery-basic.service",
                                    "/etc/udev/rules.d/99-vukery.rules"])

    def it_is_for_linux(monkeypatch, capsys):
        monkeypatch.setattr(service.sys, "platform", "darwin")
        expect(service.off(GAME)).to_equal(1)


def describe_the_command_line():
    def it_runs_vuk_on_and_vuk_off(monkeypatch):
        from vukery import cli
        calls = []
        monkeypatch.setattr(service, "on", lambda game_dir, status, show: calls.append(("on", status, show)) or 0)
        monkeypatch.setattr(service, "off", lambda game_dir, remove: calls.append(("off", remove)) or 0)
        cli.main(["on", "--status"])
        cli.main(["off", "--remove"])
        expect(calls).to_equal([("on", True, False), ("off", True)])
