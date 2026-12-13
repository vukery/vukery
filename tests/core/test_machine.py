"""The machine: platforms, devices and modes it refuses, with the reasons."""

import pytest

from tests.helpers import basic_machine
from vukery.core.errors import ConfigError
from vukery.core.machine import Machine
from vukery.testing import GameRig, expect


def _on(platform):
    def edit(config):
        config["hardware"] = {"platform": platform}

    return edit


REAL_PLATFORMS = ("fast", "cobrapin")


def describe_the_machine():
    def describe_platforms():
        @pytest.mark.parametrize("platform", REAL_PLATFORMS)
        def it_never_uses_hardware_in_test(tmp_path, platform):
            with pytest.raises(ConfigError, match="never uses real hardware"):
                Machine.from_folder(basic_machine(tmp_path, edit=_on(platform)), env="test")

        @pytest.mark.parametrize("platform", REAL_PLATFORMS)
        def it_needs_dash_dash_hardware_in_development(tmp_path, platform):
            with pytest.raises(ConfigError, match="needs --hardware"):
                Machine.from_folder(
                    basic_machine(tmp_path, edit=_on(platform)),
                    env="development",
                )

        def it_makes_the_cobrapin_platform(tmp_path):
            def edit(config):
                config["hardware"] = {"platform": "cobrapin"}
                config["cobrapin"] = {"ports": "/dev/ttyACM0"}

            machine = Machine.from_folder(
                basic_machine(tmp_path, edit=edit),
                env="development",
                hardware=True,
            )
            machine.loop.close()
            expect(repr(machine.platform)).to_equal("<CobraPinPlatform /dev/ttyACM0>")

        def it_names_platforms_it_doesnt_know(tmp_path):
            def edit(config):
                config["hardware"] = {"platform": "p_roc"}

            with pytest.raises(ConfigError, match="'p_roc' isn't supported"):
                Machine.from_folder(basic_machine(tmp_path, edit=edit), env="test")

    def describe_modes():
        def it_explains_a_mode_class_named_for_another_mode(tmp_path):
            folder = basic_machine(tmp_path, files={"modes/base/mode.py": '''
                from vukery import Mode


                class Bonus(Mode):
                    pass
            '''})
            with pytest.raises(ConfigError, match="whose mode name is 'bonus'"):
                GameRig(folder)

        def it_wants_one_mode_class_per_file(tmp_path):
            folder = basic_machine(tmp_path, files={"modes/base/mode.py": '''
                from vukery import Mode


                class Base(Mode):
                    pass


                class Base2(Mode):
                    name = "base"
            '''})
            with pytest.raises(ConfigError, match="expected one Mode subclass"):
                GameRig(folder)

        def it_loads_every_folder_in_modes_without_a_config_entry(tmp_path):
            folder = basic_machine(tmp_path, files={"modes/jackpot/mode.py": """
                from vukery import Mode


                class Jackpot(Mode):
                    pass
            """})
            rig = GameRig(folder)
            try:
                expect(list(rig.machine.modes.modes)).to_equal(
                    ["attract", "game", "base", "frenzy", "jackpot", "maintenance"]
                )
            finally:
                rig.stop()

        def it_lists_only_optional_built_in_modes_in_modes(tmp_path):
            with pytest.raises(
                ConfigError,
                match="modes: jackpot isn't one of vukery's optional built-in modes",
            ):
                GameRig(basic_machine(tmp_path, edit=lambda c: c["modes"].append("jackpot")))
            with pytest.raises(ConfigError, match="modes: base is found in modes/base/ on its own"):
                GameRig(basic_machine(tmp_path / "2", edit=lambda c: c["modes"].append("base")))
            with pytest.raises(ConfigError, match="modes: game always runs"):
                GameRig(basic_machine(tmp_path / "3", edit=lambda c: c["modes"].append("game")))

        def it_needs_an_optional_built_in_mode_listed_to_change_it(tmp_path):
            folder = basic_machine(
                tmp_path,
                files={
                    "modes/tilt/mode.py": """
                from vukery.modes import Tilt


                class CombatTilt(Tilt):
                    pass
            """
                },
            )
            with pytest.raises(
                ConfigError,
                match="modes/tilt/ changes vukery's tilt mode, which runs only when "
                "listed: add tilt to modes:",
            ):
                GameRig(folder)

        def it_describes_a_mode(tmp_path):
            rig = GameRig(basic_machine(tmp_path))
            try:
                expect(repr(rig.mode("base"))).to_equal("<Mode base (stopped, priority 100)>")
                rig.start_game()
                expect(repr(rig.mode("base"))).to_equal("<Mode base (running, priority 100)>")
            finally:
                rig.stop()
