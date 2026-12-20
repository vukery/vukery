"""FAST Neuron, NET port: MPF's ``test_Fast_Neuron.py`` scenarios, at the platform level.

Each ``it_`` names the MPF test it comes from. Glowfly and Fallout run on a Neuron."""

import ast

import pytest

from tests.mpf_ported.fast.mock_fast import MockFastNetNeuron
from tests.platforms.fast.rig import MPF_FAST, FastRig
from vukery.core.errors import CoilLimitError, ConfigError, HardwareError
from vukery.testing import expect


def _dicts(test_file):
    """The dict literals in an MPF FAST test's ``create_expected_commands``, in order."""
    tree = ast.parse((MPF_FAST / test_file).read_text())
    for node in ast.walk(tree):
        match node:
            case ast.FunctionDef(name="create_expected_commands"):
                return [ast.literal_eval(d) for d in ast.walk(node) if isinstance(d, ast.Dict)]
            case _:
                pass
    raise LookupError(f"No create_expected_commands in {test_file}")


# MPF's base FAST test's Neuron traffic (its first table), then the Neuron test's own
STARTUP = {**_dicts("test_Fast.py")[0], **_dicts("test_Fast_Neuron.py")[0]}


@pytest.fixture
def rig():
    rig = FastRig(
        "neuron.yaml",
        boards={"com3": MockFastNetNeuron(None)},
        expected={"com3": STARTUP},
    )
    rig.start()
    yield rig
    rig.stop()


def _sends(rig, commands, act):
    rig.expect("com3", {command: command[:2] + ":P" for command in commands})
    act()
    rig.settle()
    expect(rig.unsent("com3")).to_equal({})


