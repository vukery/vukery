"""Coils: limits checked in the engine, before anything reaches the hardware."""

import pytest

from tests.helpers import basic_machine
from vukery.core.errors import CoilLimitError, ConfigError
from vukery.devices.coil import CoilConfig
from vukery.testing import GameRig, expect


@pytest.fixture
def rig(tmp_path):
    def edit(config):
        config["coils"]["c_limited"] = {
            "number": "9",
            "default_pulse_ms": 20,
            "default_pulse_power": 0.5,
            "max_pulse_power": 0.5,
            "max_hold_power": 0.25,
        }

    game = GameRig(basic_machine(tmp_path, edit=edit))
    yield game
    game.stop()


def describe_coil_config():
    def it_reads_a_bare_number_as_text():  # number: 1 in YAML is the int 1
        expect(CoilConfig.from_yaml("c_x", {"number": 1}).number).to_equal("1")


def describe_coil_limits():
    def it_rejects_settings_it_doesnt_know():
        with pytest.raises(ConfigError, match="unknown setting"):
            CoilConfig.from_yaml("c_x", {"number": "1", "pulse": 20})

    def it_refuses_a_default_pulse_power_above_the_max(tmp_path):  # checked as the machine starts
        def edit(config):
            # default power is 1.0
            config["coils"]["c_limited"] = {"number": "9", "max_pulse_power": 0.5}

        with pytest.raises(CoilLimitError, match="above max_pulse_power"):
            GameRig(basic_machine(tmp_path, edit=edit))

    def it_refuses_a_pulse_longer_than_the_platform_allows(rig):
        with pytest.raises(CoilLimitError, match="outside 0-"):
            rig.machine.coils["c_limited"].pulse(pulse_ms=10_000)

    def it_refuses_more_pulse_power_than_the_coils_max(rig):
        with pytest.raises(CoilLimitError, match="above max_pulse_power"):
            rig.machine.coils["c_limited"].pulse(pulse_power=0.75)

    def it_refuses_more_hold_power_than_the_coils_max(rig):
        with pytest.raises(CoilLimitError, match="above its limit"):
            rig.machine.coils["c_limited"].enable(hold_power=0.5)

    def it_holds_at_its_max_hold_power_by_default(rig):
        coil = rig.machine.coils["c_limited"]
        coil.enable()
        expect(coil.hw_driver.enabled.power).to_equal(0.25)

    def it_refuses_a_negative_timed_enable(rig):
        with pytest.raises(CoilLimitError, match="negative"):
            rig.machine.coils["c_limited"].timed_enable(timed_enable_ms=-5)

    def it_timed_enables_within_its_limits(rig):
        coil = rig.machine.coils["c_limited"]
        coil.timed_enable(timed_enable_ms=500, hold_power=0.2)
        expect(
            (coil.pulses, coil.hw_driver.enabled.power, coil.hw_driver.enabled.duration)
        ).to_equal((1, 0.2, 500))


def describe_strength():
    def _coil(tmp_path, strength="normal", **settings):
        def edit(config):
            config["coils"]["c_x"] = {"number": "9", **settings}

        game = GameRig(basic_machine(tmp_path, edit=edit))
        coil = game.machine.coils["c_x"]
        coil.strength = strength
        game.stop()
        return coil

    def it_goes_from_70_to_130_percent_of_the_configs_pulse(tmp_path):
        expect(_coil(tmp_path, default_pulse_ms=20).strengths()).to_equal(
            {"softest": 14, "soft": 17, "normal": 20, "strong": 23, "strongest": 26}
        )

    def it_changes_a_short_pulse_by_a_millisecond_at_least(tmp_path):
        expect(_coil(tmp_path, default_pulse_ms=3).strengths()).to_equal(
            {"softest": 1, "soft": 2, "normal": 3, "strong": 4, "strongest": 5}
        )

    def it_never_goes_past_the_coils_limit(tmp_path):
        coil = _coil(tmp_path, default_pulse_ms=20, max_pulse_ms=22)
        expect(coil.strengths()).to_equal({"softest": 14, "soft": 17, "normal": 20, "strong": 22})
        coil.strength = "strongest"
        expect(coil.pulse_ms()).to_equal(22)

    def it_scales_the_pulses_a_game_asks_for_too(tmp_path):
        expect(_coil(tmp_path, strength="strong").pulse_ms(40)).to_equal(46)

    def it_scales_a_timed_enable_once(tmp_path):
        coil = _coil(
            tmp_path,
            strength="strong",
            default_pulse_ms=20,
            can_enable=True,
            will_pulse_with_timed_enable=True,
        )
        sent = []
        coil.hw_driver.timed_enable = lambda pulse, hold: sent.append(pulse.duration)
        coil.pulse()
        expect(sent).to_equal([23])

    def it_doesnt_know_other_strengths(rig):
        with pytest.raises(ConfigError, match="no strength 'mighty'"):
            rig.machine.set_coil_strength("c_limited", "mighty")

    def describe_once_its_config_changes():
        def _started(tmp_path, folder, **settings):
            """The machine with these settings for c_x, and what it kept from before."""
            (tmp_path / folder).mkdir()

            def edit(config):
                config["coils"]["c_x"] = {"number": "9", **settings}
                config["coils"]["c_y"] = {"number": "10"}

            return GameRig(
                basic_machine(tmp_path / folder, edit=edit),
                data_dir=tmp_path / "kept",
            )

        def _after(tmp_path, folder, **settings):
            game = _started(tmp_path, folder, **settings)
            game.stop()
            return {name: game.machine.coils[name].strength for name in ("c_x", "c_y")}

        @pytest.fixture(autouse=True)
        def strong(tmp_path):
            game = _started(tmp_path, "first", default_pulse_ms=20)
            game.machine.set_coil_strength("c_x", "strong")
            game.machine.set_coil_strength("c_y", "soft")
            game.stop()

        def it_stays_while_the_config_does(tmp_path):
            kept = _after(tmp_path, "same", default_pulse_ms=20, max_hold_power=0.5)
            expect(kept).to_equal({"c_x": "strong", "c_y": "soft"})

        def it_is_dropped_for_that_coil_only(tmp_path):
            kept = _after(tmp_path, "retuned", default_pulse_ms=24)
            expect(kept).to_equal({"c_x": "normal", "c_y": "soft"})

        def it_is_dropped_when_the_pulses_power_changes(tmp_path):
            kept = _after(tmp_path, "weaker", default_pulse_ms=20, default_pulse_power=0.5)
            expect(kept["c_x"]).to_equal("normal")

        def it_doesnt_come_back_with_the_old_config(tmp_path):
            _after(tmp_path, "retuned", default_pulse_ms=24)
            expect(_after(tmp_path, "back", default_pulse_ms=20)["c_x"]).to_equal("normal")

    def it_is_normal_when_the_saved_one_makes_no_sense(tmp_path):
        data = tmp_path / "kept"
        data.mkdir()
        saved = "coil_strength_c_left_flipper: {strength: mighty}\n"
        (data / "machine_vars.yaml").write_text(saved)
        game = GameRig(basic_machine(tmp_path), data_dir=data)
        try:
            expect(game.machine.coils["c_left_flipper"].strength).to_equal("normal")
        finally:
            game.stop()


def describe_its_log():
    def it_logs_each_pulse_with_its_strength(rig, caplog):
        caplog.set_level("DEBUG", logger="vukery.devices.coil")
        rig.machine.coils["c_limited"].pulse()

        expect(caplog.text).to_contain("coil.c_limited")
        expect(caplog.text).to_contain("Pulse: 20 ms at 0.5, normal")