def describe_fast_neuron():
    def it_sends_the_startup_commands_mpf_expects(rig):  # MPF: setUp
        expect(rig.unsent("com3")).to_equal({})

    def describe_coils():
        def it_pulses(rig):  # MPF: _test_pulse
            coil = rig.coils["c_baseline"]
            _sends(rig, ["TL:00,01"], coil.pulse)
            _sends(rig, ["DL:00,89,00,10,32,FF,00,00,00"], lambda: coil.pulse(50))
            _sends(rig, ["TL:00,01"], lambda: coil.pulse(50))
            _sends(rig, ["DL:00,89,00,10,0A,FF,00,00,00"], coil.pulse)
            _sends(rig, ["DL:00,89,00,10,64,92,00,00,00"], lambda: coil.pulse(100, 0.375))
            _sends(rig, ["TL:00,01"], lambda: coil.pulse(100, 0.375))

        def it_pulses_a_long_pulse_and_cuts_it_short(rig):  # MPF: _test_long_pulse
            coil = rig.coils["c_long_pwm2"]
            _sends(rig, ["TL:06,01"], coil.pulse)

            def pulse_then_disable():
                coil.pulse()
                rig.settle()
                coil.disable()

            _sends(rig, ["TL:06,01", "TL:06,02"], pulse_then_disable)

        def it_timed_enables(rig):  # MPF: _test_timed_enable
            coil = rig.coils["c_long_pwm2"]
            _sends(rig, ["TL:06,01"], coil.timed_enable)
            _sends(
                rig,
                ["DL:06,89,00,70,0F,FF,0A,88,00"],
                lambda: coil.timed_enable(1000, 0.25, 15, 1.0),
            )

        def it_pulses_with_timed_enable_when_configured(rig):  # MPF: _test_default_timed_enable
            _sends(rig, ["TL:08,01"], rig.coils["c_longer_pwm2"].pulse)

        def it_refuses_to_enable_a_coil_without_allow_enable(rig):  # MPF: _test_enable_exception
            with pytest.raises(CoilLimitError):
                rig.coils["c_baseline"].enable()

        def it_enables_a_coil_with_allow_enable(rig):  # MPF: _test_allow_enable
            _sends(rig, ["DL:01,C1,00,18,0A,FF,FF,00,00"], rig.coils["c_allow_enable"].enable)

    def describe_hardware_rules():
        def it_turns_a_pulse_rule_on_and_off(rig):  # MPF: _test_pulse_rules
            _sends(rig, ["TL:10,00,28"], lambda: rig.enable_autofire("ac_baseline"))
            _sends(rig, ["TL:10,02"], lambda: rig.disable_autofire("ac_baseline"))
            _sends(rig, ["TL:10,00"], lambda: rig.enable_autofire("ac_baseline"))

        def it_sets_a_rule_on_an_inverted_switch(rig):  # MPF: _test_pulse_rules_inverted_switch
            rule = "ac_inverted_switch"
            _sends(rig, ["DL:11,11,05,10,0A,FF,00,00,00"], lambda: rig.enable_autofire(rule))
            _sends(rig, ["TL:11,02"], lambda: rig.disable_autofire(rule))
            _sends(rig, ["TL:11,00"], lambda: rig.enable_autofire(rule))

        def it_keeps_a_long_pulses_mode(rig):  # MPF: _test_long_pulse_rules
            rule = "ac_2_stage_pwm"
            _sends(rig, ["TL:06,00,06"], lambda: rig.enable_autofire(rule))
            _sends(rig, [], lambda: rig.enable_autofire(rule))            # nothing new
            _sends(rig, ["TL:06,02"], lambda: rig.disable_autofire(rule))
            _sends(rig, [], lambda: rig.disable_autofire(rule))
            _sends(rig, ["TL:06,00"], lambda: rig.enable_autofire(rule))

            config = rig.coils["c_long_pwm2"].hw_driver.current_driver_config
            expect((config.trigger, config.switch_id, config.mode)).to_equal(("01", "06", "70"))

        def it_pulses_by_hand_around_a_rule(rig):  # MPF: _test_manual_action_during_active_rule
            rule, coil = "ac_test_action", rig.coils["c_pwm2"]
            _sends(rig, ["TL:0B,00,07"], lambda: rig.enable_autofire(rule))
            _sends(rig, ["TL:0B,01"], coil.pulse)
            _sends(rig, ["TL:0B,02"], lambda: rig.disable_autofire(rule))
            _sends(rig, ["TL:0B,01"], coil.pulse)
            _sends(rig, ["TL:0B,00"], lambda: rig.enable_autofire(rule))
            _sends(rig, ["TL:0B,02"], lambda: rig.disable_autofire(rule))
            _sends(rig, ["DL:0B,89,07,10,64,AA,14,AA,00"], lambda: coil.pulse(100))
            _sends(rig, ["DL:0B,01,07,10,14,AA,14,AA,00"], lambda: rig.enable_autofire(rule))

        def it_puts_the_rule_back_after_a_pulse_or_a_hold_by_hand(rig):  # MPF: the same test
            rule, coil = "ac_test_action", rig.coils["c_pwm2"]
            back = "DL:0B,01,07,10,14,AA,14,AA,00"
            _sends(rig, ["TL:0B,00,07"], lambda: rig.enable_autofire(rule))

            def pulse_and_wait():
                coil.pulse(250)
                rig.settle(0.35)

            _sends(rig, ["DL:0B,09,07,10,FA,AA,14,AA,00", back], pulse_and_wait)
            _sends(rig, ["DL:0B,C1,07,18,14,AA,AA,00,00"], coil.enable)
            _sends(rig, [back], coil.disable)

            # pulses close together: the rule comes back once the last of them is over
            _sends(rig, ["DL:0B,09,07,10,C8,AA,14,AA,00"], lambda: coil.pulse(200))
            _sends(rig, ["TL:0B,01"], lambda: coil.pulse(200))
            _sends(rig, ["TL:0B,01"], lambda: coil.pulse(200))
            _sends(rig, [back], lambda: rig.settle(0.25))


def _starting(changes=None, answers=None):
    """A Neuron's rig whose boards answer differently at startup: ``changes`` to the expected
    answers, ``answers`` to the ones it always gives."""
    board = MockFastNetNeuron(None)
    board.autorespond_commands |= answers or {}
    expected = STARTUP | (changes or {})
    return FastRig("neuron.yaml", boards={"com3": board}, expected={"com3": expected})


def describe_a_neuron_starting_up():
    def it_explains_a_board_that_isnt_the_configured_model():
        rig = _starting({"NN:00": "NN:00,FP-I/O-0804-3   ,01.10,04,08,00,00,00,00,00,00"})

        with pytest.raises(ConfigError, match="reporting as model FP-I/O-0804"):
            rig.start()

    def it_refuses_io_board_firmware_too_old():
        rig = _starting({"NN:00": "NN:00,FP-I/O-3208-3   ,00.89,08,20,00,00,00,00,00,00"})

        with pytest.raises(HardwareError, match="I/O board firmware mismatch"):
            rig.start()

    def it_says_which_board_isnt_there():
        rig = _starting({"NN:01": "NN:01,!Node Not Found!,00.00,00,00,00,00,00,00,00,00"})

        with pytest.raises(HardwareError, match="No I/O board found at position 1 .* io0804"):
            rig.start()

    def it_explains_a_config_the_board_refuses():
        rig = _starting(answers={"CH:2000,FF": "CH:F"})

        with pytest.raises(HardwareError, match="Could not configure hardware"):
            rig.start()
